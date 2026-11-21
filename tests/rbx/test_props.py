import copy
import json

import pytest

from cf.rbx.props import SCHEMA, load_props

BURGER = {
    "id": "burger", "file": "burger/burger.glb", "size_m": 0.36,
    "grip": {"right": {"offset": [0, 0.09, 0.03], "rotation_deg": [0, 0, 90]},
             "left": {"offset": [0, 0.09, 0.03], "rotation_deg": [0, 0, -90]}},
    "title": "Cheezburger [Roblox]", "author": "someone", "licence": "CC-BY-4.0", "source": "https://example.com",
}


def _write(tmp_path, *props):
    (tmp_path / "burger").mkdir(exist_ok=True)
    (tmp_path / "burger" / "burger.glb").write_bytes(b"glTF")
    path = tmp_path / "manifest.json"
    path.write_text(json.dumps({"schema": SCHEMA, "props": list(props)}))
    return path


def test_loads_model_path_size_grip_and_credit(tmp_path):
    burger = load_props(_write(tmp_path, BURGER))["burger"]
    assert burger.file == tmp_path / "burger" / "burger.glb"
    assert burger.size_m == 0.36
    assert burger.grip["left"].rotation_deg == (0.0, 0.0, -90.0)
    assert burger.licence == "CC-BY-4.0"


@pytest.mark.parametrize(("change", "error"), [
    ({"file": "../burger.glb"}, "file must name a model"),
    ({"file": "missing.glb"}, "file must name a model"),
    ({"size_m": 0}, "size_m"),
    ({"grip": {"right": BURGER["grip"]["right"]}}, "one entry per hand"),
    ({"licence": " "}, "licence"),
])
def test_rejects_bad_entries(tmp_path, change, error):
    with pytest.raises(ValueError, match=error):
        load_props(_write(tmp_path, {**copy.deepcopy(BURGER), **change}))


def test_rejects_duplicates_and_unknown_fields(tmp_path):
    with pytest.raises(ValueError, match="duplicate"):
        load_props(_write(tmp_path, BURGER, BURGER))
    with pytest.raises(ValueError, match="exactly the fields"):
        load_props(_write(tmp_path, {**BURGER, "scale": 2}))
