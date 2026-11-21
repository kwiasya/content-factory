import json

import pytest

from cf.rbx.actions import ACTION_FPS, SCHEMA, library_dir, load_library
from cf.rbx.episode import SKELETON


def _entry(action_id, kind="clip", **changes):
    return {
        "id": action_id,
        "kind": kind,
        "action": f"rbx.{action_id}",
        "source_file": "source.glb",
        "source_action": "Idle",
        "licence": "CC0",
        "frame_range": [0, 20] if kind == "clip" else [0, 0],
        "loop": kind == "clip",
        "markers": [],
        "tags": ["acting"],
        "preview": f"previews/{action_id}.png",
        **changes,
    }


def _write(path, *entries):
    path.write_text(json.dumps({
        "schema": SCHEMA, "fps": ACTION_FPS, "skeleton": SKELETON, "entries": entries,
    }))
    return path


def test_resolve_episode_entries(tmp_path, monkeypatch):
    monkeypatch.setenv("CF_LOCAL_ROOT", str(tmp_path))
    path = library_dir()
    path.mkdir(parents=True)
    _write(path / "library.json", _entry("walk"), _entry("stand", "pose"))
    library = load_library()
    assert library.blend_path == path / "actions.blend"
    assert library.resolve(clip="walk").action == "rbx.walk"
    assert library.resolve(pose="stand").frame_at(80) == 0
    with pytest.raises(ValueError, match="expected a clip"):
        library.resolve(clip="stand")
    with pytest.raises(ValueError, match="exactly one"):
        library.resolve(clip="walk", pose="stand")
    with pytest.raises(ValueError, match="exactly one"):
        library.resolve()
    with pytest.raises(KeyError):
        library.resolve(clip="missing")


def test_shot_time_wraps_or_holds_and_resamples_at_60_fps(tmp_path):
    path = _write(tmp_path / "library.json", _entry("walk"), _entry("point", loop=False))
    library = load_library(path)
    walk = library.resolve(clip="walk")
    point = library.resolve(clip="point")
    assert [walk.frame_at(frame) for frame in (0, 19, 20, 45)] == [0, 19, 0, 5]
    assert walk.frame_at(39, fps=60) == 19.5
    assert walk.frame_at(40, fps=60) == 0
    assert point.frame_at(20) == point.frame_at(500) == 20
    with pytest.raises(ValueError):
        point.frame_at(-1)


def test_markers_preserve_joint_and_local_frame(tmp_path):
    marker = {"name": "hand_at", "frame": 8, "bone": "mixamorig:RightHand"}
    path = _write(tmp_path / "library.json", _entry("eat", markers=[marker]))
    hand_at, = load_library(path).resolve(clip="eat").markers
    assert (hand_at.name, hand_at.frame, hand_at.bone) == ("hand_at", 8, "mixamorig:RightHand")


@pytest.mark.parametrize(("entry", "error"), [
    (_entry("Uppercase"), "invalid action id"),
    (_entry("stand", "pose", loop=True), "invalid frame range"),
    (_entry("walk", frame_range=[0, 0]), "invalid frame range"),
    (_entry("run", markers=[{"name": "land", "frame": 21}]), "invalid marker"),
    (_entry("run", markers=[{"name": "land", "frame": 20, "bone": "shoe"}]), "invalid marker"),
    (_entry("run", markers=[{"name": "land", "frame": 2}, {"name": "land", "frame": 8}]),
     "duplicate marker"),
])
def test_rejects_bad_entries(tmp_path, entry, error):
    with pytest.raises(ValueError, match=error):
        load_library(_write(tmp_path / "library.json", entry))


def test_rejects_duplicate_action_ids(tmp_path):
    with pytest.raises(ValueError, match="duplicate action id"):
        load_library(_write(tmp_path / "library.json", _entry("walk"), _entry("walk")))
