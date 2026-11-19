import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("collect_eleven_audio", ROOT / "tools" / "collect_eleven_audio.py")
collect = importlib.util.module_from_spec(spec)
spec.loader.exec_module(collect)


def put(folder: Path, stem: str, meta: dict, audio: bytes, ext: str = ".wav") -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{stem}.json").write_text(json.dumps(meta))
    (folder / f"{stem}{ext}").write_bytes(audio)
    return folder / f"{stem}{ext}"


def sfx(text: str) -> dict:
    return {"endpoint": "/sound-generation", "body": {"text": text, "model_id": "eleven_text_to_sound_v2"},
            "seconds": 1.0}


def build(videos: Path) -> None:
    put(videos / "duke/audio/sfx", "pop", sfx("a pop"), b"pop")
    put(videos / "duke/audio/sfx", "bell-1", {"family": "bell", "text": "a bell", "seconds": 1.0}, b"bell")
    put(videos / "duke/scene/archive/old/audio/sfx", "pop", sfx("a pop"), b"pop")
    put(videos / "duke/audio/music", "theme-t1",
        {"endpoint": "/music", "body": {"model_id": "music_v1",
                                        "composition_plan": {"positive_global_styles": ["calm", "92 BPM"],
                                                             "sections": []}}}, b"theme")
    put(videos / "bench/sound/amb", "amb_barn",
        {"request": {"text": "an old barn", "model_id": "eleven_text_to_sound_v3"}, "seconds": 30.0}, b"barn")
    put(videos / "bench/sound/music", "cand-c1",
        {"request": {"model_id": "music_v2_5", "composition_plan": {"chunks": [{"text": "drone"}]}}}, b"c1")
    (videos / "bench/sound/music/cand-c1.mp3").write_bytes(b"c1-mp3")
    put(videos / "bench/sound/sfx", "pop_p0", {"derived_from": "x", "source": "ElevenLabs"}, b"derived")
    put(videos / "bench/sound/sfx", "horse", {"source": "freesound"}, b"horse")
    put(videos / "bench/voices", "line", {"voice": "eleven", "model": "eleven_v3"}, b"vo")


def test_collects_raw_outputs_once_each(tmp_path, capsys):
    videos, pack = tmp_path / "videos", tmp_path / "pack"
    build(videos)
    assert collect.main(["--videos-root", str(videos), "--pack-root", str(pack)]) == 0
    files = sorted(str(p.relative_to(pack)) for d in ("sfx", "music") for p in (pack / d).rglob("*") if p.is_file())
    assert files == ["music/bench/bench-cand-c1.wav", "music/duke/duke-theme-t1.wav",
                     "sfx/bench/amb/amb_barn.wav", "sfx/duke/bell-1.wav", "sfx/duke/pop.wav"]
    rows = {r["rel"]: r for r in json.loads((pack / "MANIFEST.json").read_text())["rows"]}
    assert rows["sfx/duke/bell-1.wav"]["model"] == "eleven_text_to_sound_v2"
    assert rows["music/duke/duke-theme-t1.wav"]["prompt"] == "calm, 92 BPM"
    assert rows["music/bench/bench-cand-c1.wav"]["prompt"] == "drone"
    assert rows["sfx/duke/pop.wav"]["sources"] == sorted([str(videos / "duke/audio/sfx/pop.wav"),
                                                          str(videos / "duke/scene/archive/old/audio/sfx/pop.wav")])
    meta = json.loads((pack / "_meta/sfx/bench/amb/amb_barn.wav.json").read_text())
    assert meta["prompt"] == "an old barn" and meta["sidecar"]["seconds"] == 30.0


def test_used_copy_wins_and_rerun_only_adds_sources(tmp_path, capsys):
    videos, pack = tmp_path / "videos", tmp_path / "pack"
    build(videos)
    used = tmp_path / "used.tsv"
    used.write_text(f"path\tused_in_final\n{videos / 'duke/scene/archive/old/audio/sfx/pop.wav'}\tyes\n")
    collect.main(["--videos-root", str(videos), "--pack-root", str(pack), "--used", str(used)])
    rows = json.loads((pack / "MANIFEST.json").read_text())["rows"]
    pop = next(r for r in rows if r["sha256"] == collect.hashlib.sha256(b"pop").hexdigest())
    assert pop["used_in_final"] == [str(videos / "duke/scene/archive/old/audio/sfx/pop.wav")]
    capsys.readouterr()

    put(videos / "wheat/audio/sfx", "pop", sfx("a pop"), b"pop")
    put(videos / "wheat/audio/sfx", "pop2", sfx("another pop"), b"pop2")
    collect.main(["--videos-root", str(videos), "--pack-root", str(pack)])
    out = capsys.readouterr().out
    assert "new: 1; existing rows gaining sources: 1;" in out
    rows = {r["sha256"]: r for r in json.loads((pack / "MANIFEST.json").read_text())["rows"]}
    pop = rows[collect.hashlib.sha256(b"pop").hexdigest()]
    assert pop["rel"] == "sfx/duke/pop.wav" and len(pop["sources"]) == 3
    assert len(pop["used_in_final"]) == 1
    meta = json.loads((pack / "_meta/sfx/duke/pop.wav.json").read_text())
    assert len(meta["sources"]) == 3 and meta["sidecar"]["body"]["text"] == "a pop"

    collect.main(["--videos-root", str(videos), "--pack-root", str(pack)])
    assert "new: 0; existing rows gaining sources: 0;" in capsys.readouterr().out
