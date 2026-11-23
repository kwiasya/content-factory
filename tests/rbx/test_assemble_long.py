import json
import math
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
        "pov_cards": [],
        "inserts": [{"type": "phone_screen", "at": 216, "frames": 8,
                     "image": str((episode_dir / "phone.png").resolve()), "motion": props["inserts"][0]["motion"]}],
        "audio": str(audio.resolve()),
    }
    motion = props["inserts"][0]["motion"]
    assert len(motion) == 8 and all(len(m) == 4 for m in motion) and motion[0] != motion[-1]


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


def test_a_compilation_names_its_chapters_by_pov_and_stills_each_card_on_its_first_frame_after(tmp_path):
    doc = json.loads((Path(__file__).parent / "fixtures/lbf-keep-away.json").read_text())
    doc["shots"] = doc["shots"][:4]
    del doc["shots"][2]["inserts"]
    doc["structure"] = "compilation"
    doc["chapters"] = [{"id": "g01", "pov": "POV: lil bro knows Mom is watching 💀"},
                       {"id": "g02", "pov": "When the WiFi dies for 5 minutes 😭"}]
    first, last = doc["shots"][0], doc["shots"][3]
    first.update(frames=96, inserts=[{"type": "pov_card", "at": 0, "frames": 60, "text": doc["chapters"][0]["pov"]}])
    last.update(chapter="g02", frames=80,
                inserts=[{"type": "pov_card", "at": 0, "frames": 54, "text": doc["chapters"][1]["pov"]}])
    for shot in doc["shots"][:3]:
        shot["chapter"] = "g01"
    (tmp_path / "episode.json").write_text(json.dumps(doc))
    frames = tmp_path / "frames"
    frames.mkdir()
    for i in range(312):
        (frames / f"{i:04}.webp").touch()
    props = json.loads(long_props(tmp_path, frames, None, tmp_path / "rbxlong.json").read_text())
    assert props["chapters"] == [
        {"id": "g01", "title": "POV: lil bro knows Mom is watching 💀", "start_frame": 0},
        {"id": "g02", "title": "When the WiFi dies for 5 minutes 😭", "start_frame": 232}]
    assert props["pov_cards"] == [
        {"text": "POV: lil bro knows Mom is watching 💀", "at": 0, "frames": 60, "still": 60},
        {"text": "When the WiFi dies for 5 minutes 😭", "at": 232, "frames": 54, "still": 286}]
    assert (props["cards"], props["inserts"]) == ([], [])


def test_a_phone_insert_keeps_the_whole_phone_body_in_frame_under_a_punch_in_and_a_push(episode_dir):
    doc = json.loads((episode_dir / "episode.json").read_text())
    shot = doc["shots"][3]
    shot["impulses"] = [{"kind": "punch_in", "at": 40}, {"kind": "push", "at": 48}]
    shot["inserts"][1].update(at=40, frames=12)
    (episode_dir / "episode.json").write_text(json.dumps(doc))
    frames = episode_dir / "frames"
    frames.mkdir()
    for i in range(224):
        (frames / f"{i:04}.webp").touch()
    props = json.loads(long_props(episode_dir, frames, None, episode_dir / "rbxlong.json").read_text())
    body = (668 * 1080 / 1290, 1170 * 1080 / 1290)
    motion = props["inserts"][0]["motion"]
    for dx, dy, scale, deg in motion:
        turn = math.radians(deg)
        for x, y in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
            px, py = x * body[0] / 2 * scale, y * body[1] / 2 * scale
            assert 0 <= 960 + dx + px * math.cos(turn) - py * math.sin(turn) <= 1920
            assert 0 <= 540 + dy + px * math.sin(turn) + py * math.cos(turn) <= 1080, (dy, scale, deg)
    assert max(m[2] for m in motion) >= 1.05


def _body_margin(m, body):
    dx, dy, scale, deg = m
    turn = math.radians(deg)
    xs, ys = [], []
    for x, y in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
        px, py = x * body[0] / 2 * scale, y * body[1] / 2 * scale
        xs.append(960 + dx + px * math.cos(turn) - py * math.sin(turn))
        ys.append(540 + dy + px * math.sin(turn) + py * math.cos(turn))
    return min(min(xs), 1920 - max(xs), min(ys), 1080 - max(ys))


def test_back_to_back_phone_inserts_are_one_phone_and_a_punch_in_the_second_grows_from_the_first(episode_dir):
    doc = json.loads((episode_dir / "episode.json").read_text())
    shot = doc["shots"][3]
    shot["impulses"] = [{"kind": "punch_in", "at": 36}]
    shot["inserts"] = [shot["inserts"][0], dict(shot["inserts"][1], at=20, frames=14),
                       dict(shot["inserts"][1], at=34, frames=14)]
    (episode_dir / "episode.json").write_text(json.dumps(doc))
    frames = episode_dir / "frames"
    frames.mkdir()
    for i in range(224):
        (frames / f"{i:04}.webp").touch()
    props = json.loads(long_props(episode_dir, frames, None, episode_dir / "rbxlong.json").read_text())
    first, second = (item["motion"] for item in props["inserts"])
    assert second[0][2] >= 0.98 * first[-1][2]
    assert max(m[2] for m in second) >= 1.2 * first[-1][2]
    assert abs(second[0][0] - first[-1][0]) < 3 and abs(second[0][1] - first[-1][1]) < 3
    body = (668 * 1080 / 1290, 1170 * 1080 / 1290)
    assert min(_body_margin(m, body) for m in first + second) >= 12
