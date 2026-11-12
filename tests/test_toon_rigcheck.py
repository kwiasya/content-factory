import json
from pathlib import Path

import pytest

from cf.toon import rigcheck

REPO = Path(__file__).resolve().parents[1]
RIGS = REPO / "formats" / "cartoon" / "demo" / "rigs"


def rig(name: str) -> dict:
    return json.loads((RIGS / f"{name}.rig.json").read_text())


@pytest.mark.parametrize(("direction", "box"), [
    ("up", (-20, -60, 20, 0)), ("down", (-20, 0, 20, 60)), ("center", (-20, -30, 20, 30))])
def test_part_box_spans_the_shape_from_the_pivot_in_its_direction(direction, box):
    assert rigcheck.part_bbox({"type": "capsule", "w": 40, "h": 60}, direction) == box


def test_wedge_box_takes_the_wider_edge_and_poly_and_path_ignore_dir():
    assert rigcheck.part_bbox({"type": "wedge", "w": 30, "w2": 70, "h": 10}, "down") == (-35, 0, 35, 10)
    poly = {"type": "poly", "pts": [[-5, 2], [9, -4], [3, 11]], "r": 2}
    assert rigcheck.part_bbox(poly, "up") == (-5, -4, 9, 11)
    path = {"type": "path", "d": "M -10 0 C -10 -30 40 -30 40 0 H 50 V 8 Q 0 20 -10 0 Z"}
    assert rigcheck.part_bbox(path, "down") == (-10, -30, 50, 20)


def test_path_with_a_relative_or_arc_command_has_no_box():
    with pytest.raises(rigcheck.RigShapeError, match="a"):
        rigcheck.part_bbox({"type": "path", "d": "M 0 0 a 5 5 0 0 1 10 0 Z"}, "up")
    with pytest.raises(rigcheck.RigShapeError, match="l"):
        rigcheck.part_bbox({"type": "path", "d": "M 0 0 l 5 5 Z"}, "up")


def test_rest_rotation_turns_the_child_chain_in_world_space():
    view = {"parts": [
        {"id": "root", "parent": None, "pivot": [0, -100], "z": 0, "dir": "up", "shape": {"type": "rect", "w": 20, "h": 20}},
        {"id": "arm", "parent": "root", "pivot": [10, 0], "z": 0, "dir": "down", "rot": -90,
         "shape": {"type": "capsule", "w": 10, "h": 40}},
    ]}
    boxes = rigcheck.world_bboxes(view)
    x0, y0, x1, y1 = boxes["arm"]
    assert (round(x0, 6), round(y0, 6), round(x1, 6), round(y1, 6)) == (10, -105, 50, -95)
    assert boxes["root"] == (-10, -120, 10, -100)


def test_demo_rigs_map_their_units_to_the_style():
    for name in ("milo", "vex"):
        r = rig(name)
        assert rigcheck.check_units(r) == [], name
    assert rigcheck.head_metrics(rig("milo")["views"]["front"]) == {"top": -260, "height": 92}
    assert rigcheck.head_metrics(rig("vex")["views"]["front"]) == {"top": -340, "height": 106}
