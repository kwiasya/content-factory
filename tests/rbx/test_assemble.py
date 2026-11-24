import json
from pathlib import Path

import pytest

from cf.rbx import __main__ as cli
from cf.rbx.assemble import assembler_props, check_frames


def _frames(directory, numbers):
    directory.mkdir(exist_ok=True)
    for n in numbers:
        (directory / f"{n:04d}.png").write_bytes(b"png")
    return directory


EPISODE = {"title": "POV: t 💀", "fps": 30, "shots": [
    {"id": "s01", "frames": 4, "inserts": [{"type": "time_card", "at": 1, "frames": 2, "text": "later",
                                             "notes": "x"}]},
    {"id": "s02", "frames": 3, "inserts": [{"type": "phone_screen", "at": 1, "frames": 2,
                                             "image": "phone/chat.png"}]},
]}


def test_inserts_count_from_episode_frame_zero_and_paths_resolve(tmp_path):
    (tmp_path / "phone").mkdir()
    (tmp_path / "phone" / "chat.png").write_bytes(b"png")
    frames = _frames(tmp_path / "frames", range(7))
    props = assembler_props(EPISODE, tmp_path, frames, tmp_path / "mix.wav")
    assert props["inserts"] == [
        {"type": "time_card", "at": 1, "frames": 2, "text": "later"},
        {"type": "phone_screen", "at": 5, "frames": 2, "image": str((tmp_path / "phone" / "chat.png").resolve())},
    ]
    assert props["frames"] == str(frames.resolve())
    assert props["audio"] == str((tmp_path / "mix.wav").resolve())
    assert assembler_props({**EPISODE, "shots": EPISODE["shots"][:1]}, tmp_path,
                           _frames(tmp_path / "four", range(4)), None)["audio"] is None


@pytest.mark.parametrize(("numbers", "error"), [
    (range(6), r"missing \[6\]"),
    (range(1, 8), r"missing \[0\], outside the episode \[7\]"),
    ([0, 1, 2, 4, 5, 6, 7], r"missing \[3\]"),
])
def test_partial_or_misaligned_frames_are_refused(tmp_path, numbers, error):
    with pytest.raises(ValueError, match=error):
        check_frames(_frames(tmp_path / "frames", numbers), 7)


def test_stray_names_are_refused(tmp_path):
    frames = _frames(tmp_path / "frames", range(2))
    (frames / "frame_0002.png").write_bytes(b"png")
    with pytest.raises(ValueError, match="not named by episode frame"):
        check_frames(frames, 3)


def test_cli_writes_props_for_a_valid_episode(tmp_path, capsys):
    sample = json.loads((cli.Path(__file__).resolve().parents[2] / "formats" / "roblox-family" / "samples"
                         / "episode.sample.json").read_text(encoding="utf-8"))
    (tmp_path / "episode.json").write_text(json.dumps(sample), encoding="utf-8")
    total = sum(shot["frames"] for shot in sample["shots"])
    frames = _frames(tmp_path / "frames", range(total))
    out = tmp_path / "props.json"
    assert cli.main(["props", str(tmp_path), "--frames", str(frames), "--out", str(out)]) == 0
    assert json.loads(out.read_text(encoding="utf-8"))["title"] == sample["title"]
    (frames / f"{total - 1:04d}.png").unlink()
    assert cli.main(["props", str(tmp_path), "--frames", str(frames), "--out", str(out)]) == 1
    assert f"missing [{total - 1}]" in capsys.readouterr().out


def test_rbxshort_refuses_a_long_episode(tmp_path):
    frames = _frames(tmp_path / "frames", range(7))
    with pytest.raises(ValueError, match="rbxshort assembles Shorts; long uses rbxlong"):
        assembler_props({**EPISODE, "format": "roblox-family-long", "layout": "full"}, tmp_path, frames, None)


def test_props_name_the_layout_and_a_full_short_carries_its_frame_window(tmp_path, monkeypatch):
    from cf.rbx.blender import look

    monkeypatch.setattr(look, "STYLE_PATH", Path(__file__).resolve().parent / "fixtures" / "style-full.json")
    (tmp_path / "phone").mkdir()
    (tmp_path / "phone" / "chat.png").write_bytes(b"png")
    frames = _frames(tmp_path / "frames", range(7))
    letterbox = assembler_props(EPISODE, tmp_path, frames, None)
    assert letterbox["layout"] == "letterbox" and "frame_window" not in letterbox
    full = assembler_props({**EPISODE, "format": "roblox-family", "aspect": "vertical", "layout": "full"},
                           tmp_path, frames, None)
    assert full["layout"] == "full"
    assert full["frame_window"] == {"x": 0, "y": 480, "w": 1080, "h": 1290}
    assert full["title"] == EPISODE["title"]


def test_webp_frames_are_accepted_but_not_mixed_with_png(tmp_path):
    frames = tmp_path / "frames"
    frames.mkdir()
    for n in range(3):
        (frames / f"{n:04d}.webp").write_bytes(b"webp")
    check_frames(frames, 3)
    (frames / "0003.png").write_bytes(b"png")
    with pytest.raises(ValueError, match="one format"):
        check_frames(frames, 4)
