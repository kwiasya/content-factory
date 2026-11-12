import copy
import json
from pathlib import Path

import pytest

from cf.toon import compile as tc
from cf.toon import plan, tokens

REPO = Path(__file__).resolve().parents[1]
DEMO = REPO / "formats" / "cartoon" / "demo"
FIX = REPO / "tests" / "fixtures" / "toon"
S12 = REPO / "tests" / "smoke" / "out" / "S12_toon_color_alpha.json"
CANVAS_KEYS = ("timelineResolutionWidth", "timelineResolutionHeight", "timelineFrameRate")


@pytest.fixture(scope="module")
def style():
    return tokens.load_style()


@pytest.fixture
def timeline():
    return json.loads((DEMO / "timeline.json").read_text())


def index(aspect: str) -> dict:
    return json.loads((FIX / f"demo-render-index-{aspect}.json").read_text())


def make(timeline, idx, aspect, style):
    return plan.plan_aspect(timeline, idx, aspect, timeline_name=f"demo {aspect} b001", project="cf-toon-demo",
                            project_color=plan.PROJECT_COLOR, style=style, color_source=plan.PROJECT_COLOR_SOURCE)


def by_id(p: dict) -> dict:
    return {x["id"]: x for x in p["placements"]}


def demo_variant(tmp_path: Path, edit) -> dict:
    doc = json.loads((DEMO / "episode.json").read_text())
    for entry in doc["cast"].values():
        entry["rig"] = str(DEMO / entry["rig"])
    edit(doc, tmp_path)
    path = tmp_path / "episode.json"
    path.write_text(json.dumps(doc))
    return tc.compile_episode(path)


def write_wav(path: Path, dur_f: int, fps: int, rate: int = 48000, channels: int = 1) -> Path:
    import wave

    with wave.open(str(path), "wb") as w:
        w.setnchannels(channels)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(b"\0\0" * channels * (dur_f * rate // fps))
    return path


def rehash(idx: dict, timeline: dict) -> dict:
    return dict(idx, source_hash=timeline["source_hash"])


@pytest.mark.parametrize("aspect", ["9x16", "16x9"])
def test_demo_plan_matches_golden(timeline, style, aspect):
    got = make(timeline, index(aspect), aspect, style)
    assert got == json.loads((FIX / f"demo-plan-{aspect}.json").read_text())


def test_plan_header_canvas_settings_and_render(timeline, style):
    p = make(timeline, index("16x9"), "16x9", style)
    assert p["schema"] == "cf-toon-plan/1"
    assert p["timeline"] == "demo 16x9 b001" and p["project"] == "cf-toon-demo"
    assert p["source_hash"] == timeline["source_hash"]
    assert p["canvas"] == {"width": 1920, "height": 1080, "fps": 30}
    assert p["project_settings"] == {"colorScienceMode": "davinciYRGB", "separateColorSpaceAndGamma": "0",
                                     "colorSpaceTimeline": "Rec.709 Gamma 2.4", "colorSpaceOutput": "Rec.709 Gamma 2.4",
                                     "timelineResolutionWidth": "1080", "timelineResolutionHeight": "1920",
                                     "timelineFrameRate": "30"}
    assert p["timeline_settings"] == {"useCustomSettings": "1", "timelineResolutionWidth": "1920",
                                      "timelineResolutionHeight": "1080", "timelineFrameRate": "30"}
    assert p["tracks"] == {"video": {"1": "PICTURE", "2": "TRANSITIONS", "3": "CARDS", "4": "CAPTIONS"},
                           "audio": {"1": "VO", "2": "SFX", "3": "MUSIC"}}
    assert p["bins"]["captions"] == "demo captions"
    assert p["srt"] == {"cues": 3}
    assert p["render"] == {"video_kbps": 22000}
    assert p["markers"][4] == {"offset_f": 183, "color": "Red", "name": "s05", "note": "It also makes toast.",
                               "custom_data": json.dumps({"notes": "Punchline, then the deadpan hold.",
                                                          "scene": "sc02", "shot": "s05"}, sort_keys=True)}


@pytest.mark.parametrize("aspect", ["9x16", "16x9"])
def test_plan_has_no_srt_file_render_out_or_preset(timeline, style, aspect):
    p = make(timeline, index(aspect), aspect, style)
    assert set(p["srt"]) == {"cues"} and set(p["render"]) == {"video_kbps"}
    golden = json.loads((FIX / f"demo-plan-{aspect}.json").read_text())
    assert set(golden["srt"]) == {"cues"} and set(golden["render"]) == {"video_kbps"}


def test_picture_source_range_skips_the_handles(timeline, style):
    p = by_id(make(timeline, index("9x16"), "9x16", style))
    s01, s03 = p["s01.picture"], p["s03.picture"]
    assert (s01["track_type"], s01["track_index"], s01["media_type"]) == ("video", 1, 1)
    assert (s01["record_offset"], s01["duration"], s01["src_start"], s01["src_end"]) == (0, 45, 15, 60)
    assert (s03["record_offset"], s03["duration"], s03["src_start"], s03["src_end"]) == (123, 36, 15, 51)
    assert s01["file"].endswith(".mov") and s01["still"] is False
    t = p["t-s03"]
    assert (t["kind"], t["track_index"], t["record_offset"], t["duration"], t["src_start"], t["src_end"]) == (
        "transition", 2, 120, 6, 0, 6)


def test_caption_stills_only_in_their_aspects(timeline, style):
    portrait = by_id(make(timeline, index("9x16"), "9x16", style))
    landscape = by_id(make(timeline, index("16x9"), "16x9", style))
    assert sorted(k for k, x in portrait.items() if x["kind"] == "caption") == ["s01.c1", "s03.c1", "s05.c1"]
    assert sorted(k for k, x in landscape.items() if x["kind"] == "caption") == ["s03.c1", "s05.c1"]
    c = portrait["s03.c1"]
    assert (c["track_index"], c["record_offset"], c["duration"], c["src_start"], c["src_end"], c["still"]) == (
        4, 131, 24, 0, 24, True)


def test_cards_clip_only_for_shots_with_cards_and_never_faded(timeline, style):
    p = make(timeline, index("9x16"), "9x16", style)
    cards = [x for x in p["placements"] if x["kind"] == "cards"]
    assert [x["id"] for x in cards] == ["s02.cards"]
    assert (cards[0]["track_index"], cards[0]["record_offset"], cards[0]["src_start"], cards[0]["src_end"]) == (
        3, 45, 15, 93)
    assert cards[0]["fades"] is None


def test_placements_sorted_by_track_and_record(timeline, style):
    p = make(timeline, index("9x16"), "9x16", style)
    keys = [(x["track_type"], x["track_index"], x["record_offset"]) for x in p["placements"]]
    assert keys == sorted(keys)


def test_out_of_slice_shot_has_no_placement(tmp_path, style):
    def edit(doc, _):
        doc["slice"] = ["s01", "s03"]
    tl = demo_variant(tmp_path, edit)
    idx = rehash(index("9x16"), tl)
    idx["entries"] = [e for e in idx["entries"] if e["id"].split(".")[0] in ("s01", "s03", "preview")]
    ids = set(by_id(make(tl, idx, "9x16", style)))
    assert ids == {"s01.picture", "s03.picture", "s01.c1", "s03.c1"}


def test_missing_index_entry_and_wrong_frame_count_raise_plan_error(timeline, style):
    idx = index("9x16")
    idx["entries"] = [e for e in idx["entries"] if e["id"] != "s04.picture.9x16"]
    with pytest.raises(plan.PlanError, match=r"s04\.picture\.9x16"):
        make(timeline, idx, "9x16", style)
    idx = index("9x16")
    next(e for e in idx["entries"] if e["id"] == "s02.cards.9x16")["frames"] = 92
    with pytest.raises(plan.PlanError, match=r"s02\.cards\.9x16.*92.*108"):
        make(timeline, idx, "9x16", style)
    idx = index("9x16")
    next(e for e in idx["entries"] if e["id"] == "t-s03.9x16")["width"] = 2160
    with pytest.raises(plan.PlanError, match=r"t-s03\.9x16.*2160"):
        make(timeline, idx, "9x16", style)


def test_stale_render_index_raises_plan_error(timeline, style):
    idx = dict(index("9x16"), source_hash="sha256:" + "1" * 64)
    with pytest.raises(plan.PlanError, match="source_hash"):
        make(timeline, idx, "9x16", style)


def test_caption_longer_than_150_frames_raises_plan_error(timeline, style):
    tl = copy.deepcopy(timeline)
    tl["captions"][2]["dur_f"] = 151
    with pytest.raises(plan.PlanError, match=r"s05\.c1.*150"):
        make(tl, index("9x16"), "9x16", style)


def test_srt_matches_golden(timeline):
    text = plan.srt_text(timeline, "9x16")
    assert text == (FIX / "demo-9x16.srt").read_text(encoding="utf-8")
    assert text.startswith("1\n00:00:00,133 --> 00:00:01,333\nI fixed the toaster.\n\n2\n00:00:04,367 --> ")
    assert text.endswith("It also makes toast.\n")


def test_audio_placements_on_vo_sfx_music_tracks_with_fades(tmp_path, style):
    def edit(doc, root):
        (root / "vo").mkdir()
        write_wav(root / "hit.wav", 9, doc["fps"])
        write_wav(root / "bed.wav", 200, doc["fps"], channels=2)
        shot = doc["scenes"][0]["shots"][0]
        write_wav(root / "vo" / "s01.wav", shot["lines"][0]["dur_f"], doc["fps"])
        shot["lines"][0]["vo"] = "vo/s01.wav"
        shot["sfx"] = [{"file": "hit.wav", "at_f": 10, "db": -6}]
        doc["music"] = [{"file": "bed.wav", "record_f": 0, "dur_f": 200, "db": -18, "fade_out_f": 30}]
    tl = demo_variant(tmp_path, edit)
    p = by_id(make(tl, rehash(index("9x16"), tl), "9x16", style))
    vo, sfx, music = p["s01.l1"], p["s01.sfx1"], p["m1"]
    assert (vo["kind"], vo["track_type"], vo["track_index"], vo["media_type"]) == ("vo", "audio", 1, 2)
    assert (vo["file"], vo["record_offset"], vo["duration"], vo["src_start"], vo["src_end"]) == (
        str(tmp_path / "vo" / "s01.wav"), 4, 36, 0, 36)
    assert (vo["volume_db"], vo["channel_db"], vo["fades"]) == (None, 0.0, None)
    assert plan.MONO_ON_STEREO_DB == -3.01
    assert (sfx["track_index"], sfx["record_offset"], sfx["duration"], sfx["src_end"]) == (2, 10, None, None)
    assert (sfx["channel_db"], sfx["volume_db"]) == (-3.01, -9.01)
    assert (music["track_index"], music["record_offset"], music["duration"]) == (3, 0, 200)
    assert (music["channel_db"], music["volume_db"]) == (0.0, -18)
    assert all(x["channel_db"] is None for x in p.values() if x["track_type"] == "video")
    assert music["fades"] == {"FadeIn": 0, "FadeOut": 30}


@pytest.mark.skipif(__import__("shutil").which("ffmpeg") is None, reason="no ffmpeg")
def test_float_wav_channels_come_from_ffprobe(tmp_path, style):
    import subprocess

    def edit(doc, root):
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-nostdin", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=mono",
                        "-t", "0.3", "-c:a", "pcm_f32le", str(root / "hit.wav")], check=True)
        doc["scenes"][0]["shots"][0]["sfx"] = [{"file": "hit.wav", "at_f": 10, "db": -6}]
    tl = demo_variant(tmp_path, edit)
    sfx = by_id(make(tl, rehash(index("9x16"), tl), "9x16", style))["s01.sfx1"]
    assert (sfx["channel_db"], sfx["volume_db"]) == (-3.01, -9.01)


def test_unreadable_audio_file_raises_plan_error(tmp_path, style):
    def edit(doc, root):
        (root / "hit.wav").write_bytes(b"")
        doc["scenes"][0]["shots"][0]["sfx"] = [{"file": "hit.wav", "at_f": 10, "db": -6}]
    tl = demo_variant(tmp_path, edit)
    with pytest.raises(plan.PlanError, match=r"s01\.sfx1: cannot read the channels of .*hit\.wav"):
        make(tl, rehash(index("9x16"), tl), "9x16", style)


def test_cli_plan_writes_the_golden_plan_and_srt(tmp_path):
    from cf.toon.__main__ import main

    toon = tmp_path / "video" / "toon"
    toon.mkdir(parents=True)
    (toon / "timeline.json").write_bytes((DEMO / "timeline.json").read_bytes())
    (toon / "render-index.json").write_bytes((FIX / "demo-render-index-9x16.json").read_bytes())
    color = tmp_path / "color.json"
    color.write_text(json.dumps(plan.PROJECT_COLOR))
    assert main(["plan", str(tmp_path / "video"), "--aspect", "9x16", "--timeline-name", "demo 9x16 b001",
                 "--color-json", str(color)]) == 0
    got = json.loads((toon / "plan-9x16.json").read_text())
    assert got.pop("project_color_source") == str(color)
    want = json.loads((FIX / "demo-plan-9x16.json").read_text())
    want.pop("project_color_source")
    assert got == want
    assert (toon / "demo-9x16.srt").read_text(encoding="utf-8") == (FIX / "demo-9x16.srt").read_text(encoding="utf-8")


def test_cli_plan_defaults_to_the_s12_colour(tmp_path):
    from cf.toon.__main__ import main

    (tmp_path / "timeline.json").write_bytes((DEMO / "timeline.json").read_bytes())
    (tmp_path / "render-index.json").write_bytes((FIX / "demo-render-index-16x9.json").read_bytes())
    assert main(["plan", str(tmp_path), "--aspect", "16x9", "--timeline-name", "demo 16x9 b001"]) == 0
    got = json.loads((tmp_path / "plan-16x9.json").read_text())
    assert got["project_color_source"] == "S12 chosen yrgb (tests/smoke/out/S12_toon_color_alpha.json)"
    assert {k: got["project_settings"][k] for k in plan.PROJECT_COLOR} == {
        "colorScienceMode": "davinciYRGB", "separateColorSpaceAndGamma": "0",
        "colorSpaceTimeline": "Rec.709 Gamma 2.4", "colorSpaceOutput": "Rec.709 Gamma 2.4"}


def test_cf_toon_never_imports_cf_build():
    import subprocess
    import sys

    code = "import sys, cf.toon.__main__, cf.toon.resolve_build, cf.toon.verify; print('cf.build' in sys.modules)"
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True,
                         env={"PYTHONPATH": str(REPO / "src")})
    assert out.stdout.strip() == "False"


def test_project_color_is_the_s12_choice():
    chosen = json.loads(S12.read_text())["chosen"]
    assert chosen["id"] == "yrgb"
    want = {k: v for k, v in chosen["project_settings"].items() if k not in CANVAS_KEYS}
    assert plan.PROJECT_COLOR == want
    assert plan.PROJECT_SETTINGS_ORDER == tuple(chosen["project_settings"])
    assert float(chosen["project_settings"]["timelineFrameRate"]) == 30


@pytest.mark.parametrize("aspect", ["9x16", "16x9"])
def test_project_settings_use_the_portrait_canvas_in_both_aspects(timeline, style, aspect):
    p = make(timeline, index(aspect), aspect, style)
    assert {k: p["project_settings"][k] for k in CANVAS_KEYS} == {
        "timelineResolutionWidth": "1080", "timelineResolutionHeight": "1920", "timelineFrameRate": "30"}
    assert set(p["project_settings"]) == set(plan.PROJECT_SETTINGS_ORDER)


def test_project_canvas_is_the_only_aspect_without_portrait(timeline, style):
    tl = copy.deepcopy(timeline)
    del tl["aspects"]["9x16"]
    p = make(tl, index("16x9"), "16x9", style)
    assert p["project_settings"]["timelineResolutionWidth"] == "1920"
    assert p["timeline_settings"]["timelineResolutionWidth"] == "1920"


def test_every_timeline_gets_custom_settings(timeline, style):
    portrait = make(timeline, index("9x16"), "9x16", style)["timeline_settings"]
    assert portrait == {"useCustomSettings": "1", "timelineResolutionWidth": "1080",
                        "timelineResolutionHeight": "1920", "timelineFrameRate": "30"}
    landscape = make(timeline, index("16x9"), "16x9", style)["timeline_settings"]
    assert list(landscape) == list(plan.TIMELINE_SETTINGS_ORDER)
    assert landscape == {"useCustomSettings": "1", "timelineResolutionWidth": "1920",
                         "timelineResolutionHeight": "1080", "timelineFrameRate": "30"}


def test_cli_plan_without_a_render_index_exits_1_with_one_line(tmp_path, capsys):
    from cf.toon.__main__ import main

    (tmp_path / "timeline.json").write_bytes((DEMO / "timeline.json").read_bytes())
    assert main(["plan", str(tmp_path), "--aspect", "9x16", "--timeline-name", "demo 9x16 b001"]) == 1
    out = capsys.readouterr().out.strip().splitlines()
    assert len(out) == 1 and "render-index.json" in out[0] and "not found" in out[0]


def test_still_limit_is_shared_with_validation():
    from cf.toon import schema

    assert plan.STILL_MAX_F is schema.STILL_MAX_F
