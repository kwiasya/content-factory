import json
import shutil
import wave
from pathlib import Path

import pytest

from cf.rbx import __main__ as cli
from cf.rbx.blender import render

FIXTURE = Path(__file__).parent / "fixtures" / "lbf-keep-away.json"


def _wav(path, seconds, rate=48000):
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(b"\0\0\0\0" * round(seconds * rate))
    return path


@pytest.fixture
def long_video(tmp_path):
    doc = json.loads(FIXTURE.read_text(encoding="utf-8"))
    (tmp_path / "episode.json").write_text(json.dumps(doc), encoding="utf-8")
    total = sum(shot["frames"] for shot in doc["shots"])
    frames = tmp_path / "frames"
    frames.mkdir()
    for i in range(total):
        (frames / f"{i:04d}.webp").touch()
    return tmp_path, frames, total


def test_props_kind_long_writes_rbxlong_props(long_video):
    video, frames, total = long_video
    audio = _wav(video / "mix.wav", total / 30)
    out = video / "rbxlong.json"
    assert cli.main(["props", str(video), "--kind", "long", "--frames", str(frames), "--audio", str(audio),
                     "--out", str(out)]) == 0
    props = json.loads(out.read_text(encoding="utf-8"))
    assert props["total_frames"] == total and props["frame_ext"] == ".webp"
    assert props["audio"] == str(audio.resolve())


@pytest.mark.parametrize("off_frames", [-1.6, 1.6])
def test_props_kind_long_refuses_a_mix_of_another_length(long_video, capsys, off_frames):
    video, frames, total = long_video
    audio = _wav(video / "mix.wav", (total + off_frames) / 30)
    out = video / "rbxlong.json"
    assert cli.main(["props", str(video), "--kind", "long", "--frames", str(frames), "--audio", str(audio),
                     "--out", str(out)]) == 1
    assert "frames" in capsys.readouterr().out and not out.exists()


def test_props_kind_long_accepts_a_mix_within_one_frame(long_video):
    video, frames, total = long_video
    audio = _wav(video / "mix.wav", (total + 0.9) / 30)
    assert cli.main(["props", str(video), "--kind", "long", "--frames", str(frames), "--audio", str(audio),
                     "--out", str(video / "rbxlong.json")]) == 0


def test_props_kind_long_refuses_audio_that_is_not_a_wav(long_video, capsys):
    video, frames, _ = long_video
    audio = video / "mix.wav"
    audio.write_bytes(b"ID3 not a wave file")
    assert cli.main(["props", str(video), "--kind", "long", "--frames", str(frames), "--audio", str(audio),
                     "--out", str(video / "rbxlong.json")]) == 1
    assert "WAV" in capsys.readouterr().out


def test_long_mixes_skip_the_shorts_gap_report():
    doc = json.loads(FIXTURE.read_text(encoding="utf-8"))
    assert cli.gap_report({"cues": []}, doc) == []


def test_screens_builds_the_library_into_the_video(tmp_path, monkeypatch):
    built = []
    monkeypatch.setattr(cli, "build_screens", lambda out: built.append(out) or out / "screens.json")
    (tmp_path / "episode.json").write_text(FIXTURE.read_text(encoding="utf-8"), encoding="utf-8")
    assert cli.main(["screens", str(tmp_path)]) == 0
    assert built == [tmp_path / "screens"] and built[0].is_dir()


def test_render_runs_the_blender_builder(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(cli.subprocess, "run", lambda cmd, **kw: calls.append((cmd, kw)) or
                        type("Done", (), {"returncode": 0})())
    monkeypatch.setenv("CF_BLENDER", "/opt/blender")
    (tmp_path / "episode.json").write_text(FIXTURE.read_text(encoding="utf-8"), encoding="utf-8")
    out = tmp_path / "renders"
    assert cli.main(["render", str(tmp_path), "--out", str(out), "--shots", "s001", "--frames", "0-3"]) == 0
    (cmd, kw), = calls
    assert cmd[0] == "/opt/blender" and "-b" in cmd and "--factory-startup" in cmd
    assert cmd[cmd.index("--python") + 1].endswith("src/cf/rbx/blender/build.py")
    tail = cmd[cmd.index("--") + 1:]
    assert tail == [str(tmp_path / "episode.json"), "--out", str(out), "--shots", "s001", "--frames", "0-3"]
    assert "src" in kw["env"]["PYTHONPATH"]


def test_render_space_covers_the_frames_and_a_floor(tmp_path, monkeypatch):
    gib = 1024 ** 3
    need = render.render_bytes(1000, (2160, 3840))
    assert need == round(1000 * 2160 * 3840 * render.BYTES_PER_PIXEL) + 10 * gib
    monkeypatch.setattr(shutil, "disk_usage", lambda p: type("U", (), {"free": need - 1})())
    with pytest.raises(OSError, match="1000 frames"):
        render.check_render_space(tmp_path, 1000, (2160, 3840))
    monkeypatch.setattr(shutil, "disk_usage", lambda p: type("U", (), {"free": need})())
    render.check_render_space(tmp_path, 1000, (2160, 3840))


def test_props_kind_long_names_a_float_wav(long_video, capsys):
    import subprocess as sp

    video, frames, _ = long_video
    audio = video / "mix.wav"
    doc = json.loads((video / "episode.json").read_text(encoding="utf-8"))
    seconds = sum(s["frames"] for s in doc["shots"]) / doc["fps"]
    sp.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", f"anullsrc=r=48000:cl=stereo:d={seconds}",
            "-c:a", "pcm_f32le", str(audio)], check=True)
    assert cli.main(["props", str(video), "--kind", "long", "--frames", str(frames), "--audio", str(audio),
                     "--out", str(video / "rbxlong.json")]) == 1
    assert "float WAV; mix as s16le" in capsys.readouterr().out


def test_render_refuses_audio_for_a_long_episode_and_names_props_kind_long(tmp_path, monkeypatch, capsys):
    calls = []
    monkeypatch.setattr(cli.subprocess, "run", lambda cmd, **kw: calls.append(cmd))
    (tmp_path / "episode.json").write_text(FIXTURE.read_text(encoding="utf-8"), encoding="utf-8")
    assert cli.main(["render", str(tmp_path), "--out", str(tmp_path / "r"), "--audio", "mix.wav"]) == 2
    assert calls == [] and "cf.rbx props <episode> --kind long" in capsys.readouterr().out
