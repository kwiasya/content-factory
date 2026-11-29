import copy
import hashlib
import json
from pathlib import Path

import pytest
from PIL import Image

from cf.rbx import cast, clothing
from cf.rbx.cast import (
    CastError,
    load_character,
    paint_clothing,
    validate_character,
    write_clothing,
)
from cf.rbx.episode import BODY_ROLES, TOWN_ROLES

BASE = "bases/bacon/roblox-bacon-hair.glb"
CC_BY = "https://creativecommons.org/licenses/by/4.0/"


def _png(path: Path, size) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGBA", size).save(path)


def _glb(path: Path, payload: bytes = b"glTF\x02\x00\x00\x00 rig") -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(payload)
    return hashlib.sha256(payload).hexdigest()


def _manifest(role: str, sha: str) -> dict:
    return {
        "schema": "cf-rbx-character/1",
        "id": role,
        "role": role,
        "base_body": {"path": BASE, "sha256": sha, "skeleton": "bacon_hair", "head_bone": "mixamorig:Head",
                      "normal_height": 1.8, "front_axis": "+Y"},
        "skin": {"uv_layer": "ClassicClothing", "outfits": {"default": {
            "shirt": f"characters/{role}/textures/shirt.png", "pants": f"characters/{role}/textures/pants.png"}}},
        "hair": {"id": "bacon_brown", "mount": "skinned_base", "mesh_node": "Object_46"},
        "accessories": [],
        "colors": {"skin": "#efbf8e", "hair_ramp": ["#25180f", "#604129", "#a4723d"]},
        "face_set": {"id": "family_v1", "uv_layer": "FaceDecalUV", "fallback": "bases/bacon/face-blank.png"},
        "voice_set": None,
        "credits": [{"assets": [BASE], "title": "Roblox-Bacon-Hair", "author": "Roblox (@Robloxs)",
                     "source": "https://sketchfab.com/3d-models/roblox-bacon-hair-88a62bc6286947e9846c5cd445d2628b",
                     "license": "CC-BY-4.0", "license_url": CC_BY, "changes": "Recolored."}],
    }


@pytest.fixture
def root(tmp_path, monkeypatch):
    sha = _glb(tmp_path / BASE)
    monkeypatch.setattr(cast, "BASE_SHA256", sha)
    _png(tmp_path / "bases/bacon/face-blank.png", (512, 512))
    for kind in ("shirt", "pants"):
        _png(tmp_path / f"characters/big_bro/textures/{kind}.png", (585, 559))
    doc = _manifest("big_bro", sha)
    (tmp_path / "characters/big_bro/character.json").write_text(json.dumps(doc))
    return tmp_path, doc


def _bun(**changes) -> dict:
    hair = {"id": "mom_red_bun", "mount": "bone", "mesh_path": "accessories/mom_red_bun.glb",
            "bone": "mixamorig:Head", "translation": [0, 0, 0], "rotation_degrees_xyz": [0, 0, 0], "scale": 1.0}
    hair.update(changes)
    return hair


def test_load_character_reads_a_valid_manifest(root):
    path, doc = root
    assert load_character("big_bro", cast_root=path) == doc


def test_load_character_rejects_a_manifest_for_another_role(root):
    path, doc = root
    other = dict(doc, role="lil_bro", id="lil_bro")
    (path / "characters/big_bro/character.json").write_text(json.dumps(other))
    with pytest.raises(CastError, match="role"):
        load_character("big_bro", cast_root=path)


def test_load_character_rejects_guest_roles(root):
    with pytest.raises(CastError, match="unknown body role"):
        load_character("noob", cast_root=root[0])


def _town(path: Path, doc: dict, role: str = "teacher") -> dict:
    town = copy.deepcopy(doc)
    town.update(id=role, role=role)
    for kind in ("shirt", "pants"):
        _png(path / f"characters/{role}/textures/{kind}.png", (585, 559))
        town["skin"]["outfits"]["default"][kind] = f"characters/{role}/textures/{kind}.png"
    return town


def test_town_roles_load_on_the_bacon_body(root):
    path, doc = root
    town = _town(path, doc)
    (path / "characters/teacher").mkdir(parents=True, exist_ok=True)
    (path / "characters/teacher/character.json").write_text(json.dumps(town))
    assert load_character("teacher", cast_root=path) == town


def test_an_accessory_may_be_worn_in_some_outfits_only(root):
    path, doc = root
    town = _town(path, doc)
    town["skin"]["outfits"]["bare_eyes"] = dict(town["skin"]["outfits"]["default"])
    glasses = _bun(id="teacher_glasses", mesh_path="accessories/teacher_glasses.glb", outfits=["default"])
    _glb(path / "accessories/teacher_glasses.glb", b"glTF glasses")
    town["accessories"] = [glasses]
    validate_character(town, path)
    assert cast.worn(glasses) and cast.worn(glasses, "default") and not cast.worn(glasses, "bare_eyes")
    assert cast.worn(_bun(), "bare_eyes")
    for outfits in (["tux"], [], ["default", "default"], "default"):
        with pytest.raises(CastError, match="outfits"):
            validate_character(dict(town, accessories=[dict(glasses, outfits=outfits)]), path)
    with pytest.raises(CastError, match="unknown"):
        validate_character(dict(town, hair=dict(glasses)), path)


@pytest.mark.parametrize("value", ["../outside.png", "/abs/shirt.png", "~/shirt.png", "c:/shirt.png", "a\\b.png", ""])
def test_asset_paths_stay_inside_the_cast(root, value):
    with pytest.raises(CastError):
        cast.asset_path(root[0], value)


def test_asset_path_rejects_a_symlink_out_of_the_cast(root, tmp_path_factory):
    path, _ = root
    outside = tmp_path_factory.mktemp("outside") / "shirt.png"
    _png(outside, (585, 559))
    (path / "link.png").symlink_to(outside)
    with pytest.raises(CastError, match="escapes"):
        cast.asset_path(path, "link.png")


def test_unknown_fields_are_problems(root):
    path, doc = root
    with pytest.raises(CastError, match="unknown"):
        validate_character(dict(doc, nickname="bro"), path)


def test_base_body_needs_its_cc_by_credit(root):
    path, doc = root
    broken = copy.deepcopy(doc)
    broken["credits"][0]["license"] = "Project original"
    with pytest.raises(CastError, match="CC-BY-4.0 credit"):
        validate_character(broken, path)


def test_a_changed_rig_file_is_rejected(root):
    path, doc = root
    (path / BASE).write_bytes(b"glTF other rig")
    with pytest.raises(CastError, match="rig hash"):
        validate_character(doc, path)


def test_clothing_must_be_a_classic_template(root):
    path, doc = root
    _png(path / "characters/big_bro/textures/shirt.png", (512, 512))
    with pytest.raises(CastError, match="585×559"):
        validate_character(doc, path)


def test_skinned_bacon_hair_needs_a_ramp(root):
    path, doc = root
    broken = copy.deepcopy(doc)
    del broken["colors"]["hair_ramp"]
    with pytest.raises(CastError, match="hair_ramp"):
        validate_character(broken, path)


def test_a_bone_hair_attachment_loads_its_glb(root):
    path, doc = root
    _glb(path / "accessories/mom_red_bun.glb")
    validate_character(dict(doc, hair=_bun()), path)


def test_a_bone_attachment_names_a_mixamo_bone(root):
    path, doc = root
    _glb(path / "accessories/mom_red_bun.glb")
    with pytest.raises(CastError, match="unknown Mixamo bone"):
        validate_character(dict(doc, hair=_bun(bone="mixamorig:Head_06_25")), path)


def test_a_bone_attachment_must_be_a_glb(root):
    path, doc = root
    (path / "accessories").mkdir()
    (path / "accessories/mom_red_bun.glb").write_bytes(b"not a glb")
    with pytest.raises(CastError, match="GLB"):
        validate_character(dict(doc, hair=_bun()), path)


@pytest.mark.parametrize("role", sorted(cast.PALETTES))
def test_paint_clothing_writes_transparent_classic_templates(role):
    images = paint_clothing(role)
    for image in images.values():
        assert image.size == (585, 559) and image.mode == "RGBA"
        assert image.getpixel((0, 0))[3] == 0
    x, y, w, h = cast.TORSO["F"]
    assert images["shirt"].getpixel((x + w // 2, y + 40))[3] == 255
    assert images["pants"].getpixel((x + w // 2, y + 40))[3] == 0
    assert images["pants"].getpixel((x + w // 2, y + h - 4))[3] == 255
    leg_x, leg_y, leg_w, _ = cast.LEFT["F"]
    assert images["shirt"].getpixel((leg_x + leg_w // 2, leg_y + 100))[3] == 0


def test_paint_clothing_is_reproducible():
    first, second = paint_clothing("lil_bro"), paint_clothing("lil_bro")
    assert all(first[kind].tobytes() == second[kind].tobytes() for kind in first)


def test_brothers_wear_different_outfits():
    x, y, _, _ = cast.TORSO["F"]
    big, lil = paint_clothing("big_bro")["shirt"], paint_clothing("lil_bro")["shirt"]
    r, g, b, _ = lil.getpixel((x + 20, y + 60))
    assert r > 200 and g > 180 and b < 80
    assert max(big.getpixel((x + 20, y + 60))[:3]) < 60


def test_write_clothing_writes_both_textures(tmp_path):
    written = write_clothing("mom", cast_root=tmp_path)
    assert [p.relative_to(tmp_path).as_posix() for p in written] == [
        "characters/mom/textures/shirt.png", "characters/mom/textures/pants.png"]
    assert all(Image.open(p).size == (585, 559) for p in written)


def test_paint_clothing_rejects_roles_without_a_palette():
    with pytest.raises(CastError, match="palette"):
        paint_clothing("grandma")


@pytest.mark.parametrize("role", BODY_ROLES)
def test_channel_cast_validates(role):
    root = cast.default_cast_root()
    if not (root / "characters" / role / "character.json").is_file():
        pytest.skip("channel cast not on this machine")
    doc = load_character(role, cast_root=root)
    assert any(c["license"] == "CC-BY-4.0" for c in doc["credits"])


def test_outfits_need_a_default(root):
    path, doc = root
    broken = copy.deepcopy(doc)
    broken["skin"]["outfits"] = {"pajamas": broken["skin"]["outfits"]["default"]}
    with pytest.raises(CastError, match="'default' outfit"):
        validate_character(broken, path)


def test_every_outfit_texture_is_checked(root):
    path, doc = root
    extra = copy.deepcopy(doc)
    extra["skin"]["outfits"]["pajamas"] = {"shirt": "characters/big_bro/textures/pj.png",
                                           "pants": "characters/big_bro/textures/pants.png"}
    with pytest.raises(CastError):
        validate_character(extra, path)
    _png(path / "characters/big_bro/textures/pj.png", (585, 559))
    validate_character(extra, path)
    assert cast.outfit_textures(extra, "pajamas")["shirt"].endswith("pj.png")


def test_outfit_textures_defaults_and_rejects_unknown_ids(root):
    _, doc = root
    assert cast.outfit_textures(doc) == doc["skin"]["outfits"]["default"]
    with pytest.raises(CastError, match="unknown outfit"):
        cast.outfit_textures(doc, "tux")


def test_scale_is_not_a_manifest_field(root):
    path, doc = root
    with pytest.raises(CastError, match="unknown"):
        validate_character(dict(doc, scale=0.72), path)


def test_the_fringe_is_lifted_clear_of_the_eyes_and_the_rest_of_the_hair_stays():
    from cf.rbx.cast import FACE_EYES_TOP_V, FRINGE_CLEAR_V, face_v, lift_fringe

    lo, hi = (-0.186, -0.207, 1.285), (0.19, 0.169, 1.656)
    lock = [(-0.004, 0.276, 1.523), (-0.042, 0.233, 1.523), (-0.07, 0.261, 1.538), (-0.03, 0.25, 1.6)]
    kept = [(-0.18, 0.18, 1.47), (0.0, -0.3, 1.45), (0.0, 0.25, 1.7), (0.25, 0.1, 1.5)]
    moved = lift_fringe(lock + kept, lo, hi)
    assert FRINGE_CLEAR_V > FACE_EYES_TOP_V
    assert all(face_v(z, lo, hi) >= FRINGE_CLEAR_V - 1e-9 for _, _, z in moved[:3])
    assert [p[:2] for p in moved] == [p[:2] for p in lock + kept]
    assert moved[0][2] <= moved[2][2] < moved[3][2]
    assert moved[4:] == kept


def test_dad_s_groom_is_stubble_and_a_moustache_clear_of_the_eyes():
    groom = cast.paint_groom("dad")
    assert groom.size == (512, 512) and groom.mode == "RGBA"
    alpha = groom.getchannel("A")
    assert alpha.crop((0, 0, 512, 228)).getbbox() is None
    assert alpha.crop((0, 228, 204, 280)).getbbox() is None and alpha.crop((308, 228, 512, 280)).getbbox() is None
    assert alpha.getpixel((256, 252)) == 255
    assert 40 < alpha.getpixel((256, 470)) < 220 and 40 < alpha.getpixel((120, 430)) < 220
    assert alpha.getpixel((256, 320)) < 255
    assert cast.paint_groom("big_bro") is None


def test_write_clothing_writes_dad_s_groom(tmp_path):
    written = write_clothing("dad", cast_root=tmp_path)
    assert [p.relative_to(tmp_path).as_posix() for p in written] == [
        "characters/dad/textures/shirt.png", "characters/dad/textures/pants.png",
        "characters/dad/textures/groom.png"]
    assert Image.open(written[-1]).size == (512, 512)


def test_a_face_under_layer_is_an_optional_face_sized_png(root):
    path, doc = root
    under = copy.deepcopy(doc)
    under["face_set"]["under"] = "characters/big_bro/textures/groom.png"
    with pytest.raises(CastError):
        validate_character(under, path)
    _png(path / "characters/big_bro/textures/groom.png", (256, 256))
    with pytest.raises(CastError, match="512"):
        validate_character(under, path)
    _png(path / "characters/big_bro/textures/groom.png", (512, 512))
    validate_character(under, path)


def _rgba(image):
    import numpy as np

    return np.asarray(image.convert("RGBA"), dtype=np.float32) / 255


def test_dad_s_groom_keeps_clear_of_every_face_decal_s_ink(tmp_path):
    import numpy as np
    from PIL import ImageFilter

    from cf.rbx import faces_art

    manifest = faces_art.write_library(tmp_path)
    groom = _rgba(cast.paint_groom("dad"))
    full = (groom[..., 3] > .99).sum()
    kept = {}
    for face in json.loads(manifest.read_text())["faces"]:
        decal = Image.open(tmp_path / face["file"])
        clipped = cast.clip_groom(groom, _rgba(decal))
        near = np.asarray(decal.getchannel("A").point(lambda a: 255 if a > 12 else 0).filter(ImageFilter.MaxFilter(9)))
        assert ((clipped[..., 3] > .05) & (near > 0)).sum() == 0, face["key"]
        moustache = (clipped[..., 3] > .99).sum()
        assert moustache == 0 or moustache >= full / 2, (face["key"], moustache, full)
        kept[face["key"]] = moustache
    assert kept["neutral"] == full and kept["smirk"] == full
    assert kept["scream_open"] == 0


def test_a_face_that_covers_half_the_moustache_takes_all_of_it_away():
    import numpy as np

    groom = _rgba(cast.paint_groom("dad"))
    face = np.zeros_like(groom)
    face[230:290, 200:262, 3] = 1
    clipped = cast.clip_groom(groom, face)
    assert (clipped[..., 3] > .99).sum() == 0
    assert clipped[470, 256, 3] == groom[470, 256, 3]
    blank = cast.clip_groom(groom, np.zeros_like(groom))
    assert np.array_equal(blank, groom)


def test_a_blink_leaves_dad_s_groom_exactly_as_its_open_eyed_face_has_it(tmp_path):
    import numpy as np

    from cf.rbx import faces_art, plan

    faces_art.write_library(tmp_path)
    groom = _rgba(cast.paint_groom("dad"))

    def under(key):
        pair = [plan.blink_pair(key)] if plan.blink_pair(key) else []
        return cast.clip_groom(groom, *[_rgba(Image.open(tmp_path / f"{k}.png")) for k in [key, *pair]])

    assert plan.blink_pair("angry") is None
    for face, blink in plan.BLINKS.items():
        assert plan.blink_pair(face) == blink and plan.blink_pair(blink) == face
        assert np.array_equal(under(face), under(blink)), face


@pytest.fixture
def swatches(tmp_path):
    import random

    folder = tmp_path / "swatches"
    folder.mkdir()
    for index, name in enumerate(clothing.SWATCHES):
        rng = random.Random(index)
        image = Image.new("L", (64, 64))
        image.putdata([rng.randint(90, 160) for _ in range(64 * 64)])
        image.save(folder / f"{name}.png")
    return folder


def test_every_town_role_but_none_other_has_outfits():
    assert set(clothing.OUTFITS) == set(TOWN_ROLES)
    assert all("default" in outfits for outfits in clothing.OUTFITS.values())
    assert set(clothing.OUTFITS["kid"]) == {"default", "classmate_a", "classmate_b", "it", "suit"}
    assert set(clothing.OUTFITS["neighbour"]) == {"default", "waiter", "resident_1", "resident_2", "boss", "date_a",
                                                  "date_b"}
    assert set(clothing.OUTFITS["teacher"]) == {"default", "bare_eyes"}


def test_an_outfit_named_after_another_wears_its_textures():
    assert clothing.texture_paths("kid", "it") == clothing.texture_paths("kid", "default") == {
        "shirt": "characters/kid/textures/shirt.png", "pants": "characters/kid/textures/pants.png"}
    assert clothing.texture_paths("kid", "classmate_a")["shirt"] == "characters/kid/textures/classmate_a/shirt.png"


def test_town_outfits_are_flat_dyed_classic_templates(swatches):
    import numpy as np

    images = clothing.paint_outfit(clothing.OUTFITS["mailman"]["default"], swatches)
    for image in images.values():
        assert image.size == (585, 559) and image.mode == "RGBA" and image.getpixel((0, 0))[3] == 0
    x, y, w, h = cast.TORSO["L"]
    side = np.asarray(images["shirt"].crop((x, y + 10, x + w, y + 100)))[..., :3].astype(int)
    assert np.abs(side - [0x3d, 0x7b, 0xd8]).max() <= 13 and side.std() > .5
    arm_x, arm_y, arm_w, _ = cast.RIGHT["F"]
    assert images["shirt"].getpixel((arm_x + arm_w // 2, arm_y + 20))[3] == 255
    assert images["shirt"].getpixel((arm_x + arm_w // 2, arm_y + 100))[3] == 0
    sleeved = clothing.paint_outfit(clothing.OUTFITS["teacher"]["default"], swatches)["shirt"]
    assert sleeved.getpixel((arm_x + arm_w // 2, arm_y + 100))[3] == 255
    leg_x, leg_y, leg_w, _ = cast.LEFT["F"]
    trousers = images["pants"].getpixel((leg_x + leg_w // 2, leg_y + 50))
    assert trousers[3] == 255 and max(abs(a - b) for a, b in zip(trousers, (0x26, 0x32, 0x4f))) <= 10


def test_write_outfits_is_byte_stable_and_skips_shared_outfits(tmp_path, swatches):
    (tmp_path / "clothing").mkdir()
    swatches.rename(tmp_path / "clothing" / "swatches")
    first = clothing.write_outfits("kid", cast_root=tmp_path)
    assert sorted(p.relative_to(tmp_path).as_posix() for p in first) == sorted(
        f"characters/kid/textures/{folder}{kind}.png" for folder in ("", "classmate_a/", "classmate_b/", "suit/")
        for kind in ("shirt", "pants"))
    before = {p: p.read_bytes() for p in first}
    clothing.write_outfits("kid", cast_root=tmp_path)
    assert all(p.read_bytes() == data for p, data in before.items())
    with pytest.raises(CastError, match="no town outfits"):
        clothing.write_outfits("mom", cast_root=tmp_path)
