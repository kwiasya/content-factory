import copy
import json
import struct

import pytest

from cf.rbx.props import EXTRAS_SCHEMA, SCHEMA, Screen, Vehicle, glb_credit, load_props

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
    ({"carry": [0, 0, 1]}, "exactly the fields"),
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


def _glb(path, extras):
    body = json.dumps({"asset": {"version": "2.0", "extras": extras}}).encode()
    body += b" " * (-len(body) % 4)
    path.write_bytes(struct.pack("<4sII", b"glTF", 2, 20 + len(body)) + struct.pack("<II", len(body), 0x4E4F534A)
                     + body)
    return path


def test_glb_credit_reads_sketchfab_extras_without_flag_emoji(tmp_path):
    glb = _glb(tmp_path / "m.glb", {"title": "Cheezburger", "author": "\U0001F1E7\U0001F1F7 Samel \U0001F1E7\U0001F1F7 (u)",
                                    "license": "CC-BY-4.0", "source": "https://example.com/m"})
    assert glb_credit(glb) == {"title": "Cheezburger", "author": "Samel (u)", "licence": "CC-BY-4.0",
                               "source": "https://example.com/m"}
    with pytest.raises(ValueError, match="licence"):
        glb_credit(_glb(tmp_path / "n.glb", {"title": "t", "author": "a", "source": "s"}))


def test_optional_carry_and_lod_keep_the_default_model(tmp_path):
    path = _write(tmp_path, BURGER)
    assert load_props(path)["burger"].carry is None
    (path.parent / "lite.glb").touch()
    sidecar = tmp_path / "extras.json"
    sidecar.write_text(json.dumps({"schema": EXTRAS_SCHEMA, "burger": {"carry": [0, -.14, .09], "lod_file": "lite.glb"}}))
    prop = load_props(path)["burger"]
    assert prop.carry == (0, -.14, .09)
    assert prop.file == tmp_path / "burger/burger.glb"
    assert load_props(path, prefer_lod=True)["burger"].file == tmp_path / "lite.glb"
    sidecar.unlink()
    assert load_props(path, prefer_lod=True)["burger"].file == prop.file


@pytest.mark.parametrize(("extra", "error"), [
    ({"carry": [0, 0]}, "carry"),
    ({"carry": [0, True, 0]}, "carry"),
    ({"lod_file": "../other.glb"}, "lod_file"),
    ({"file": "replacement.glb"}, "extras"),
])
def test_rejects_invalid_sidecar_fields(tmp_path, extra, error):
    path = _write(tmp_path, BURGER)
    (tmp_path / "extras.json").write_text(json.dumps({"schema": EXTRAS_SCHEMA, "burger": extra}))
    with pytest.raises(ValueError, match=error):
        load_props(path)


VEHICLE = {"nose": "+X", "axle": "Y", "wheel_radius_m": 0.098,
           "wheels": [["Tyre", "Bolt"], ["Tyre.001"], ["Tyre.002"], ["Tyre.003"]]}


def test_optional_vehicle_reads_nose_axle_wheels_and_radius(tmp_path):
    path = _write(tmp_path, BURGER)
    assert load_props(path)["burger"].vehicle is None
    (tmp_path / "extras.json").write_text(json.dumps({"schema": EXTRAS_SCHEMA, "burger": {"vehicle": VEHICLE}}))
    assert load_props(path)["burger"].vehicle == Vehicle(
        "+X", "Y", 0.098, (("Tyre", "Bolt"), ("Tyre.001",), ("Tyre.002",), ("Tyre.003",)))


@pytest.mark.parametrize(("change", "error"), [
    ({"nose": "X"}, "nose"),
    ({"axle": "X"}, "axle"),
    ({"axle": "Z"}, "axle"),
    ({"wheel_radius_m": 0}, "wheel_radius_m"),
    ({"wheel_radius_m": True}, "wheel_radius_m"),
    ({"wheels": []}, "wheels"),
    ({"wheels": [["Tyre"], []]}, "wheels"),
    ({"wheels": [["Tyre"], ["Tyre"]]}, "twice"),
    ({"spin": 1}, "vehicle needs exactly"),
])
def test_rejects_invalid_vehicles(tmp_path, change, error):
    path = _write(tmp_path, BURGER)
    (tmp_path / "extras.json").write_text(json.dumps({"schema": EXTRAS_SCHEMA, "burger": {"vehicle": {**VEHICLE, **change}}}))
    with pytest.raises(ValueError, match=error):
        load_props(path)


@pytest.mark.parametrize("licence", ["CC-BY-NC-4.0", "CC-BY-ND-4.0", "Unlicensed", None])
def test_library_refuses_unusable_embedded_licence(tmp_path, licence):
    path = _glb(tmp_path / "download.glb", {"title": "Controller", "author": "Maker",
                                           "source": "Sketchfab", "license": licence})
    with pytest.raises(ValueError, match="licence"):
        glb_credit(path)


def test_a_sidecar_without_the_extras_schema_is_read_and_a_wrong_one_refused(tmp_path):
    path = _write(tmp_path, BURGER)
    sidecar = tmp_path / "extras.json"
    sidecar.write_text(json.dumps({"burger": {"carry": [0, 0, 1]}}))
    assert EXTRAS_SCHEMA == "cf-rbx-prop-extras/1"
    assert load_props(path)["burger"].carry == (0, 0, 1)
    sidecar.write_text(json.dumps({"schema": "cf-rbx-prop-extras/9", "burger": {"carry": [0, 0, 1]}}))
    with pytest.raises(ValueError, match="cf-rbx-prop-extras/1"):
        load_props(path)


def test_optional_screen_names_the_uv_mapped_mesh_and_its_bounds(tmp_path):
    path = _write(tmp_path, BURGER)
    assert load_props(path)["burger"].screen is None
    (tmp_path / "extras.json").write_text(json.dumps(
        {"schema": EXTRAS_SCHEMA, "burger": {"screen": {"object": "Laptop screen", "uv_bounds": [0, 0, 1, 1]}}}))
    assert load_props(path)["burger"].screen == Screen("Laptop screen", (0.0, 0.0, 1.0, 1.0))


@pytest.mark.parametrize(("screen", "error"), [
    ({"object": "", "uv_bounds": [0, 0, 1, 1]}, "screen object"),
    ({"object": "Lid", "uv_bounds": [0, 0, 1]}, "uv_bounds"),
    ({"object": "Lid", "uv_bounds": [0, 0, 0, 1]}, "uv_bounds"),
    ({"object": "Lid", "uv_bounds": [0, 0, 1, True]}, "uv_bounds"),
    ({"object": "Lid"}, "screen needs exactly"),
])
def test_rejects_invalid_screens(tmp_path, screen, error):
    path = _write(tmp_path, BURGER)
    (tmp_path / "extras.json").write_text(json.dumps({"schema": EXTRAS_SCHEMA, "burger": {"screen": screen}}))
    with pytest.raises(ValueError, match=error):
        load_props(path)


def test_the_catalogue_lists_the_office_props_and_every_screen_prop():
    from cf.rbx.episode import SCREEN_PROPS
    from cf.rbx.props import CATALOGUE

    assert CATALOGUE["laptop"] == ("laptop.glb", .46)
    assert CATALOGUE["coffee_cup"] == ("cup-coffee.glb", .14)
    assert CATALOGUE["nameplate"] == (None, .32)
    assert CATALOGUE["folder"] == (None, .34)
    assert set(SCREEN_PROPS) <= set(CATALOGUE)
