import json
import re
import sys
import wave
from pathlib import Path

import pytest

from cf.toon import schema, vo

REPO = Path(__file__).resolve().parents[1]
DEMO = REPO / "formats" / "cartoon" / "demo"
FAKE = REPO / "tests" / "fixtures" / "toon" / "fake_chatterbox.py"


def make_video(tmp_path: Path, lines: dict[str, list[dict]] | None = None) -> Path:
    doc = json.loads((DEMO / "episode.json").read_text())
    for entry in doc["cast"].values():
        entry["rig"] = str(DEMO / entry["rig"])
    doc["cast"]["narrator"] = {"rig": None, "name": "Narrator", "voice": None}
    for _, shot in schema.iter_shots(doc):
        if lines is not None:
            shot["lines"] = lines.get(shot["id"], [])
    toon = tmp_path / "video" / "toon"
    toon.mkdir(parents=True)
    (toon / "episode.json").write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
    return tmp_path / "video"


def line(text: str, at_f: int, dur_f: int, cast: str = "narrator") -> dict:
    return {"cast": cast, "text": text, "at_f": at_f, "dur_f": dur_f, "vo": None}


@pytest.fixture
def worker_log(tmp_path, monkeypatch) -> Path:
    log = tmp_path / "worker.log"
    monkeypatch.setenv("FAKE_CHATTERBOX_LOG", str(log))
    return log


def jobs(log: Path) -> list[dict]:
    return [json.loads(x) for x in log.read_text().splitlines()] if log.exists() else []


def run(video: Path, out: list[str] | None = None, **kw) -> int:
    sink = out if out is not None else []
    return vo.run(video, python=sys.executable, worker=FAKE, out=sink.append, **kw)


def index(video: Path) -> dict:
    return json.loads((video / "toon" / "vo" / "vo-index.json").read_text())["lines"]


def episode(video: Path) -> dict:
    return json.loads((video / "toon" / "episode.json").read_text())


def lines_of(video: Path) -> dict[str, dict]:
    ep = episode(video)
    return {f"{shot['id']}.l{n}": ln for _, shot in schema.iter_shots(ep) for n, ln in enumerate(shot["lines"], 1)}


def test_key_changes_with_text_voice_and_prompt_not_with_line_id(tmp_path, worker_log):
    (tmp_path / "a.wav").write_bytes(b"one")
    (tmp_path / "b.wav").write_bytes(b"two")
    key = vo.line_key("Hi there.", None, tmp_path)
    assert key == vo.line_key("Hi there.", {"seed": 0}, tmp_path)
    assert key != vo.line_key("Hi there!", None, tmp_path)
    assert key != vo.line_key("Hi there.", {"seed": 1}, tmp_path)
    assert key != vo.line_key("Hi there.", {"exaggeration": 0.7}, tmp_path)
    with_a = vo.line_key("Hi there.", {"prompt": "a.wav"}, tmp_path)
    assert with_a not in (key, vo.line_key("Hi there.", {"prompt": "b.wav"}, tmp_path))
    (tmp_path / "a.wav").write_bytes(b"three")
    assert with_a != vo.line_key("Hi there.", {"prompt": "a.wav"}, tmp_path)

    video = make_video(tmp_path, {"s01": [line("Hi there.", 4, 30)], "s02": [line("Hi there.", 10, 30)]})
    assert run(video) == 0
    assert len(jobs(worker_log)) == 1
    idx = index(video)
    assert idx["s01.l1"]["key"] == idx["s02.l1"]["key"]


def test_second_run_is_all_cached_and_starts_no_worker(tmp_path, worker_log):
    video = make_video(tmp_path, {"s01": [line("Hi there.", 4, 30)], "s05": [line("It also works.", 4, 32)]})
    out: list[str] = []
    assert run(video, out) == 0
    assert len(jobs(worker_log)) == 2
    assert {v["status"] for v in index(video).values()} == {"new"}
    first = (video / "toon" / "vo" / "vo-index.json").read_text()
    worker_log.unlink()
    out.clear()
    assert run(video, out) == 0
    assert jobs(worker_log) == []
    assert {v["status"] for v in index(video).values()} == {"cached"}
    assert not any("load_s" in x for x in out)
    assert json.loads(first)["lines"]["s01.l1"]["file"] == index(video)["s01.l1"]["file"]


def test_fitted_wav_is_48k_mono_and_exactly_dur_f_frames(tmp_path, worker_log):
    video = make_video(tmp_path, {"s01": [line("I fixed the toaster.", 4, 36, "milo")], "s02": [line("Hi.", 10, 12)]})
    assert run(video) == 0
    for lid, dur_f in (("s01.l1", 36), ("s02.l1", 12)):
        ref = lines_of(video)[lid]["vo"]
        assert re.fullmatch(rf"vo/{re.escape(lid)}-[0-9a-f]{{8}}-{dur_f}f-[0-9a-f]{{6}}\.wav", ref)
        with wave.open(str(video / "toon" / ref), "rb") as w:
            got = (w.getframerate(), w.getnchannels(), w.getsampwidth(), w.getnframes())
        assert got == (48000, 1, 3, dur_f * 1600)
    idx = index(video)
    assert abs(idx["s01.l1"]["lufs"] - -17.01) <= 0.5
    assert idx["s02.l1"]["true_peak_dbtp"] <= -1.0
    assert schema.check_path(video).problems == []


def test_short_line_is_padded_long_line_is_tempo_fitted(tmp_path, worker_log):
    video = make_video(tmp_path, {"s01": [line("I fixed the toaster.", 4, 36, "milo")], "s02": [line("Hi there.", 10, 30)]})
    assert run(video) == 0
    idx = index(video)
    assert idx["s02.l1"]["tempo"] == 1.0
    assert 1.05 < idx["s01.l1"]["tempo"] < 1.08
    assert idx["s01.l1"]["frames"] == 36 * 1600


def test_overflow_beyond_max_tempo_fails_with_the_needed_frames(tmp_path, worker_log):
    video = make_video(tmp_path, {"s01": [line("Hi there.", 4, 30)], "s03": [line("Wrong kitchen.", 8, 22, "vex")]})
    out: list[str] = []
    assert run(video, out) == 1
    msg = next(x for x in out if "s03.l1:" in x)
    assert "slot 0.73 s" in msg and "tempo 1.12" in msg and "dur_f to >= 28" in msg
    idx = index(video)
    assert idx["s03.l1"]["status"] == "failed" and idx["s01.l1"]["status"] == "new"
    lines = lines_of(video)
    assert lines["s03.l1"]["vo"] is None and lines["s01.l1"]["vo"] is not None


def test_grow_lengthens_dur_f_only_up_to_the_next_line(tmp_path, worker_log):
    video = make_video(tmp_path, {"s03": [line("Wrong kitchen.", 8, 22, "vex")], "s05": [line("Hi there.", 4, 30)]})
    assert run(video, grow=True) == 0
    lines = lines_of(video)
    assert lines["s03.l1"]["dur_f"] == 28
    assert re.search(r"-28f-[0-9a-f]{6}\.wav$", lines["s03.l1"]["vo"])
    assert index(video)["s03.l1"]["grown_from"] == 22
    assert schema.check_path(video).problems == []

    blocked = make_video(tmp_path / "b", {"s03": [line("Wrong kitchen.", 8, 22, "vex"), line("Hi.", 30, 6, "milo")]})
    assert run(blocked, grow=True) == 1
    assert lines_of(blocked)["s03.l1"]["dur_f"] == 22
    assert index(blocked)["s03.l1"]["status"] == "failed"


def test_episode_write_back_keeps_other_fields_and_order(tmp_path, worker_log):
    video = make_video(tmp_path, {"s01": [line("Hi there.", 4, 30)]})
    before = episode(video)
    assert run(video) == 0
    text = (video / "toon" / "episode.json").read_text(encoding="utf-8")
    after = json.loads(text)
    assert text.endswith("}\n") and text.startswith('{\n  "schema"')
    assert list(after) == list(before)
    assert after["scenes"][0]["shots"][0]["lines"][0]["vo"].startswith("vo/s01.l1-")
    after["scenes"][0]["shots"][0]["lines"][0]["vo"] = None
    assert after == before
    assert list(after["scenes"][0]["shots"][0]["lines"][0]) == ["cast", "text", "at_f", "dur_f", "vo"]


def test_dry_run_lists_new_lines_and_writes_nothing(tmp_path, worker_log):
    video = make_video(tmp_path, {"s01": [line("Hi there.", 4, 30)]})
    before = (video / "toon" / "episode.json").read_text()
    out: list[str] = []
    assert run(video, out, dry_run=True) == 0
    assert any("s01.l1" in x and "new" in x for x in out)
    assert jobs(worker_log) == []
    assert (video / "toon" / "episode.json").read_text() == before
    assert not (video / "toon" / "vo").exists()


def test_worker_failure_marks_its_lines_failed(tmp_path, worker_log):
    video = make_video(tmp_path, {"s01": [line("Hi there.", 4, 30)], "s02": [line("FAIL now.", 10, 30)]})
    out: list[str] = []
    assert run(video, out) == 1
    idx = index(video)
    assert idx["s01.l1"]["status"] == "new" and idx["s02.l1"]["status"] == "failed"
    assert any("fake failure" in x for x in out)


def test_missing_interpreter_is_one_line_naming_cf_chatterbox_python(tmp_path, worker_log, monkeypatch, capsys):
    video = make_video(tmp_path, {"s01": [line("Hi there.", 4, 30)]})
    monkeypatch.setenv("CF_CHATTERBOX_PYTHON", str(tmp_path / "nope" / "python"))
    assert vo.main([str(video)]) == 2
    printed = capsys.readouterr().out.strip().splitlines()
    assert len(printed) == 1 and "CF_CHATTERBOX_PYTHON" in printed[0] and "nope" in printed[0]


def test_worker_env_is_offline(tmp_path, worker_log, monkeypatch):
    monkeypatch.delenv("HF_HUB_OFFLINE", raising=False)
    video = make_video(tmp_path, {"s01": [line("Hi there.", 4, 30)]})
    assert run(video) == 0
    (job,) = jobs(worker_log)
    assert job["HF_HUB_OFFLINE"] == "1"
    assert job["model"] == "chatterbox" and job["device"] == "auto"
    assert set(job["job"]) == {"text", "out", "seed", "exaggeration", "cfg_weight", "temperature", "prompt"}


def test_grow_keeps_the_punchline_deadpan_hold(tmp_path, worker_log):
    fits = make_video(tmp_path / "a", {"s05": [line("Wrong kitchen.", 14, 22, "vex")]})
    assert run(fits, grow=True) == 0
    assert lines_of(fits)["s05.l1"]["dur_f"] == 28
    assert schema.check_path(fits).problems == []

    out: list[str] = []
    tight = make_video(tmp_path / "b", {"s05": [line("Wrong kitchen.", 20, 22, "vex")]})
    assert run(tight, out, grow=True) == 1
    assert lines_of(tight)["s05.l1"]["dur_f"] == 22
    assert index(tight)["s05.l1"]["status"] == "failed"
    assert any("s05.l1:" in x and "dur_f to >= 28" in x for x in out)


def ebur128(path: Path) -> tuple[float, float]:
    import re
    import subprocess

    err = subprocess.run(["ffmpeg", "-nostats", "-i", str(path), "-af", "ebur128=peak=true", "-f", "null", "-"],
                         capture_output=True, text=True, check=True).stderr
    summary = err[err.rindex("Summary:"):]
    return (float(re.search(r"I:\s+(-?[\d.]+) LUFS", summary).group(1)),
            float(re.search(r"Peak:\s+(-?[\d.]+) dBFS", summary).group(1)))


def test_fitted_line_is_minus_14_on_the_stereo_bus_and_peaks_at_most_minus_1(tmp_path, worker_log):
    video = make_video(tmp_path, {"s02": [line("PEAKY narration, take one.", 4, 60)]})
    assert run(video) == 0
    entry = index(video)["s02.l1"]
    lufs, peak = ebur128(video / "toon" / entry["file"])
    assert abs(lufs - -17.01) <= 0.5
    assert peak <= -1.0
    assert abs(entry["lufs"] - lufs) <= 0.2
    assert entry["bus_lufs"] == pytest.approx(entry["lufs"] + 3.01, abs=0.01)
    assert abs(entry["bus_lufs"] - -14) <= 0.5
    assert entry["true_peak_dbtp"] <= -1.0
    assert entry["limiter_gr_db"] > 0


def test_limiter_holds_the_true_peak_not_the_sample_peak():
    import numpy as np

    from cf.toon import tokens

    style = tokens.load_style()
    n = np.arange(2 * 48000)
    burst = (n % 24000) < 240
    take = 0.15 * np.sin(2 * np.pi * 220 * n / 48000) * ~burst + 0.9 * np.sin(np.pi / 2 * n + np.pi / 4) * burst
    audio, _ = vo.normalise(take, style)
    lufs, peak = vo.measure(audio, style)
    assert peak <= -1.0
    assert abs(lufs - -17.01) <= 0.5


def test_short_word_reaches_the_same_mono_target_as_a_full_line():
    import numpy as np

    from cf.toon import tokens

    style = tokens.load_style()
    t = np.arange(int(0.54 * 48000)) / 48000
    word = 0.7 * np.exp(-t / 0.07) * np.sin(2 * np.pi * 180 * t) + 0.04 * np.sin(2 * np.pi * 220 * t)
    slot = np.pad(word, (0, 18 * 1600 - len(word)))
    audio, _ = vo.normalise(slot, style)
    lufs, peak = vo.check_level("s08.l1", audio, style)
    assert peak <= -1.0
    assert abs(lufs - vo.mono_target_lufs(style)) <= vo.LUFS_TOLERANCE
    assert vo.mono_target_lufs(style) == pytest.approx(-17.01, abs=0.005)


def test_grow_uses_tempo_within_the_room_before_the_next_line(tmp_path, worker_log):
    video = make_video(tmp_path, {"s03": [line("Wrong kitchen.", 8, 22, "vex"), line("Hi.", 34, 8, "milo")]})
    assert run(video, grow=True) == 0
    entry = index(video)["s03.l1"]
    assert lines_of(video)["s03.l1"]["dur_f"] == 26
    assert entry["grown_from"] == 22
    assert 1.05 < entry["tempo"] <= 1.12


def test_cached_rerun_keeps_grown_from(tmp_path, worker_log):
    video = make_video(tmp_path, {"s03": [line("Wrong kitchen.", 8, 22, "vex")], "s05": [line("Hi there.", 4, 30)]})
    assert run(video, grow=True) == 0
    assert run(video, grow=True) == 0
    entry = index(video)["s03.l1"]
    assert entry["status"] == "cached" and entry["grown_from"] == 22
    assert lines_of(video)["s03.l1"]["dur_f"] == 28


def test_refit_with_new_target_writes_a_new_file_and_keeps_the_old(tmp_path, worker_log):
    import copy

    from cf.toon import tokens

    video = make_video(tmp_path, {"s01": [line("Hi there.", 4, 30)]})
    assert run(video) == 0
    old = index(video)["s01.l1"]
    old_bytes = (video / "toon" / old["file"]).read_bytes()
    assert old["file"].endswith(f"-30f-{old['fit_key'][:6]}.wav")
    style = copy.deepcopy(tokens.load_style())
    style["audio"]["target_lufs"] -= 3
    assert run(video, style=style) == 0
    new = index(video)["s01.l1"]
    assert new["fit_key"] != old["fit_key"] and new["file"] != old["file"]
    assert lines_of(video)["s01.l1"]["vo"] == new["file"]
    assert (video / "toon" / old["file"]).read_bytes() == old_bytes
    assert abs(new["lufs"] - (old["lufs"] - 3)) <= 0.5


HANGS = """
import json, subprocess, sys, time, wave
req = json.load(sys.stdin)
print(json.dumps({"load_s": 0.0, "device": "fake"}), flush=True)
first = req["jobs"][0]
with wave.open(first["out"], "wb") as w:
    w.setnchannels(1)
    w.setsampwidth(2)
    w.setframerate(24000)
    w.writeframes(b"\\x00\\x10" * 12000)
print(json.dumps({"out": first["out"], "seconds": 0.5}), flush=True)
subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
time.sleep(60)
"""


def test_worker_timeout_kills_and_names_the_line(tmp_path, worker_log, capsys):
    import time

    hang = tmp_path / "hang.py"
    hang.write_text(HANGS)
    video = make_video(tmp_path, {"s01": [line("Hi there.", 4, 30)], "s02": [line("Second line.", 10, 30)]})
    t0 = time.monotonic()
    with pytest.raises(vo.VoError) as e:
        vo.run(video, python=sys.executable, worker=hang, out=[].append, worker_timeout=1)
    assert time.monotonic() - t0 < 10
    msg = str(e.value)
    assert "\n" not in msg and msg.startswith("s02.l1:") and "1 s" in msg


def test_failed_fit_clears_vo_and_marks_stale(tmp_path, worker_log):
    video = make_video(tmp_path, {"s01": [line("Hi there.", 4, 30)], "s03": [line("Wrong kitchen.", 8, 30, "vex")]})
    assert run(video) == 0
    old = lines_of(video)["s03.l1"]["vo"]
    ep = episode(video)
    ep["scenes"][1]["shots"][0]["lines"][0]["dur_f"] = 22
    (video / "toon" / "episode.json").write_text(json.dumps(ep, indent=2) + "\n", encoding="utf-8")
    assert lines_of(video)["s03.l1"]["dur_f"] == 22
    out: list[str] = []
    assert run(video, out) == 1
    assert lines_of(video)["s03.l1"]["vo"] is None
    entry = index(video)["s03.l1"]
    assert entry["status"] == "failed" and entry["file"] is None
    assert entry["stale"].startswith(f"{old} cleared: s03.l1: speech")
    assert index(video)["s01.l1"]["stale"] is None
    assert schema.check_path(video).problems == []


def test_validate_rejects_a_take_whose_key_is_another_voice(tmp_path, worker_log):
    video = make_video(tmp_path, {"s01": [line("Hi there.", 4, 30)], "s02": [line("Other line.", 10, 30, "milo")]})
    assert run(video) == 0
    assert schema.check_path(video).problems == []
    ep = episode(video)
    ep["cast"]["narrator"]["voice"] = {"seed": 7}
    (video / "toon" / "episode.json").write_text(json.dumps(ep, indent=2) + "\n", encoding="utf-8")
    (problem,) = schema.check_path(video).problems
    assert problem.startswith("s01.l1 vo:") and "another text or voice" in problem
    (video / "toon" / "vo" / "vo-index.json").unlink()
    (problem,) = schema.check_path(video).problems
    assert problem.startswith("s01.l1 vo:") and "another text or voice" in problem


def test_grow_leaves_the_next_lines_early_start_slack(tmp_path, worker_log):
    video = make_video(tmp_path, {"s02": [line("Wrong kitchen.", 4, 22, "vex"), line("Hi there friend.", 32, 25)]})
    out: list[str] = []
    run(video, out, grow=True)
    lines = lines_of(video)
    assert lines["s02.l1"]["dur_f"] == 25
    assert index(video)["s02.l1"]["grown_from"] == 22
    assert 1.09 < index(video)["s02.l1"]["tempo"] <= 1.12


def test_refit_with_only_after_a_voice_change_keeps_grown_from(tmp_path, worker_log):
    video = make_video(tmp_path, {"s03": [line("Wrong kitchen.", 8, 22, "vex")], "s05": [line("Hi there.", 4, 30)]})
    assert run(video, grow=True) == 0
    assert index(video)["s03.l1"]["grown_from"] == 22
    ep = episode(video)
    ep["cast"]["vex"]["voice"] = {"seed": 3}
    (video / "toon" / "episode.json").write_text(json.dumps(ep, indent=2) + "\n", encoding="utf-8")
    assert run(video, only=["s03.l1"]) == 0
    entry = index(video)["s03.l1"]
    assert entry["status"] == "new" and entry["grown_from"] == 22 and entry["dur_f"] == 28
    assert lines_of(video)["s03.l1"]["dur_f"] == 28

    ep = episode(video)
    ep["scenes"][1]["shots"][0]["lines"][0]["dur_f"] = 32
    (video / "toon" / "episode.json").write_text(json.dumps(ep, indent=2) + "\n", encoding="utf-8")
    assert run(video, only=["s03.l1"]) == 0
    assert index(video)["s03.l1"]["grown_from"] is None


HANGS_ON_EXIT = """
import json, sys, time, wave
req = json.load(sys.stdin)
print(json.dumps({"load_s": 0.0, "device": "fake"}), flush=True)
for job in req["jobs"]:
    with wave.open(job["out"], "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(24000)
        w.writeframes(b"\\x00\\x10" * 12000)
    print(json.dumps({"out": job["out"], "seconds": 0.5}), flush=True)
time.sleep(60)
"""


def test_worker_timeout_after_the_last_take_says_it_hung_on_exit(tmp_path, worker_log):
    hang = tmp_path / "hang_on_exit.py"
    hang.write_text(HANGS_ON_EXIT)
    video = make_video(tmp_path, {"s01": [line("Hi there.", 4, 30)], "s02": [line("Second line.", 10, 30)]})
    with pytest.raises(vo.VoError) as e:
        vo.run(video, python=sys.executable, worker=hang, out=[].append, worker_timeout=1)
    msg = str(e.value)
    assert "\n" not in msg and "every line was made" in msg and "hung on exit" in msg and "1 s" in msg
