import json
import struct
import zlib
from pathlib import Path

import pytest

from cf.rbx import __main__ as cli
from cf.rbx.blender import look, render
from cf.rbx.blender.clock import frame_list

FIXTURE = Path(__file__).parent / "fixtures" / "lbf-keep-away.json"


def _png(path, width, height):
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    rows = b"".join(b"\0" + b"\0\0\0" * width for _ in range(height))
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
                     + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))
    return path


def _webp(path, width, height, *, riff_extra=0):
    bits = (width - 1) | (height - 1) << 14
    payload = b"\x2f" + struct.pack("<I", bits) + b"\0" * 5
    body = b"WEBP" + b"VP8L" + struct.pack("<I", len(payload)) + payload
    path.write_bytes(b"RIFF" + struct.pack("<I", len(body) + riff_extra) + body)
    return path


def test_frame_size_reads_a_complete_png(tmp_path):
    assert render.frame_size(_png(tmp_path / "0000.png", 6, 4)) == (6, 4)


@pytest.mark.parametrize("cut", [0, 8, 30, -1, -12])
def test_a_partial_png_has_no_size(tmp_path, cut):
    path = _png(tmp_path / "0000.png", 6, 4)
    data = path.read_bytes()
    path.write_bytes(data[:cut])
    assert render.frame_size(path) is None


def test_frame_size_reads_a_lossless_webp_and_refuses_a_cut_one(tmp_path):
    assert render.frame_size(_webp(tmp_path / "0000.webp", 1920, 1080)) == (1920, 1080)
    assert render.frame_size(_webp(tmp_path / "0001.webp", 1920, 1080, riff_extra=4)) is None
    assert render.frame_size(tmp_path / "missing.webp") is None


def test_todo_frames_redoes_missing_partial_and_wrong_size_stills(tmp_path):
    _png(tmp_path / "0000.png", 8, 6)
    _png(tmp_path / "0001.png", 4, 3)
    (tmp_path / "0002.png").write_bytes(b"")
    _png(tmp_path / "0004.png", 8, 6)
    assert render.todo_frames(tmp_path, [0, 1, 2, 3, 4], (8, 6), "PNG") == [1, 2, 3]


def test_split_frames_gives_each_process_a_contiguous_balanced_run():
    assert render.split_frames(list(range(10)), 3) == [[0, 1, 2, 3], [4, 5, 6], [7, 8, 9]]
    assert render.split_frames([5, 6], 3) == [[5], [6]]
    assert render.split_frames([], 2) == []
    assert render.split_frames([3, 1, 2], 1) == [[1, 2, 3]]
    for jobs in (0, 4):
        with pytest.raises(ValueError, match="1 to 3"):
            render.split_frames([1], jobs)


def test_frame_ranges_round_trips_through_frame_list():
    frames = [0, 1, 2, 5, 7, 8]
    assert render.frame_ranges(frames) == "0-2,5,7-8"
    assert sorted(frame_list(render.frame_ranges(frames))) == frames


def test_final_renders_twice_the_canvas_and_preview_at_it():
    assert look.render_scale("final") == 2 and look.render_scale("preview") == 1
    assert look.render_scale() == 2
    assert look.render_size("vertical_full") == (2160, 3840)
    assert look.render_size("vertical_full", "preview") == (1080, 1920)
    assert look.render_size("landscape") == (3840, 2160)
    assert look.render_size("vertical") == (2160, 2580)
    with pytest.raises(ValueError, match="final, preview"):
        look.render_scale("4k")


def test_render_space_comes_from_the_measured_bytes_per_pixel():
    # Measured 2026-11-29: PNG stills 1.00-1.22 B/px (ep01 v06 1080x1290 max 1.222, 4K full 1.01), WebP 0.6-0.8.
    assert render.BYTES_PER_PIXEL >= 1.22
    floor = render.FLOOR_GIB * 1024 ** 3
    assert render.render_bytes(100, (2160, 3840)) == round(100 * 2160 * 3840 * render.BYTES_PER_PIXEL) + floor
    assert render.render_bytes(100, (2160, 3840)) - floor > 100 * 8.3 * 1024 ** 2


def test_todo_frames_redoes_whole_stills_of_another_fingerprint(tmp_path):
    for f in range(4):
        _png(tmp_path / f"{f:04d}.png", 8, 6)
    render.record_fingerprints(tmp_path, {0: "a", 1: "b", 2: "a"})
    assert render.read_fingerprints(tmp_path) == {0: "a", 1: "b", 2: "a"}
    assert render.todo_frames(tmp_path, [0, 1, 2, 3], (8, 6), "PNG", fingerprint="a") == [1, 3]
    assert render.todo_frames(tmp_path, [0, 1, 2, 3], (8, 6), "PNG") == []
    render.record_fingerprints(tmp_path, {1: "a", 3: "a"})
    assert render.todo_frames(tmp_path, [0, 1, 2, 3], (8, 6), "PNG", fingerprint="a") == []


def test_shot_fingerprint_follows_the_look_the_size_and_the_shot_picture(monkeypatch):
    doc = json.loads(FIXTURE.read_text(encoding="utf-8"))
    shot = doc["shots"][0]
    base = render.shot_fingerprint(doc, shot, 0, (3840, 2160))
    assert base == render.shot_fingerprint(json.loads(json.dumps(doc)), dict(shot), 0, (3840, 2160))
    assert base != render.shot_fingerprint(doc, shot, 0, (1920, 1080))
    assert base != render.shot_fingerprint(doc, shot, 12, (3840, 2160))
    assert base != render.shot_fingerprint(doc, {**shot, "camera": "wide" if shot["camera"] != "wide" else "medium"},
                                           0, (3840, 2160))
    assert base == render.shot_fingerprint(doc, {**shot, "sound": [{"kind": "hit", "at": 0, "hint": "x"}],
                                                 "notes": "changed"}, 0, (3840, 2160))
    assert base == render.shot_fingerprint({**doc, "title": "Another title", "notes": "x"}, shot, 0, (3840, 2160))
    original = look.load_preset
    monkeypatch.setattr(look, "load_preset", lambda *a, **kw: {**original(*a, **kw), "samples": 16})
    assert base != render.shot_fingerprint(doc, shot, 0, (3840, 2160))


def _episode(tmp_path):
    (tmp_path / "episode.json").write_text(FIXTURE.read_text(encoding="utf-8"), encoding="utf-8")
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def _fake_popen(calls, code=0):
    class Proc:
        def __init__(self, cmd, **kw):
            calls.append((cmd, kw))
            self.returncode = code

        def wait(self, timeout=None):
            return self.returncode

    return Proc


def test_render_passes_size_and_resume_to_one_builder(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(cli.subprocess, "run", lambda cmd, **kw: calls.append(cmd) or
                        type("Done", (), {"returncode": 0})())
    _episode(tmp_path)
    out = tmp_path / "r"
    assert cli.main(["render", str(tmp_path), "--out", str(out), "--size", "preview", "--resume"]) == 0
    cmd, = calls
    tail = cmd[cmd.index("--") + 1:]
    assert tail[tail.index("--size") + 1] == "preview" and "--resume" in tail and "--part" not in tail


def test_render_jobs_split_the_frames_over_parallel_builders(tmp_path, monkeypatch):
    calls, finished = [], []
    monkeypatch.setattr(cli.subprocess, "Popen", _fake_popen(calls))
    monkeypatch.setattr(cli, "_finish_split", lambda *a, **kw: finished.append(a) or 0)
    doc = _episode(tmp_path)
    first = doc["shots"][0]
    out = tmp_path / "r"
    assert cli.main(["render", str(tmp_path), "--out", str(out), "--shots", first["id"], "--jobs", "2"]) == 0
    assert len(calls) == 2
    parts = []
    for i, (cmd, kw) in enumerate(calls, 1):
        tail = cmd[cmd.index("--") + 1:]
        assert tail[tail.index("--part") + 1] == f"{i}/2"
        assert tail[tail.index("--shots") + 1] == first["id"]
        parts.append(sorted(frame_list(tail[tail.index("--frames") + 1])))
        assert kw["stdout"].name.endswith(f"render-part{i}.log") and kw["stdout"].mode == "a"
    assert parts[0] + parts[1] == list(range(first["frames"]))
    assert abs(len(parts[0]) - len(parts[1])) <= 1
    assert len(finished) == 1


def test_render_jobs_with_resume_split_only_the_unfinished_frames(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(cli.subprocess, "Popen", _fake_popen(calls))
    monkeypatch.setattr(cli, "_finish_split", lambda *a, **kw: 0)
    doc = _episode(tmp_path)
    first = doc["shots"][0]
    out = tmp_path / "r"
    (out / "frames").mkdir(parents=True)
    size = look.render_size(look.picture_key(doc), "preview")
    ext = look.preset(look.picture_key(doc))["file_format"]
    for f in range(first["frames"] - 4):
        (_png if ext == "PNG" else _webp)(out / "frames" / f"{f:04d}.{ext.lower()}", *size)
    fingerprint = render.shot_fingerprint(doc, first, 0, size)
    render.record_fingerprints(out / "frames", {f: fingerprint for f in range(first["frames"] - 6)})
    render.record_fingerprints(out / "frames", {first["frames"] - 6: "stale", first["frames"] - 5: fingerprint})
    assert cli.main(["render", str(tmp_path), "--out", str(out), "--shots", first["id"], "--jobs", "2",
                     "--size", "preview", "--resume"]) == 0
    frames = sorted(f for cmd, _ in calls for f in frame_list(cmd[cmd.index("--frames") + 1]))
    assert frames == [first["frames"] - 6] + list(range(first["frames"] - 4, first["frames"]))


def test_render_jobs_refuse_more_than_three_and_report_a_failed_part(tmp_path, monkeypatch, capsys):
    _episode(tmp_path)
    with pytest.raises(SystemExit):
        cli.main(["render", str(tmp_path), "--out", str(tmp_path / "r"), "--jobs", "4"])
    calls = []
    monkeypatch.setattr(cli.subprocess, "Popen", _fake_popen(calls, code=1))
    monkeypatch.setattr(cli, "_finish_split", lambda *a, **kw: pytest.fail("finished after a failed part"))
    assert cli.main(["render", str(tmp_path), "--out", str(tmp_path / "r"), "--jobs", "2"]) == 1
    assert "part 1/2 failed" in capsys.readouterr().out


def test_split_parts_merge_their_framing_without_losing_shots(tmp_path):
    import subprocess
    import sys

    path = tmp_path / "framing.json"
    script = ("import sys\nfrom cf.rbx.zones import write_framing\n"
              "for i in range(40):\n"
              "    sid = f'{sys.argv[1]}{i:02d}'\n"
              "    write_framing(sys.argv[2], (1080, 1920), (0, 480, 1080, 1290), "
              "{sid: {'start': i, 'frames': 1, 'heads': {}}})\n")
    env = {"PYTHONPATH": str(Path(__file__).resolve().parents[2] / "src")}
    procs = [subprocess.Popen([sys.executable, "-c", script, tag, str(path)], env=env) for tag in "ab"]
    assert [p.wait(timeout=60) for p in procs] == [0, 0]
    shots = json.loads(path.read_text())["shots"]
    assert len(shots) == 80
    from cf.rbx.zones import framed_shots

    assert framed_shots(path, (1080, 1920)) == set(shots) and framed_shots(path, (2160, 3840)) == set()


def test_write_framing_makes_its_folder(tmp_path):
    from cf.rbx.zones import write_framing

    path = write_framing(tmp_path / "new" / "framing.json", (1080, 1920), (0, 480, 1080, 1290),
                         {"s01": {"start": 0, "frames": 1, "heads": {}}})
    assert list(json.loads(path.read_text())["shots"]) == ["s01"]


def _short(tmp_path):
    doc = json.loads(FIXTURE.read_text(encoding="utf-8"))
    doc.update(format="roblox-family", aspect="vertical", layout="full", schema="cf-rbx-episode/2")
    (tmp_path / "episode.json").write_text(json.dumps(doc), encoding="utf-8")
    return doc


def test_render_jobs_resume_rebuilds_the_framing_a_whole_shot_lacks(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(cli.subprocess, "Popen", _fake_popen(calls))
    monkeypatch.setattr(cli, "_finish_split", lambda *a, **kw: 0)
    doc = _short(tmp_path)
    first, second = doc["shots"][:2]
    out = tmp_path / "r"
    (out / "frames").mkdir(parents=True)
    size = look.render_size("vertical_full", "preview")
    records = {}
    start = 0
    for shot in (first, second):
        for f in range(start, start + shot["frames"]):
            _png(out / "frames" / f"{f:04d}.png", *size)
            records[f] = render.shot_fingerprint(doc, shot, start, size)
        start += shot["frames"]
    render.record_fingerprints(out / "frames", records)
    from cf.rbx.zones import write_framing

    write_framing(out / "framing.json", (1080, 1920), (0, 480, 1080, 1290),
                  {first["id"]: {"start": 0, "frames": first["frames"], "heads": {}}})
    shots = f"{first['id']},{second['id']}"
    assert cli.main(["render", str(tmp_path), "--out", str(out), "--shots", shots, "--jobs", "2",
                     "--size", "preview", "--resume"]) == 0
    frames = sorted(f for cmd, _ in calls for f in frame_list(cmd[cmd.index("--frames") + 1]))
    assert frames == [first["frames"]]


def test_render_jobs_refuse_blend(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(cli.subprocess, "Popen", lambda *a, **kw: pytest.fail("launched a part"))
    _episode(tmp_path)
    assert cli.main(["render", str(tmp_path), "--out", str(tmp_path / "r"), "--jobs", "2", "--blend"]) == 2
    assert "--blend" in capsys.readouterr().out


def test_part_logs_keep_earlier_runs_under_a_header(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(cli.subprocess, "Popen", _fake_popen(calls))
    monkeypatch.setattr(cli, "_finish_split", lambda *a, **kw: 0)
    _episode(tmp_path)
    out = tmp_path / "r"
    for _ in range(2):
        assert cli.main(["render", str(tmp_path), "--out", str(out), "--frames", "0-5", "--jobs", "2"]) == 0
    log = (out / "render-part1.log").read_text(encoding="utf-8")
    assert log.count("=== cf.rbx render part 1/2") == 2 and "frames 0-2" in log


@pytest.mark.parametrize("fixture", [FIXTURE, Path(__file__).parent / "fixtures" / "world" / "episode.json"],
                         ids=["roblox-family-long", "roblox-world"])
def test_render_jobs_resume_fingerprints_against_the_episode_style_as_the_builder_does(tmp_path, monkeypatch,
                                                                                      fixture):
    from cf.rbx import zones
    from cf.rbx.blender.clock import Clock

    monkeypatch.setattr(cli.subprocess, "Popen", lambda *a, **kw: pytest.fail(f"launched a part: {a[0]}"))
    monkeypatch.setattr(cli, "_finish_split", lambda *a, **kw: 0)
    doc = json.loads(fixture.read_text(encoding="utf-8"))
    (tmp_path / "episode.json").write_text(json.dumps(doc), encoding="utf-8")
    clock = Clock(doc)
    first = clock.order[0]
    picture = look.picture_key(doc)
    size, ext = look.render_size(picture, "preview"), look.preset(picture)["file_format"]
    out = tmp_path / "r"
    try:
        look.use_style(zones.episode_style(doc))  # the builder's state when it records
        builder = render.shot_fingerprint(doc, clock.shots[first], 0, size)
    finally:
        look.use_style(None)
    assert builder == render.shot_fingerprint(doc, clock.shots[first], 0, size)
    frames = range(*clock.span(first))
    (out / "frames").mkdir(parents=True)
    for f in frames:
        (_png if ext == "PNG" else _webp)(out / "frames" / f"{f:04d}.{ext.lower()}", *size)
    render.record_fingerprints(out / "frames", {f: builder for f in frames})
    if look.full_short(doc):
        zones.write_framing(out / "framing.json", look.preset(picture)["resolution"], look.frame_window(picture),
                            {first: {"start": 0, "frames": len(frames), "heads": {}}})
    assert cli.main(["render", str(tmp_path), "--out", str(out), "--shots", first, "--jobs", "2",
                     "--size", "preview", "--resume"]) == 0
