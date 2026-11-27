import json
import shutil
import wave
from pathlib import Path
from types import SimpleNamespace

import pytest

from cf.rbx import __main__ as cli
from cf.rbx import narration, vo
from cf.toon.schema import text_sha

WORLD = Path(__file__).resolve().parent / "fixtures" / "world"


def _wav(path: Path, seconds: float, rate: int = 44100) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(b"\x01\x00" * int(seconds * rate))


@pytest.fixture
def video(tmp_path, monkeypatch):
    v = tmp_path / "videos" / "world"
    v.mkdir(parents=True)
    for p in WORLD.iterdir():
        shutil.copy(p, v / p.name)
    voice = tmp_path / "local" / "voices" / "narrator-en-duke"
    _wav(voice / "ref.wav", 1.0)
    (voice / "ref.json").write_text(json.dumps({"elevenlabs_voice_id": "auq43ws1oslv0tO4BDa7",
                                                "transcript_whisper_small": "So every dive was a teleport."}))
    monkeypatch.setenv("CF_LOCAL_ROOT", str(tmp_path / "local"))
    monkeypatch.setenv("CF_FISH_PYTHON", "/fish/python")
    monkeypatch.setenv("CF_FISH_WORKER", "/fish/worker.py")
    monkeypatch.setenv("CF_FISH_LOCK", "/fish/withlock.sh")
    return v


def _doc(video):
    return json.loads((video / "episode.json").read_text(encoding="utf-8"))


class Worker:
    def __init__(self, rc=0):
        self.calls, self.rc = [], rc

    def __call__(self, cmd, *, input, capture_output, text, env):
        req = json.loads(input)
        self.calls.append((cmd, req, env))
        rows = [json.dumps({"load_s": 1.0, "sr": 44100})]
        if self.rc == 0:
            for job in req["jobs"]:
                _wav(Path(job["out"]), 1.5)
                rows.append(json.dumps({"out": job["out"], "seconds": 1.5, "gen_s": 3.0}))
        return SimpleNamespace(returncode=self.rc, stdout="\n".join(rows) + "\n", stderr="job 1 failed")


def test_fish_sends_one_job_per_line_cloned_from_the_narrator_and_skips_takes_of_unchanged_text(video):
    worker = Worker()
    assert vo.fish(video, _doc(video), run=worker, out=lambda s: None) == 0
    (cmd, req, env), = worker.calls
    assert cmd == ["/fish/withlock.sh", "rbx vo fish world", "/fish/python", "-I", "/fish/worker.py"]
    assert env["HF_HUB_OFFLINE"] == "1"
    voice = Path(vo.voices_dir()) / "narrator-en-duke"
    assert [(j["text"], j["out"], j["ref_audio"], j["ref_text"], j["seed"], j["language"]) for j in req["jobs"]] == [
        ("In this world, nobody talks.", str(video / "audio" / "vo-fish" / "L01.wav"), str(voice / "ref.wav"),
         "So every dive was a teleport.", 1, "en"),
        ("Huh means how much?", str(video / "audio" / "vo-fish" / "L02.wav"), str(voice / "ref.wav"),
         "So every dive was a teleport.", 1, "en")]
    assert vo.fish(video, _doc(video), run=worker, out=lambda s: None) == 0
    assert len(worker.calls) == 1
    script = json.loads((video / "vo-lines-en.json").read_text(encoding="utf-8"))
    script["lines"][1]["say"] = "Huh means how many?"
    (video / "vo-lines-en.json").write_text(json.dumps(script), encoding="utf-8")
    assert vo.fish(video, _doc(video), run=worker, out=lambda s: None) == 0
    assert [j["text"] for j in worker.calls[1][1]["jobs"]] == ["Huh means how many?"]


def test_fish_prefers_the_reference_text_when_the_voice_has_one(video):
    ref = Path(vo.voices_dir()) / "narrator-en-duke" / "ref.json"
    ref.write_text(json.dumps({"ref_text": "Typed reference.", "transcript_whisper_small": "x"}))
    worker = Worker()
    vo.fish(video, _doc(video), run=worker, out=lambda s: None)
    assert {j["ref_text"] for j in worker.calls[0][1]["jobs"]} == {"Typed reference."}


def test_fish_reports_a_failed_worker_and_records_no_take(video):
    lines = []
    assert vo.fish(video, _doc(video), run=Worker(rc=1), out=lines.append) == 1
    assert lines[-1] == "fish worker exit 1: job 1 failed"
    assert not (video / "audio" / "vo-fish" / "takes.json").exists()


class Aligner:
    name = "fake aligner"

    def __init__(self):
        self.calls = []

    def align(self, wav, text):
        self.calls.append((wav, text))
        return [(w, 0.1 + 0.3 * k, 0.35 + 0.3 * k) for k, w in enumerate(text.split())]


def test_words_aligns_each_take_into_a_words_file_the_clock_reads(video):
    for lid in ("L01", "L02"):
        _wav(video / "audio" / "vo-fish" / f"{lid}.wav", 2.0)
    aligner = Aligner()
    doc = _doc(video)
    out = video / "audio" / "vo-fish" / "words.json"
    assert vo.words(video, doc, out_path=out, factory=lambda: aligner, out=lambda s: None) == 0
    words = json.loads(out.read_text(encoding="utf-8"))
    assert (words["schema"], words["fps"], words["aligner"]) == ("cf-toon-words/1", 30, "fake aligner")
    l01 = words["lines"]["L01"]
    assert (l01["file"], l01["text_sha"]) == ("audio/vo-fish/L01.wav", text_sha("In this world, nobody talks."))
    assert l01["words"][0] == {"w": "In", "at_f": 3, "end_f": 11}
    assert aligner.calls[0] == (video / "audio" / "vo-fish" / "L01.wav", "In this world, nobody talks.")
    clock = narration.resolve(doc, video, out)
    assert clock.problems == [] and clock.lines["L02"]["words"][0][0] == "Huh"
    assert vo.words(video, doc, out_path=out, factory=lambda: aligner, out=lambda s: None) == 0
    assert len(aligner.calls) == 2
    _wav(video / "audio" / "vo-fish" / "L02.wav", 2.5)
    assert vo.words(video, doc, out_path=out, factory=lambda: aligner, out=lambda s: None) == 0
    assert [c[0].name for c in aligner.calls[2:]] == ["L02.wav"]


def test_words_refuses_a_missing_take(video):
    lines = []
    assert vo.words(video, _doc(video), factory=Aligner, out=lines.append) == 1
    assert f"L01: no take {video / 'audio' / 'vo-fish' / 'L01.wav'}" in lines


def test_eleven_refuses_without_dry_run_or_go(video, capsys):
    assert cli.main(["vo", "eleven", str(video)]) == 2
    assert "--dry-run" in capsys.readouterr().out
    assert not (video / "audio" / "vo-eleven").exists()


def test_eleven_dry_run_writes_one_batch_of_every_line_and_sends_nothing(video, capsys):
    assert cli.main(["vo", "eleven", str(video), "--dry-run"]) == 0
    batch = json.loads((video / "audio" / "vo-eleven" / "batch.json").read_text(encoding="utf-8"))
    assert {k: batch[k] for k in ("voice_id", "model_id", "language_code", "output_format")} == {
        "voice_id": "auq43ws1oslv0tO4BDa7", "model_id": "eleven_v4", "language_code": "en",
        "output_format": "pcm_48000"}
    assert [(ln["id"], ln["text"], ln["out"]) for ln in batch["lines"]] == [
        ("L01", "In this world, nobody talks.", "audio/vo-eleven/L01.wav"),
        ("L02", "Huh means how much?", "audio/vo-eleven/L02.wav")]
    assert batch["lines"][1]["previous_text"] == "In this world, nobody talks."
    assert "2 lines" in capsys.readouterr().out
    assert sorted(p.name for p in (video / "audio" / "vo-eleven").iterdir()) == ["batch.json"]


def test_eleven_go_writes_each_line_as_a_48k_mono_wav(video):
    sent = []

    def post(url, headers, body):
        sent.append((url, headers, json.loads(body)))
        return b"\x00\x01" * 4800

    assert vo.eleven(video, _doc(video), go=True, post=post, key="k", out=lambda s: None) == 0
    assert [s[0] for s in sent] == ["https://api.elevenlabs.io/v1/text-to-speech/auq43ws1oslv0tO4BDa7"
                                    "?output_format=pcm_48000"] * 2
    assert sent[0][1]["xi-api-key"] == "k" and sent[0][2]["model_id"] == "eleven_v4"
    with wave.open(str(video / "audio" / "vo-eleven" / "L01.wav")) as w:
        assert (w.getframerate(), w.getnchannels(), w.getnframes()) == (48000, 1, 4800)
