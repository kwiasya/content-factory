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


def test_props_name_the_layout_and_leave_the_frame_window_to_style_json(tmp_path):
    (tmp_path / "phone").mkdir()
    (tmp_path / "phone" / "chat.png").write_bytes(b"png")
    frames = _frames(tmp_path / "frames", range(7))
    letterbox = assembler_props(EPISODE, tmp_path, frames, None)
    assert letterbox["layout"] == "letterbox" and "frame_window" not in letterbox
    full = assembler_props({**EPISODE, "format": "roblox-family", "aspect": "vertical", "layout": "full"},
                           tmp_path, frames, None)
    assert full["layout"] == "full"
    assert "frame_window" not in full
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



WORLD = Path(__file__).resolve().parent / "fixtures" / "world"


def _box(f):
    return [100 + f, 600, 220 + f, 740]


def _world(tmp_path, seller=None):
    for name in ("episode.json", "vo-lines-en.json", "words-fish.json"):
        (tmp_path / name).write_bytes((WORLD / name).read_bytes())
    doc = json.loads((tmp_path / "episode.json").read_text(encoding="utf-8"))
    (tmp_path / "render").mkdir()
    frames = _frames(tmp_path / "render" / "frames", range(141))
    shots = {"s02": {"start": 35, "frames": 20, "heads": {"customer_a": [_box(f) for f in range(20)],
                                                         "customer_b": [None] * 8 + [_box(f) for f in range(12)]}},
             "s04": {"start": 65, "frames": 14, "heads": {"seller": seller or [_box(f) for f in range(14)]}}}
    framing = tmp_path / "render" / "framing.json"
    framing.write_text(json.dumps({"schema": "cf-rbx-framing/1", "canvas": [1080, 1920], "shots": shots}),
                       encoding="utf-8")
    return doc, frames, framing


def test_world_props_have_no_title_and_bubbles_at_episode_frames_with_their_head_boxes(tmp_path):
    doc, frames, _ = _world(tmp_path)
    props = assembler_props(doc, tmp_path, frames, None)
    assert props["format"] == "roblox-world" and props["title"] is None and props["layout"] == "full"
    assert props["bubbles"] == [
        {"at": 37, "frames": 12, "shot": "s02", "role": "customer_a", "emoji": ["❓"],
         "head": [_box(f) for f in range(2, 14)]},
        {"at": 41, "frames": 12, "shot": "s02", "role": "customer_b", "emoji": ["💬", "❓"],
         "head": [None, None] + [_box(f) for f in range(10)]},
        {"at": 65, "frames": 12, "shot": "s04", "role": "seller", "emoji": ["💥"],
         "head": [_box(f) for f in range(12)]},
    ]


def test_world_bubbles_need_framing_json(tmp_path):
    doc, frames, framing = _world(tmp_path)
    framing.unlink()
    with pytest.raises(ValueError, match=r"framing\.json; .* does not exist"):
        assembler_props(doc, tmp_path, frames, None)


def test_a_bubble_whose_head_is_never_on_screen_is_refused(tmp_path):
    doc, frames, _ = _world(tmp_path, seller=[None] * 12 + [_box(0), _box(1)])
    with pytest.raises(ValueError, match="s04 bubbles\\[0\\]: seller's head is off screen on every frame"):
        assembler_props(doc, tmp_path, frames, None)


def test_framing_from_another_cut_is_refused(tmp_path):
    doc, frames, framing = _world(tmp_path)
    data = json.loads(framing.read_text(encoding="utf-8"))
    data["shots"]["s04"]["start"] = 64
    framing.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ValueError, match="s04: framing.json has it at frame 64 for 14 frames; the clock at 65 for 14"):
        assembler_props(doc, tmp_path, frames, None)


def test_old_roblox_family_props_are_unchanged(tmp_path):
    (tmp_path / "phone").mkdir()
    (tmp_path / "phone" / "chat.png").write_bytes(b"png")
    frames = _frames(tmp_path / "frames", range(7))
    assert assembler_props(EPISODE, tmp_path, frames, None) == {
        "title": "POV: t 💀", "layout": "letterbox", "frames": str(frames.resolve()), "fps": 30, "audio": None,
        "inserts": [{"type": "time_card", "at": 1, "frames": 2, "text": "later"},
                    {"type": "phone_screen", "at": 5, "frames": 2,
                     "image": str((tmp_path / "phone" / "chat.png").resolve())}]}


def test_a_bubble_replaced_on_its_role_shows_only_until_its_replacement(tmp_path):
    doc, frames, _ = _world(tmp_path)
    s02 = next(shot for shot in doc["shots"] if shot["id"] == "s02")
    s02["bubbles"] = [{"shot": "s02", "role": "customer_a", "emoji": ["📜"], "at_f": 0, "dur_f": 12},
                      {"shot": "s02", "role": "customer_a", "emoji": ["📜", "📜"], "at_f": 4, "dur_f": 12}]
    bubbles = assembler_props(doc, tmp_path, frames, None)["bubbles"]
    assert [(b["at"], b["frames"], b["shot"], b["role"]) for b in bubbles] == [
        (35, 4, "s02", "customer_a"), (39, 12, "s02", "customer_a"), (65, 12, "s04", "seller")]
    assert bubbles[0]["head"] == [_box(f) for f in range(4)]
