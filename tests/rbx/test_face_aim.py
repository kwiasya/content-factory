import json
import os
import subprocess
from pathlib import Path

import pytest

from cf.rbx.blender import look
from cf.rbx import zones
from cf.rbx.blender.shots import AIM_MARGIN_PX

BLENDER = Path(os.environ.get("CF_BLENDER", "/Applications/Blender.app/Contents/MacOS/Blender"))
SRC = Path(__file__).resolve().parents[2] / "src"
STYLE = Path(__file__).resolve().parent / "fixtures" / "style-full.json"


def test_only_a_preset_with_a_frame_window_aims_faces(monkeypatch):
    monkeypatch.setattr(look, "STYLE_PATH", STYLE)
    assert look.face_aim_y("vertical_full") == 900
    assert look.face_aim_y("vertical") is None
    assert look.face_aim_y("landscape") is None


def test_the_format_face_aim_sits_between_the_title_box_and_the_bottom_of_the_face_keep_in():
    style = json.loads(look.STYLE_PATH.read_text(encoding="utf-8"))
    title = style["layout_full"]["title_box"]
    aim = look.face_aim_y("vertical_full")
    assert title["y"] + title["h"] < aim < style["safe_zone"]["face_keep_in"]["y1"]
    assert 860 <= aim <= 960


AIM_SCRIPT = """
import json
import bpy
from cf.rbx.blender import look
from cf.rbx.blender.clock import bf
from cf.rbx.blender.look import apply_look
from cf.rbx.blender.shots import aim_shot, face_zone, head_boxes, head_boxes_cut, lens_floor, make_camera
from cf.rbx.zones import exit_frames

look.STYLE_PATH = STYLE
OVERRIDE = {"pos": [0.0, -3.0, 1.0], "rot": [90.0, 0.0, 0.0], "lens": 30.0}


def scene_for(key, cubes):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    apply_look(scene, "day", 30, key)
    for name, location, size in cubes:
        bpy.ops.mesh.primitive_cube_add(size=size, location=location)
        bpy.context.object.name = name
    return scene


def run(key, shot, cubes, moves=None, **kw):
    scene = scene_for(key, cubes)
    for name, path in (moves or {}).items():
        obj = bpy.data.objects[name]
        for f, location in enumerate(path):
            obj.location = location
            obj.keyframe_insert(data_path="location", frame=bf(5 + f))
    camera = make_camera(scene, shot, start=5, aspect=key)
    scene.camera = camera
    heads = {name.removeprefix("head_"): name for name, _, _ in cubes if name.startswith("head_")}
    keep = {name.removeprefix("prop_"): name for name, _, _ in cubes if name.startswith("prop_")}
    before = head_boxes(scene, camera, heads, 5, shot["frames"])
    whole, cut = head_boxes_cut(scene, camera, heads, 5, shot["frames"], clip=False)
    zone = face_zone(key)
    leaving = {} if zone is None else {
        handle: sorted(exit_frames(boxes, cut[handle], {f for f, b in enumerate(boxes) if b is not None and (
            b[0] < zone[0] or b[1] < zone[1] or b[2] > zone[2] or b[3] > zone[3])}, (1080, 1920)))
        for handle, boxes in whole.items()}
    lenses_before = lenses(scene, camera, shot)
    kept_before = head_boxes(scene, camera, keep, 5, shot["frames"])
    result = aim_shot(scene, camera, shot, heads, 5, key, **(dict(kw, keep=keep) if keep else kw))
    after = head_boxes(scene, camera, heads, 5, shot["frames"])
    return {"before": before, "after": after, "shift": [camera.data.shift_x, camera.data.shift_y], "leaving": leaving,
            "whole": whole, "cut": cut, "kept_before": kept_before, "kept": head_boxes(scene, camera, keep, 5, shot["frames"]),
            "result": result, "lenses_before": lenses_before, "lenses": lenses(scene, camera, shot)}


def lenses(scene, camera, shot):
    found = []
    for f in range(shot["frames"]):
        scene.frame_set(bf(5 + f))
        found.append(camera.data.lens)
    return found


face = {"id": "s01", "camera": "face_xcu", "subject": "a", "frames": 12, "cast": [],
        "impulses": [{"kind": "punch_in", "at": 2}], "camera_override": OVERRIDE}
wide = {"id": "s02", "camera": "wide", "frames": 6, "cast": [], "camera_override": OVERRIDE}
pov = {"id": "s03", "camera": "pov_hands", "frames": 4, "cast": [], "camera_override": OVERRIDE}
out = {
    "face_full": run("vertical_full", face, [("head_a", (0.3, 1.0, 0.75), 0.4)]),
    "face_letterbox": run("vertical", face, [("head_a", (0.3, 1.0, 0.75), 0.4)]),
    "face_left": run("vertical_full", face, [("head_a", (-1.2, 1.0, 1.0), 0.4), ("head_b", (0.0, 1.0, 1.6), 0.2)]),
    "face_big_fitted": run("vertical_full", face, [("head_a", (0.0, 0.5, 1.0), 2.0)], min_lens=0.0),
    "wide_low": run("vertical_full", wide, [("head_a", (-0.6, 3.0, -1.0), 0.3), ("head_b", (0.6, 3.0, -0.6), 0.3)]),
    "wide_frame": run("vertical_full", dict(wide, frame=["a"]),
                      [("head_a", (-0.6, 3.0, -1.0), 0.3), ("head_b", (0.6, 3.0, 2.5), 0.3)]),
    "wide_tall_fitted": run("vertical_full", wide, [("head_a", (0.0, 3.0, -2.0), 0.3),
                                                    ("head_b", (0.0, 3.0, 4.0), 0.3)], min_lens=0.0),
    "wide_tall_override": run("vertical_full", wide, [("head_a", (0.0, 3.0, -2.0), 0.3),
                                                      ("head_b", (0.0, 3.0, 4.0), 0.3)]),
    "wide_right": run("vertical_full", wide, [("head_a", (0.0, 3.0, 1.0), 0.3), ("head_b", (2.3, 3.0, 1.0), 0.3)]),
    "override_fit": run("vertical_full", wide, [("head_a", (0.0, 3.0, -2.0), 0.3), ("head_b", (0.0, 3.0, 4.0), 0.3)],
                        min_lens=0.8),
    "override_floor": run("vertical_full", wide, [("head_a", (0.0, 3.0, -3.0), 0.3),
                                                  ("head_b", (0.0, 3.0, 5.0), 0.3)], min_lens=0.8),
    "wide_across": run("vertical_full", wide, [("head_a", (0.0, 3.0, 1.0), 0.3), ("head_b", (-2.5, 3.0, 0.8), 0.3)],
                       moves={"head_b": [(-2.5 + 1.0 * f, 3.0, 0.8) for f in range(6)]}, min_lens=0.8),
    "wide_wider_override": run("vertical_full", wide, [("head_a", (-2.35, 3.0, 1.0), 0.3), ("head_b", (2.35, 3.0, 1.0), 0.3)],
                               min_lens=0.8),
    "wide_inside_keep_in": run("vertical_full", wide, [("head_a", (-2.06, 3.0, 1.0), 0.3),
                                                       ("head_b", (2.15, 3.0, 1.0), 0.3)], min_lens=0.8),
    "face_cut_left": run("vertical_full", dict(face, impulses=[]), [("head_a", (-1.5, 5.0, 1.0), 5.0)], min_lens=0.8),
    "rig_floor": run("vertical_full", dict(face, impulses=[]), [("head_a", (0.0, 0.5, 1.0), 6.0)],
                     min_lens=lens_floor({"camera": "face_xcu", "subject": "a"})),
    "face_cut_floor": run("vertical_full", dict(face, impulses=[]), [("head_a", (-1.5, 8.0, 1.0), 8.0)], min_lens=0.8),
    "face_still": run("vertical_full", dict(face, impulses=[], frames=10), [("head_a", (-0.4, 1.0, 1.0), 0.4)]),
    "face_shake": run("vertical_full", dict(face, impulses=[{"kind": "shake", "at": 3}], frames=10),
                      [("head_a", (-0.4, 1.0, 1.0), 0.4)],
                      moves={"head_a": [(-0.4, 1.0, 1.0)] * 3 + [(-2.1, 1.0, 1.0)] * 3 + [(-0.4, 1.0, 1.0)] * 4}),
    "face_exit": run("vertical_full", dict(face, impulses=[], frames=8), [("head_a", (-0.4, 1.0, 1.0), 0.4)],
                     moves={"head_a": [(-0.4, 1.0, 1.0)] * 6 + [(-2.1, 1.0, 1.0)] * 2}),
    "wide_exit": run("vertical_full", wide, [("head_a", (0.0, 3.0, 1.0), 0.3), ("head_b", (0.3, 3.0, 1.0), 0.3)],
                     moves={"head_b": [(0.3, 3.0, 1.0)] * 4 + [(3.1, 3.0, 1.0), (3.5, 3.0, 1.0)]}),
    "wide_parked": run("vertical_full", dict(wide, frames=16),
                       [("head_a", (0.0, 3.0, 1.0), 0.3), ("head_b", (0.3, 3.0, 1.0), 0.3)],
                       moves={"head_b": [(3.1, 3.0, 1.0)] + [(2.3, 3.0, 1.0)] * 7 + [(0.3, 3.0, 1.0)] * 8}),
    "wide_slow_exit": run("vertical_full", dict(wide, frames=280),
                          [("head_a", (0.0, 3.0, 1.0), 0.3), ("head_b", (1.8, 3.0, 1.0), 0.3)],
                          moves={"head_b": [(1.8, 3.0, 1.0)] * 140 + [(1.8 + 0.01 * k, 3.0, 1.0) for k in range(1, 141)]}),
    "pov": run("vertical_full", pov, [("head_a", (0.0, 1.0, 3.7), 0.4), ("prop_x", (0.0, 1.0, 1.0), 0.3)], min_lens=0.8),
    "pov_wide_props": run("vertical_full", pov, [("head_a", (0.0, 1.0, 3.7), 0.4), ("prop_x", (0.0, 1.0, 0.5), 2.3)],
                          min_lens=0.8),
    "pov_conflict": run("vertical_full", pov, [("head_a", (0.0, 1.0, 3.7), 0.4), ("prop_x", (0.0, 1.0, 0.5), 4.0)],
                        min_lens=0.8),
    "wide_back_in": run("vertical_full", dict(wide, frames=10), [("head_b", (0.0, 3.0, 1.68), 0.3)],
                        moves={"head_b": [(0.0, 3.0, 1.68)] * 8 + [(0.0, 3.0, -3.22), (0.0, 3.0, -3.44)]},
                        min_lens=0.8),
    "face_anchored": run("vertical_full", face, [("head_a", (1.6, 0.0, 1.0), 1.1)], min_lens=1.0),
}
print("RESULT" + json.dumps(out))
"""


def _span(boxes, handles=None):
    flat = [b for h, bs in boxes.items() if handles is None or h in handles for b in bs if b]
    return min(b[0] for b in flat), min(b[1] for b in flat), max(b[2] for b in flat), max(b[3] for b in flat)


@pytest.fixture(scope="module")
def aimed(tmp_path_factory):
    if not BLENDER.is_file():
        pytest.skip("Blender is not installed")
    path = tmp_path_factory.mktemp("aim") / "probe.py"
    path.write_text(AIM_SCRIPT.replace("STYLE_PATH = STYLE", f"STYLE_PATH = {str(STYLE)!r}"), encoding="utf-8")
    run = subprocess.run([str(BLENDER), "-b", "--factory-startup", "--python-use-system-env", "--python-exit-code",
                          "1", "--python", str(path)], capture_output=True, text=True, timeout=300,
                         env={**os.environ, "PYTHONPATH": str(SRC)})
    assert run.returncode == 0, run.stderr[-2000:]
    return json.loads(next(line for line in run.stdout.splitlines() if line.startswith("RESULT"))[6:])


def test_a_face_shot_in_the_full_layout_moves_its_head_span_to_the_face_aim(aimed):
    full = aimed["face_full"]
    _, top, _, bottom = _span(full["after"])
    assert (top + bottom) / 2 == pytest.approx(900, abs=1.0)
    first, moved = full["before"]["a"][0], full["after"]["a"][0]
    assert moved[3] - moved[1] == pytest.approx(first[3] - first[1], abs=0.5)


def test_letterbox_has_no_aim(aimed):
    letterbox = aimed["face_letterbox"]
    assert letterbox["after"] == letterbox["before"]
    assert letterbox["shift"] == [0.0, 0.0]


def test_a_face_shot_slides_sideways_into_the_keep_in_on_its_subject_only(aimed):
    left = aimed["face_left"]
    x0, _, x1, _ = _span(left["before"], ["a"])
    assert x0 < 60
    ax0, _, ax1, _ = _span(left["after"], ["a"])
    assert ax0 == pytest.approx(60 + AIM_MARGIN_PX, abs=1.0)
    assert ax1 - ax0 == pytest.approx(x1 - x0, abs=0.5)


def test_a_wide_centres_its_cast_head_span_on_the_aim_without_changing_lens_or_sideways_view(aimed):
    wide = aimed["wide_low"]
    _, top, _, bottom = _span(wide["before"])
    assert bottom > 1490
    x0, atop, x1, abottom = _span(wide["after"])
    assert (atop + abottom) / 2 == pytest.approx(900, abs=1.0)
    assert x0 == pytest.approx(_span(wide["before"])[0], abs=0.5)
    assert wide["shift"][0] == pytest.approx(0.0)
    assert wide["lenses"] == pytest.approx(wide["lenses_before"])


def test_a_wide_with_frame_aims_only_the_framed_cast(aimed):
    _, top, _, bottom = _span(aimed["wide_frame"]["after"], ["a"])
    assert (top + bottom) / 2 == pytest.approx(900, abs=1.0)


def test_a_fitted_wide_too_tall_for_the_zone_widens_its_lens_just_enough(aimed):
    fitted = aimed["wide_tall_fitted"]
    _, top, _, bottom = _span(fitted["after"])
    assert top >= 476 + AIM_MARGIN_PX - 1 and bottom <= 1490 - AIM_MARGIN_PX + 1
    assert bottom - top == pytest.approx(1490 - 476 - 2 * AIM_MARGIN_PX, abs=2.0)
    ratios = [after / before for after, before in zip(fitted["lenses"], fitted["lenses_before"])]
    assert ratios[0] < 1.0 and ratios == pytest.approx([ratios[0]] * len(ratios))


def test_an_override_too_tall_for_the_zone_keeps_its_lens_and_centres_on_the_zone(aimed):
    override = aimed["wide_tall_override"]
    _, top, _, bottom = _span(override["after"])
    assert (top + bottom) / 2 == pytest.approx((476 + 1490) / 2, abs=1.0)
    assert override["lenses"] == pytest.approx(override["lenses_before"])


def test_a_rig_planned_face_shot_wider_than_the_zone_widens_its_lens_until_its_subject_fits(aimed):
    big = aimed["face_big_fitted"]
    x0, _, x1, _ = _span(big["before"])
    assert x1 - x0 > 940 - 60
    ax0, atop, ax1, abottom = _span(big["after"])
    assert ax0 >= 60 + AIM_MARGIN_PX - 1 and ax1 <= 940 - AIM_MARGIN_PX + 1
    assert ax1 - ax0 == pytest.approx(940 - 60 - 2 * AIM_MARGIN_PX, abs=2.0)
    assert atop >= 476 + AIM_MARGIN_PX - 1 and abottom <= 1490 - AIM_MARGIN_PX + 1


def test_every_shot_slides_sideways_by_the_least_move_into_the_keep_in(aimed):
    right = aimed["wide_right"]
    x0, _, x1, _ = _span(right["before"])
    assert x1 > 940
    ax0, _, ax1, _ = _span(right["after"])
    assert ax1 == pytest.approx(940 - AIM_MARGIN_PX, abs=1.0)
    assert ax1 - ax0 == pytest.approx(x1 - x0, abs=0.5)


def test_an_override_widens_its_lens_by_the_least_factor_that_fits(aimed):
    fit = aimed["override_fit"]
    _, top, _, bottom = _span(fit["after"])
    assert bottom - top == pytest.approx(1490 - 476 - 2 * AIM_MARGIN_PX, abs=2.0)
    assert 0.8 < fit["result"]["lens"] < 1.0 and not fit["result"]["clamped"]


def test_an_override_never_widens_past_its_floor_and_says_so(aimed):
    floor = aimed["override_floor"]
    ratios = [after / before for after, before in zip(floor["lenses"], floor["lenses_before"])]
    assert ratios == pytest.approx([0.8] * len(ratios))
    assert floor["result"]["lens"] == pytest.approx(0.8) and floor["result"]["clamped"]


def test_exit_frames_do_not_drive_the_aim(aimed):
    exit_ = aimed["wide_exit"]
    assert any(b and b[2] >= 1080 for b in exit_["before"]["b"])
    assert exit_["result"]["move"][0] == pytest.approx(0.0)
    _, top, _, bottom = _span({"a": exit_["after"]["a"], "b": exit_["after"]["b"][:4]})
    assert (top + bottom) / 2 == pytest.approx(900, abs=1.0)


def test_a_head_cut_at_the_edge_then_parked_by_it_drives_the_aim(aimed):
    parked = aimed["wide_parked"]
    assert parked["before"]["b"][0][2] == 1080
    assert all(940 < b[2] < 1080 for b in parked["before"]["b"][1:8])
    assert parked["result"]["move"][0] < 0
    assert all(b[2] <= 940 + 0.5 for b in parked["after"]["b"][1:8])


def test_a_head_walking_slowly_out_past_the_edge_is_left_out_of_the_aim_on_the_frames_zones_excuses(aimed):
    slow = aimed["wide_slow_exit"]
    whole = slow["whole"]["b"]
    steps = [w[2] - v[2] for v, w in zip(whole[140:], whole[141:]) if v and w]
    assert steps and max(steps) <= 2.0
    outside = [f for f, b in enumerate(whole) if b is not None and b[2] > 940]
    assert outside and slow["leaving"]["b"] == outside
    assert -AIM_MARGIN_PX - 0.5 <= slow["result"]["move"][0] <= 0.0
    kept = [b for f, b in enumerate(slow["after"]["b"]) if b is not None and f not in set(outside)]
    assert max(b[2] for b in kept) <= 940 - AIM_MARGIN_PX + 0.5
    before = slow["before"]["b"]
    keep_in = {f for f, b in enumerate(before) if b is not None and b[2] > 940}
    assert zones.exit_frames(before, slow["cut"]["b"], keep_in, (1080, 1920)) == keep_in


def test_a_head_crossing_the_picture_that_zones_would_fail_widens_the_lens_until_it_stays_in(aimed):
    across = aimed["wide_across"]
    x0, _, x1, _ = _span(across["before"])
    assert x0 > 0 and x1 < 1080 and x1 - x0 > 940 - 60
    ax0, _, ax1, _ = _span(across["after"])
    assert ax0 >= 60 - 0.5 and ax1 <= 940 + 0.5
    assert 0.8 < across["result"]["lens"] < 1.0 and across["result"]["held"] > 0 and not across["result"]["clamped"]


def _clear_of_title(box):
    return box[3] <= 300 + 0.5 or box[1] >= 476 - 0.5 or box[2] <= 162 + 0.5 or box[0] >= 918 - 0.5


def _in_zone(box):
    return box[0] >= 60 - 0.5 and box[1] >= 476 - 0.5 and box[2] <= 940 + 0.5 and box[3] <= 1490 + 0.5


def test_a_pov_hands_shot_shifts_a_head_out_of_the_title_box_by_the_least_move_keeping_its_props_in(aimed):
    pov = aimed["pov"]
    assert not _clear_of_title(pov["before"]["a"][0])
    assert all(_clear_of_title(b) for b in pov["after"]["a"])
    assert all(_in_zone(b) for b in pov["kept"]["x"])
    assert pov["after"]["a"][0][1] == pytest.approx(476 + AIM_MARGIN_PX, abs=1.0)
    assert pov["result"]["move"][0] == 0.0 and pov["result"]["lens"] == 1.0 and not pov["result"]["clamped"]


def test_a_pov_hands_shot_widens_its_lens_only_when_no_shift_fits_its_heads_and_props(aimed):
    wide_props = aimed["pov_wide_props"]
    x0, _, x1, _ = _span(wide_props["kept_before"])
    assert x1 - x0 > 940 - 60 - 2 * AIM_MARGIN_PX
    assert 0.8 <= wide_props["result"]["lens"] < 1.0 and not wide_props["result"]["clamped"]
    assert all(_clear_of_title(b) for b in wide_props["after"]["a"])
    assert all(_in_zone(b) for b in wide_props["kept"]["x"])


def test_a_pov_hands_shot_that_cannot_fit_both_keeps_its_view_and_names_the_conflict(aimed):
    conflict = aimed["pov_conflict"]
    assert conflict["after"] == conflict["before"] and conflict["lenses"] == pytest.approx(conflict["lenses_before"])
    assert conflict["result"]["clamped"] and conflict["result"]["move"] == [0.0, 0.0]
    assert "title box" in conflict["result"]["conflict"]


def test_frames_an_exit_before_the_shift_but_not_after_it_are_held_in(aimed):
    back = aimed["wide_back_in"]
    assert [b[3] for b in back["before"]["b"][8:]] == [1920.0, 1920.0]
    assert all(476 - 0.5 <= b[1] and b[3] <= 1490 + 0.5 for b in back["after"]["b"])
    assert back["result"]["held"] == 2 and not back["result"]["clamped"]


def test_a_face_that_fails_zones_with_its_punch_in_about_the_lens_axis_punches_in_about_its_head(aimed):
    anchored = aimed["face_anchored"]
    centre = [(b[0] + b[2]) / 2 for b in anchored["after"]["a"]]
    axis = [(b[0] + b[2]) / 2 for b in anchored["whole"]["a"]]
    widths = [b[2] - b[0] for b in anchored["after"]["a"]]
    assert abs(axis[-1] - axis[0]) > 50
    assert centre == pytest.approx([centre[0]] * len(centre), abs=1.5)
    assert widths[-1] / widths[0] == pytest.approx(1.35, abs=0.02)
    assert all(b[0] >= 60 - 0.5 and b[2] <= 940 + 0.5 for b in anchored["after"]["a"])
    assert anchored["result"]["held"] > 0 and anchored["result"]["lens"] == 1.0 and not anchored["result"]["clamped"]


def test_a_face_shot_holds_its_subject_in_even_on_frames_it_would_leave(aimed):
    exit_ = aimed["face_exit"]
    assert any(b and b[0] <= 0 for b in exit_["before"]["a"])
    assert all(b and b[0] >= 60 for b in exit_["after"]["a"])


def test_a_wide_wider_than_the_zone_but_inside_the_keep_in_slides_without_a_lens_change(aimed):
    inside = aimed["wide_inside_keep_in"]
    x0, _, x1, _ = _span(inside["before"])
    assert 940 - 60 - 2 * AIM_MARGIN_PX < x1 - x0 <= 940 - 60 and x1 > 940
    ax0, _, ax1, _ = _span(inside["after"])
    assert ax0 >= 60 - 0.5 and ax1 <= 940 + 0.5
    assert inside["result"]["lens"] == 1.0 and not inside["result"]["clamped"]


def test_an_override_wide_wider_than_the_zone_widens_its_lens_until_its_heads_fit_sideways(aimed):
    wider = aimed["wide_wider_override"]
    x0, _, x1, _ = _span(wider["before"])
    assert x1 - x0 > 940 - 60 and x0 > 0 and x1 < 1080
    ax0, _, ax1, _ = _span(wider["after"])
    assert ax0 >= 60 + AIM_MARGIN_PX - 1 and ax1 <= 940 - AIM_MARGIN_PX + 1
    assert 0.8 < wider["result"]["lens"] < 1.0 and not wider["result"]["clamped"]


def test_a_face_cut_at_the_canvas_edge_fits_its_whole_head_and_moves_it_in(aimed):
    cut = aimed["face_cut_left"]
    assert all(b and b[0] == 0.0 for b in cut["before"]["a"])
    assert all(b and b[0] >= 60 - 0.5 and b[2] <= 940 + 0.5 for b in cut["after"]["a"])
    assert cut["result"]["move"][0] > 0
    assert cut["result"]["lens"] > 0.8 and not cut["result"]["clamped"]


def test_a_face_still_too_big_at_the_floor_is_centred_on_the_zone_and_clamped(aimed):
    floor = aimed["face_cut_floor"]
    ax0, _, ax1, _ = _span(floor["after"])
    assert (ax0 + ax1) / 2 == pytest.approx((60 + 940) / 2, abs=1.0)
    assert floor["result"]["move"][0] > 0
    assert floor["result"]["lens"] == pytest.approx(0.8) and floor["result"]["clamped"]


def test_a_rig_planned_shot_never_widens_past_its_floor_and_says_so(aimed):
    floor = aimed["rig_floor"]
    ratios = [after / before for after, before in zip(floor["lenses"], floor["lenses_before"])]
    assert ratios == pytest.approx([0.6] * len(ratios))
    assert floor["result"]["lens"] == pytest.approx(0.6) and floor["result"]["clamped"]


def test_frames_inside_a_shake_do_not_drive_the_aim(aimed):
    shake, still = aimed["face_shake"], aimed["face_still"]
    assert any(b and b[0] <= 0 for b in shake["before"]["a"][3:6])
    assert shake["result"]["move"] == pytest.approx(still["result"]["move"], abs=1.0)
    assert shake["result"]["lens"] == pytest.approx(1.0) and not shake["result"]["clamped"]
