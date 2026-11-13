import json
import subprocess
import wave
from pathlib import Path

import numpy as np
import pytest

from cf.toon import preview

REPO = Path(__file__).resolve().parents[1]
DEMO = REPO / "formats" / "cartoon" / "demo" / "episode.json"
FPS = 30
RATE = 48000


def tone(path: Path, seconds: float, channels: int = 1, amp: float = 0.5, hz: float = 440.0) -> str:
    t = np.arange(int(seconds * RATE)) / RATE
    x = (amp * np.sin(2 * np.pi * hz * t) * 32767).astype("<i2")
    with wave.open(str(path), "wb") as w:
        w.setnchannels(channels)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(np.repeat(x, channels).tobytes())
    return str(path)


def timeline(tmp_path: Path, *, vo=True, sfx=True, music=False, duration_f=90) -> dict:
    lines = [{"id": "s01.l1", "shot": "s01", "cast": "narrator", "text": "One two.", "record_f": 30, "dur_f": 30,
              "vo": tone(tmp_path / "vo.wav", 1.0)}] if vo else []
    fx = [{"id": "s02.x1", "file": tone(tmp_path / "fx.wav", 0.5, channels=2), "record_f": 60, "db": -6.0}] if sfx else []
    mu = [{"id": "m1", "file": tone(tmp_path / "mu.wav", 3.0, hz=220.0), "record_f": 0, "dur_f": 90, "db": -20.0,
           "fade_in_f": 9, "fade_out_f": 15}] if music else []
    return {"episode": "ep", "fps": FPS, "duration_f": duration_f,
            "shots": [{"id": "s01", "record_f": 0, "dur_f": 45, "deadpan_from_f": None},
                      {"id": "s02", "record_f": 45, "dur_f": duration_f - 45, "deadpan_from_f": None}],
            "lines": lines, "sfx": fx, "music": mu, "aspects": {"9x16": {"width": 1080, "height": 1920}}}


class FakeRenderer:
    def __init__(self):
        self.calls: list[dict] = []

    def render(self, timeline_path: Path, out_dir: Path, *, aspect: str, frames: tuple[int, int] | None,
               picture_only: bool, plate_only: bool, stills: list[int]) -> dict:
        tl = json.loads(Path(timeline_path).read_text())
        a, b = frames or (0, tl["duration_f"])
        self.calls.append({"aspect": aspect, "frames": frames, "picture_only": picture_only, "stills": stills})
        out_dir.mkdir(parents=True, exist_ok=True)
        mp4 = out_dir / f"fake-{a}-{b}.mp4"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"testsrc2=size=108x192:rate={FPS}",
                        "-frames:v", str(b - a), "-pix_fmt", "yuv420p", "-c:v", "libx264", str(mp4)], check=True)
        pngs = []
        for f in stills:
            png = out_dir / f"still-{aspect}-{f}.png"
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=size=108x192",
                            "-frames:v", "1", str(png)], check=True)
            pngs.append(str(png))
        return {"preview": str(mp4), "frames": b - a, "stills": pngs}


def audio(mp4: Path) -> np.ndarray:
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(mp4), "-map", "0:a:0", "-f", "f32le", "-ac", "2",
                          "-ar", str(RATE), "-"], capture_output=True, check=True).stdout
    return np.frombuffer(raw, dtype="<f4").reshape(-1, 2)


def peak(x: np.ndarray, a_s: float, b_s: float) -> float:
    return float(np.abs(x[int(a_s * RATE):int(b_s * RATE)]).max(initial=0.0))


def probe(mp4: Path) -> dict:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,nb_frames,channels:format=duration",
                          "-of", "json", str(mp4)], capture_output=True, text=True, check=True).stdout
    return json.loads(out)


def test_the_full_mix_places_vo_and_sfx_at_their_frames_and_gains(tmp_path):
    tl = timeline(tmp_path)
    rep = preview.build(tl, tmp_path / "video", renderer=FakeRenderer(), out=[].append)
    mp4 = Path(rep["out"])
    assert mp4 == tmp_path / "video" / "out" / "preview" / "ep-9x16.mp4"
    x = audio(mp4)
    assert abs(len(x) / RATE - 3.0) < 0.05
    assert peak(x, 0.0, 0.9) < 0.01
    assert 0.45 < peak(x[:, 0:1], 1.1, 1.9) < 0.55
    assert 0.45 < peak(x[:, 1:2], 1.1, 1.9) < 0.55
    assert 0.22 < peak(x, 2.1, 2.4) < 0.28
    assert peak(x, 2.6, 2.95) < 0.01
    streams = {s["codec_type"]: s for s in probe(mp4)["streams"]}
    assert int(streams["video"]["nb_frames"]) == 90
    assert streams["audio"]["channels"] == 2


def test_a_frame_range_starts_the_mix_inside_a_line(tmp_path):
    tl = timeline(tmp_path)
    fake = FakeRenderer()
    rep = preview.build(tl, tmp_path / "video", frames=(45, 90), renderer=fake, out=[].append)
    assert fake.calls[0]["frames"] == (45, 90)
    mp4 = Path(rep["out"])
    assert mp4.name == "ep-9x16-45-90.mp4"
    x = audio(mp4)
    assert abs(len(x) / RATE - 1.5) < 0.05
    assert 0.45 < peak(x, 0.05, 0.45) < 0.55
    assert 0.22 < peak(x, 0.55, 0.95) < 0.28
    assert peak(x, 1.05, 1.45) < 0.01


def test_the_graph_carries_the_plan_gains_and_music_fades(tmp_path):
    tl = timeline(tmp_path, vo=False, sfx=False, music=True)
    files, graph = preview.audio_graph(tl, 0, 90)
    assert files == [tl["music"][0]["file"]]
    assert "volume=-23.01dB" in graph
    assert "afade=t=in:st=0:d=0.3" in graph
    assert "afade=t=out:st=2.5:d=0.5" in graph


def test_shots_select_their_record_range(tmp_path):
    tl = timeline(tmp_path)
    assert preview.frame_range(tl, shots=["s02"]) == (45, 90)
    assert preview.frame_range(tl, shots=["s01", "s02"]) == (0, 90)
    assert preview.frame_range(tl) == (0, 90)
    with pytest.raises(preview.PreviewError, match="s09"):
        preview.frame_range(tl, shots=["s09"])


def test_nothing_placed_still_gives_a_silent_audio_stream_and_the_timing_line(tmp_path):
    tl = timeline(tmp_path, vo=False, sfx=False)
    rows: list[str] = []
    rep = preview.build(tl, tmp_path / "video", renderer=FakeRenderer(), out=rows.append)
    x = audio(Path(rep["out"]))
    assert abs(len(x) / RATE - 3.0) < 0.05
    assert peak(x, 0, 3) == 0.0
    timing = json.loads(rows[-1])
    assert set(timing) >= {"compile_s", "render_s", "ms_per_frame", "mux_s", "total_s", "lufs", "over_budget"}
    assert timing["lufs"] is None


def test_strip_and_stills_land_next_to_the_preview(tmp_path):
    tl = timeline(tmp_path, vo=False, sfx=False)
    fake = FakeRenderer()
    rep = preview.build(tl, tmp_path / "video", strip=3, stills=[("s02", 5)], renderer=fake, out=[].append)
    assert fake.calls[0]["stills"] == [50]
    assert Path(rep["strip"]).is_file() and rep["strip"].endswith("ep-9x16-strip.jpg")
    assert [Path(p).name for p in rep["stills"]] == ["ep-9x16-s02-f5.png"]
    assert Path(rep["stills"][0]).is_file()


def test_a_slow_render_is_reported_over_budget(tmp_path, monkeypatch):
    tl = timeline(tmp_path, vo=False, sfx=False)
    monkeypatch.setattr(preview, "SHOT_MS_PER_FRAME_MAX", 0.001)
    rep = preview.build(tl, tmp_path / "video", renderer=FakeRenderer(), out=[].append)
    assert "ms_per_frame" in " ".join(rep["timing"]["over_budget"])


def test_profile_times_each_shot(tmp_path):
    tl = timeline(tmp_path, vo=False, sfx=False)
    fake = FakeRenderer()
    rep = preview.build(tl, tmp_path / "video", profile=True, renderer=fake, out=[].append)
    assert [c["frames"] for c in fake.calls[1:]] == [(0, 45), (45, 90)]
    assert [r["shot"] for r in rep["profile"]] == ["s01", "s02"]
    assert all(r["ms_per_frame"] >= 0 for r in rep["profile"])


def test_run_compiles_the_episode_and_renders_from_the_compiled_timeline(tmp_path):
    fake = FakeRenderer()
    video = tmp_path / "toon-demo"
    rows: list[str] = []
    assert preview.run(video, episode=DEMO, renderer=fake, out=rows.append) == 0
    tl = json.loads((video / "toon" / "preview" / "timeline.json").read_text())
    mp4 = video / "out" / "preview" / f"{tl['episode']}-9x16.mp4"
    streams = {s["codec_type"]: s for s in probe(mp4)["streams"]}
    assert int(streams["video"]["nb_frames"]) == tl["duration_f"]
    assert "audio" in streams
    assert not (REPO / "formats" / "cartoon" / "demo" / "preview").exists()


class StartupRenderer(FakeRenderer):
    def render(self, *args, **kw) -> dict:
        import time
        time.sleep(0.3)
        got = super().render(*args, **kw)
        return {**got, "render_s": 0.001 * got["frames"]}


def test_budgets_and_profile_use_the_renderer_time_without_startup(tmp_path, monkeypatch):
    tl = timeline(tmp_path, vo=False, sfx=False)
    monkeypatch.setattr(preview, "SHOT_MS_PER_FRAME_MAX", 5.0)
    rep = preview.build(tl, tmp_path / "video", profile=True, renderer=StartupRenderer(), out=[].append)
    assert rep["timing"]["ms_per_frame"] == 1.0
    assert [r["ms_per_frame"] for r in rep["profile"]] == [1.0, 1.0]
    assert rep["timing"]["over_budget"] == []
