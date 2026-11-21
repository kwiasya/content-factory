import json
from pathlib import Path

import pytest

from cf.rbx.assemble_long import long_props


@pytest.fixture
def episode_dir(tmp_path):
    doc = json.loads((Path(__file__).parent / "fixtures/lbf-keep-away.json").read_text())
    doc["shots"] = doc["shots"][:4]
    doc["chapters"].append({"id": "traffic", "title": "Traffic #2 = Go", "card": "Traffic Stop 😭"})
    shot = doc["shots"][3]
    shot.update(chapter="traffic", inserts=[
        {"type": "chapter_card", "at": 2, "frames": 36, "text": "Traffic Stop 😭"},
        {"type": "phone_screen", "at": 44, "frames": 8, "image": "phone.png"},
    ])
    (tmp_path / "episode.json").write_text(json.dumps(doc))
    (tmp_path / "phone.png").touch()
    return tmp_path


@pytest.mark.parametrize("ext", [".webp", ".png"])
def test_long_props_on_the_episode_clock(episode_dir, ext):
    frames = episode_dir / "frames"
    frames.mkdir()
    for i in range(224):
        (frames / f"{i:04}{ext}").touch()
    out = episode_dir / "rbxlong.json"
    audio = episode_dir / "mix.wav"
    assert long_props(episode_dir, frames, audio, out) == out
    props = json.loads(out.read_text())
    assert props == {
        "frames": str(frames.resolve()), "frame_ext": ext, "fps": 30, "total_frames": 224,
        "chapters": [{"id": "keep_away", "title": "Keep Away", "start_frame": 0},
                     {"id": "traffic", "title": "Traffic #2 = Go", "start_frame": 172}],
        "cards": [{"text": "Keep Away 💀", "at": 86, "frames": 36},
                  {"text": "Traffic Stop 😭", "at": 174, "frames": 36}],
        "inserts": [{"type": "phone_screen", "at": 216, "frames": 8,
                     "image": str((episode_dir / "phone.png").resolve())}],
        "audio": str(audio.resolve()),
    }


@pytest.mark.parametrize(("bad_name", "error"), [
    (None, "missing"),
    ("0.webp", "duplicate frame"),
    ("223.png", "one format"),
    ("223.PNG", "one format"),
    ("0224.webp", "outside the episode"),
    ("frame223.webp", "named by episode frame"),
])
def test_long_props_refuses_partial_or_ambiguous_frames(episode_dir, bad_name, error):
    frames = episode_dir / "frames"
    frames.mkdir()
    for i in range(223):
        (frames / f"{i:04}.webp").touch()
    if bad_name:
        (frames / bad_name).touch()
    out = episode_dir / "rbxlong.json"
    with pytest.raises(ValueError, match=error):
        long_props(episode_dir, frames, None, out)
    assert not out.exists()
