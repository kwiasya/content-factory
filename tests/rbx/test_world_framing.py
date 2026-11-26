import json

import pytest

from cf.rbx import zones
from cf.rbx.blender import look
from cf.rbx.blender.shots import pov_shift

IN_TITLE = [400, 420, 560, 600]


@pytest.fixture
def world_style():
    style = zones.episode_style({"format": "roblox-world"})
    look.use_style(style)
    yield style
    look.use_style(None)


def _framing(heads):
    return {"schema": zones.SCHEMA, "canvas": [1080, 1920], "frame_window": {"x": 0, "y": 480, "w": 1080, "h": 1290},
            "shots": {"s01": {"start": 0, "frames": len(heads), "camera": "medium", "heads": {"teacher": heads}}}}


def test_a_family_episode_reads_the_family_style_unchanged():
    family = json.loads(zones.STYLE_PATH.read_text(encoding="utf-8"))
    assert zones.episode_style({"schema": "cf-rbx-episode/1"}) == family
    assert zones.episode_style({"format": "roblox-family"}) == family


def test_an_untitled_format_has_no_title_box_but_keeps_the_rest_of_its_layout(world_style):
    family = zones.load_style()
    assert "title_box" not in world_style["layout_full"]
    assert {k: v for k, v in family["layout_full"].items() if k != "title_box"} == world_style["layout_full"]
    assert zones.zones(world_style)["title"] is None


def test_a_head_where_the_family_title_box_sits_fails_a_family_short_but_not_a_world_one(world_style):
    framing = _framing([IN_TITLE])
    assert [f["reason"] for f in zones.check(framing, zones.load_style())] == ["enters the title box"]
    assert zones.check(framing, world_style) == []


def test_the_world_face_zone_starts_at_the_face_keep_in_and_the_family_one_below_the_title_box(world_style):
    keep = world_style["safe_zone"]["face_keep_in"]
    assert look.face_zone("vertical_full")[1] == keep["y0"]
    assert look.face_aim_y("vertical_full") == world_style["layout_full"]["face_aim_y"]
    look.use_style(None)
    title = zones.load_style()["layout_full"]["title_box"]
    assert look.face_zone("vertical_full")[1] == title["y"] + title["h"]


def test_a_pov_shift_without_a_title_box_only_keeps_the_props_in_the_zone():
    zone = (60, 220, 940, 1490)
    assert pov_shift([IN_TITLE], [[300, 1000, 500, 1200]], zone, None, 24) == (0.0, 0.0)
    assert pov_shift([IN_TITLE], [[300, 1400, 500, 1600]], zone, None, 24) == (0.0, -134.0)


@pytest.mark.parametrize("fmt, code", [("roblox-world", 0), ("roblox-family", 1)])
def test_the_zones_cli_checks_a_render_against_its_episodes_format_style(tmp_path, capsys, fmt, code):
    from cf.rbx import __main__ as cli

    video = tmp_path / "video"
    (video / "renders" / "v01").mkdir(parents=True)
    (video / "episode.json").write_text(json.dumps({"schema": "cf-rbx-episode/3", "format": fmt}), encoding="utf-8")
    (video / "renders" / "v01" / "framing.json").write_text(json.dumps(_framing([IN_TITLE])), encoding="utf-8")
    assert cli.main(["zones", str(video), "--render", "v01"]) == code
    capsys.readouterr()
