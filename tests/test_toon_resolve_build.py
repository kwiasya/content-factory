import json
import sys
from pathlib import Path

import pytest

from cf.toon import compile as tc
from cf.toon import plan as tp
from cf.toon import resolve_build as rb
from fake_resolve import START, World, driver

REPO = Path(__file__).resolve().parents[1]
DEMO = REPO / "formats" / "cartoon" / "demo"
FIX = REPO / "tests" / "fixtures" / "toon"
OLD_ROOT = "/videos/demo/toon"


def demo_timeline() -> dict:
    return json.loads((DEMO / "timeline.json").read_text())


def stand_in_index(dirs: rb.ToonDirs, timeline: dict) -> dict:
    entries = []
    for aspect in ("9x16", "16x9"):
        idx = json.loads((FIX / f"demo-render-index-{aspect}.json").read_text())
        for e in idx["entries"]:
            e = dict(e, file=e["file"].replace(OLD_ROOT, str(dirs.toon)))
            Path(e["file"]).parent.mkdir(parents=True, exist_ok=True)
            Path(e["file"]).write_bytes(b"")
            entries.append(e)
    return {"schema": "cf-toon-render-index/1", "timeline": str(dirs.toon / "timeline.json"),
            "source_hash": timeline["source_hash"], "engine_hash": "sha256:" + "e" * 64,
            "entries": sorted(entries, key=lambda e: e["id"])}


@pytest.fixture
def dirs(tmp_path) -> rb.ToonDirs:
    return rb.ToonDirs.of(tmp_path / "videos" / "toon-demo")


def build(dirs, world=None, aspects=("9x16",), timeline=None, **kw):
    world = world or World(**kw)
    timeline = timeline or demo_timeline()
    reports = rb.build_episode(driver(world), dirs, timeline, stand_in_index(dirs, timeline), list(aspects))
    return world, reports


def vo_variant(tmp_path: Path) -> dict:
    import wave

    doc = json.loads((DEMO / "episode.json").read_text())
    for entry in doc["cast"].values():
        entry["rig"] = str(DEMO / entry["rig"])
    line = doc["scenes"][0]["shots"][0]["lines"][0]
    (tmp_path / "vo").mkdir()
    with wave.open(str(tmp_path / "vo" / "s01.wav"), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(48000)
        w.writeframes(b"\0\0" * (line["dur_f"] * 1600))
    line["vo"] = "vo/s01.wav"
    path = tmp_path / "episode.json"
    path.write_text(json.dumps(doc))
    return tc.compile_episode(path)


def test_toon_dirs_refuse_a_video_dir_inside_the_repo(tmp_path):
    with pytest.raises(rb.ToonBuildError, match="inside the repo"):
        rb.ToonDirs.of(DEMO)
    with pytest.raises(rb.ToonBuildError, match="inside the repo"):
        rb.ToonDirs.of(REPO)
    d = rb.ToonDirs.of(tmp_path / "v")
    assert (d.toon, d.clips, d.out, d.subtitles) == (
        tmp_path.resolve() / "v" / "toon", tmp_path.resolve() / "v" / "toon" / "clips",
        tmp_path.resolve() / "v" / "out", tmp_path.resolve() / "v" / "toon" / "subtitles")


def test_next_timeline_name_counts_per_episode_and_aspect():
    existing = ["demo 9x16 b001", "demo 9x16 b002", "demo 16x9 b007", "other 9x16 b009", "demo 9x16 draft"]
    assert rb.next_timeline_name(existing, "demo", "9x16") == "demo 9x16 b003"
    assert rb.next_timeline_name(existing, "demo", "16x9") == "demo 16x9 b008"
    assert rb.next_timeline_name([], "demo", "16x9") == "demo 16x9 b001"


def test_build_demo_on_the_fake_has_zero_mismatches(dirs):
    world, (report,) = build(dirs)
    assert report["ok"] is True and report["mismatches"] == []
    assert report["timeline"] == "demo 9x16 b001"
    project = world.projects["cf-toon-demo"]
    tl = project.timelines[0]
    assert tl.name == "demo 9x16 b001" and tl.folder.name == "demo timelines"
    assert [tl.GetTrackName("video", i) for i in (1, 2, 3, 4)] == ["PICTURE", "TRANSITIONS", "CARDS", "CAPTIONS"]
    assert [tl.GetTrackName("audio", i) for i in (1, 2, 3)] == ["VO", "SFX", "MUSIC"]
    assert len(tl.markers) == 5 and len(tl.tracks["subtitle"][0]) == 3
    assert project.settings["timelineFrameRate"] == 30.0 and project.settings["timelineResolutionWidth"] == "1080"
    saved = json.loads((dirs.toon / "build-demo-9x16-b001.json").read_text())
    assert saved["ok"] is True and saved["source_hash"] == demo_timeline()["source_hash"]
    assert saved["engine_hash"] == "sha256:" + "e" * 64
    assert saved["plan"] == str(dirs.toon / "plan-demo-9x16-b001.json")
    assert [r["key"] for r in saved["settings"] if r["target"] == "project"] == list(tp.PROJECT_SETTINGS_ORDER)
    assert len(saved["placed"]) == len(json.loads((dirs.toon / "plan-demo-9x16-b001.json").read_text())["placements"])
    assert "SaveProject" in world.methods("pm")


def test_subtitle_is_appended_first_and_alone(dirs):
    world, _ = build(dirs)
    appends = [c[2][0] for c in world.calls if c[1] == "AppendToTimeline"]
    assert appends[0] == [{"mediaPoolItem": "demo-9x16-b001.srt"}]
    tl = world.projects["cf-toon-demo"].timelines[0]
    cues = [(it.start - START, it.end - START, it.name) for it in tl.tracks["subtitle"][0]]
    assert cues == [(4, 40, "I fixed the toaster."), (131, 153, "Wrong kitchen."), (187, 219, "It also makes toast.")]


def test_caption_stills_appended_alone_and_trimmed(dirs):
    world, (report,) = build(dirs)
    appends = [c[2][0] for c in world.calls if c[1] == "AppendToTimeline"]
    stills = [a for a in appends if any(i["mediaPoolItem"].endswith(".png") for i in a)]
    assert [len(a) for a in stills] == [1, 1, 1]
    tl = world.projects["cf-toon-demo"].timelines[0]
    v4 = [(it.start - START, it.end - START) for it in tl.GetItemListInTrack("video", 4)]
    assert v4 == [(4, 40), (131, 155), (187, 219)]
    rows = {r["id"]: r for r in report["stills"]}
    assert rows["s03.c1"] == {"id": "s03.c1", "laid_end": START + 131 + 150, "end": START + 155, "trimmed": True}


def test_audio_lands_on_its_track_as_media_type_2(tmp_path):
    dirs = rb.ToonDirs.of(tmp_path / "v")
    timeline = vo_variant(tmp_path)
    world, (report,) = build(dirs, timeline=timeline)
    assert report["mismatches"] == []
    audio = [i for c in world.calls if c[1] == "AppendToTimeline" for i in c[2][0] if i.get("mediaType") == 2]
    assert audio == [{"mediaPoolItem": "s01.wav", "startFrame": 0, "endFrame": 36, "recordFrame": START + 4,
                      "trackIndex": 1, "mediaType": 2}]
    tl = world.projects["cf-toon-demo"].timelines[0]
    (vo,) = tl.GetItemListInTrack("audio", 1)
    assert (vo.start - START, vo.end - START, vo.clip.path) == (4, 40, str(tmp_path / "vo" / "s01.wav"))
    assert vo.GetProperties()["AudioVolume"] == -3.01
    assert ("item:s01.wav", "SetProperties", ({"AudioVolume": -3.01},)) in world.calls


def test_markers_read_back_with_custom_data(dirs):
    world, (report,) = build(dirs)
    tl = world.projects["cf-toon-demo"].timelines[0]
    assert sorted(tl.markers) == [0, 45, 123, 159, 183]
    assert tl.markers[183]["color"] == "Red" and tl.markers[183]["note"] == "It also makes toast."
    assert json.loads(tl.markers[183]["customData"]) == {"notes": "Punchline, then the deadpan hold.",
                                                         "scene": "sc02", "shot": "s05"}
    tl.markers[45]["customData"] = "{}"
    plan = json.loads((dirs.toon / "plan-demo-9x16-b001.json").read_text())
    got = rb.read_back(driver(world), tl, plan, rb.srt_cues(demo_timeline()))
    assert got == ["marker s02 at 45: customData '{}', plan " + repr(plan["markers"][1]["custom_data"])]


def test_item_one_frame_late_is_a_named_mismatch(dirs):
    late = str(dirs.toon / "clips" / "s03-picture-9x16-cc14504e.mov")
    world, (report,) = build(dirs, late={late: 1})
    assert report["ok"] is False
    assert any(m.startswith("s03.picture: no item on video 1 starts at 123") for m in report["mismatches"])


def test_clip_used_to_its_last_frame_reads_back_without_a_mismatch(dirs):
    clip = str(dirs.toon / "clips" / "t-s03-9x16-f2cd2468.mov")
    world, (report,) = build(dirs, clip_frames={clip: 6})
    (item,) = world.projects["cf-toon-demo"].timelines[0].GetItemListInTrack("video", 2)
    assert (item.GetSourceStartFrame(), item.GetSourceEndFrame(), item.GetDuration()) == (0, 5, 6)
    assert report["mismatches"] == []


def test_second_build_creates_b002_and_leaves_b001_untouched(dirs):
    world, _ = build(dirs)
    project = world.projects["cf-toon-demo"]
    b001 = project.timelines[0]
    before = {k: [(it.start, it.end, it.clip.path) for track in lane for it in track] for k, lane in b001.tracks.items()}
    markers = dict(b001.markers)
    world, (report,) = build(dirs, world=world)
    assert report["timeline"] == "demo 9x16 b002" and report["ok"] is True
    assert [t.name for t in project.timelines] == ["demo 9x16 b001", "demo 9x16 b002"]
    assert "DeleteTimelines" not in world.methods()
    after = {k: [(it.start, it.end, it.clip.path) for track in lane for it in track] for k, lane in b001.tracks.items()}
    assert (after, b001.markers) == (before, markers)
    pngs = [c for f in [project.media_pool.root, *project.media_pool.root.subs] for c in f.clips if c.kind == "Still"]
    assert len(pngs) == 3


def test_16x9_timeline_gets_custom_settings_and_the_project_stays_portrait(dirs):
    world, reports = build(dirs, aspects=("9x16", "16x9"))
    assert [r["ok"] for r in reports] == [True, True]
    project = world.projects["cf-toon-demo"]
    portrait, landscape = project.timelines
    assert portrait.own == {"useCustomSettings": "0"}
    assert landscape.own == {"useCustomSettings": "1", "timelineResolutionWidth": "1920",
                             "timelineResolutionHeight": "1080", "timelineFrameRate": 30.0}
    assert (project.settings["timelineResolutionWidth"], project.settings["timelineResolutionHeight"]) == (
        "1080", "1920")
    keys = [c[2][0] for c in world.calls if c[0] == "timeline:demo 16x9 b001" and c[1] == "SetSettings"]
    assert [next(iter(k)) for k in keys] == list(tp.TIMELINE_SETTINGS_ORDER)
    assert [it.end - START for it in landscape.GetItemListInTrack("video", 4)] == [155, 219]


def test_each_version_imports_its_own_srt_file(dirs):
    world, _ = build(dirs)
    world, _ = build(dirs, world=world)
    srt = [c[2][0] for c in world.calls if c[1] == "ImportMedia" and c[2][0][0].endswith(".srt")]
    assert srt == [[str(dirs.subtitles / "demo-9x16-b001.srt")], [str(dirs.subtitles / "demo-9x16-b002.srt")]]
    assert (dirs.subtitles / "demo-9x16-b002.srt").read_text(encoding="utf-8") == (
        FIX / "demo-9x16.srt").read_text(encoding="utf-8")


def test_build_cli_inside_the_repo_exits_1_with_one_line(capsys):
    from cf.toon.__main__ import main

    assert main(["build", str(DEMO), "--episode", str(DEMO / "episode.json")]) == 1
    out = capsys.readouterr().out.strip().splitlines()
    assert len(out) == 1 and "inside the repo" in out[0]


STUB = """
import json, sys
from pathlib import Path
a = dict(zip(sys.argv[1::2], sys.argv[2::2]))
toon = Path(a["--out"]).parent
tl = json.loads(Path(a["--timeline"]).read_text())
with (toon / "calls.log").open("a") as f:
    f.write("render " + " ".join(sys.argv[1:]) + "\\n")
idx = json.loads(Path(FIXTURE).read_text())
idx.update(source_hash=tl["source_hash"], timeline=a["--timeline"])
(toon / "render-index.json").write_text(json.dumps(idx))
"""


def test_prepare_runs_compile_then_render_then_reads_the_index(dirs, tmp_path, monkeypatch):
    stub = tmp_path / "stub.py"
    stub.write_text(f"FIXTURE = {str(FIX / 'demo-render-index-9x16.json')!r}\n" + STUB)
    order = []
    real_compile = tc.compile_episode

    def compile_spy(path, **kw):
        order.append("compile")
        assert not (dirs.toon / "calls.log").exists()
        return real_compile(path, **kw)

    monkeypatch.setattr(tc, "compile_episode", compile_spy)
    timeline, index = rb.prepare(dirs, DEMO / "episode.json", ["9x16", "16x9"], node=sys.executable, renderer=stub)
    log = (dirs.toon / "calls.log").read_text().splitlines()
    assert order == ["compile"]
    assert log == [f"render --timeline {dirs.toon / 'timeline.json'} --out {dirs.clips} --aspect both --preview"]
    assert timeline == json.loads((dirs.toon / "timeline.json").read_text())
    assert timeline["source_hash"] == demo_timeline()["source_hash"]
    assert index["source_hash"] == timeline["source_hash"] and index["timeline"] == str(dirs.toon / "timeline.json")


def test_prepare_names_the_renderer_failure(dirs, tmp_path):
    stub = tmp_path / "fail.py"
    stub.write_text("import sys\nprint('bundling', file=sys.stderr)\nprint('render-toon.mjs: s02 failed', "
                    "file=sys.stderr)\nsys.exit(3)\n")
    with pytest.raises(rb.ToonBuildError, match=r"render-toon\.mjs exit 3: render-toon\.mjs: s02 failed"):
        rb.prepare(dirs, DEMO / "episode.json", ["9x16"], node=sys.executable, renderer=stub)


def render_setup(dirs, monkeypatch):
    from contextlib import nullcontext

    from cf.toon import __main__ as cli

    world, _ = build(dirs)
    timeline = demo_timeline()
    tc.write(timeline, dirs.toon / "timeline.json")
    tc.write(stand_in_index(dirs, timeline), dirs.toon / "render-index.json")
    project = world.projects["cf-toon-demo"]
    project.media_pool.CreateEmptyTimeline("other")
    world.page = "color"
    monkeypatch.setattr(cli, "_connect", lambda: driver(world))
    monkeypatch.setattr(cli, "resolve_lock", lambda: nullcontext())
    monkeypatch.setattr(cli.render_check, "run", lambda *a, **k: 0)
    monkeypatch.setattr(cli.verify, "ssim_frames", lambda a, b: [1.0] * 243)
    monkeypatch.setattr(cli.verify, "palette_diff", lambda png, clip, f: {"max": 1, "mean": 0.1, "ok": True})
    return world, project, cli


def test_render_on_the_fake_checks_the_palette_and_restores_page_and_timeline(dirs, monkeypatch, capsys):
    world, project, cli = render_setup(dirs, monkeypatch)
    assert cli.main(["render", str(dirs.video), "--timeline", "demo 9x16 b001"]) == 0
    assert (dirs.out / "demo-9x16-b001.mp4").is_file()
    assert world.page == "color" and project.current_timeline.name == "other"
    b001 = project.timelines[0]
    assert b001.enabled == {("subtitle", 1): True}
    assert [c[2] for c in world.calls if c[1] == "SetTrackEnable"] == [("subtitle", 1, False), ("subtitle", 1, True)]
    report = json.loads((dirs.out / "render-demo-9x16-b001.json").read_text())
    pal = report["palette"]
    assert (report["ok"], pal["status"], pal["skipped"], pal["calibration"]["trusted"]) == (True, "ok", [], True)
    assert [(s["shot"], s["mode"], s["offset"]) for s in pal["samples"]] == [
        ("s01", "composite", 40), ("s02", "item", 84), ("s03", "composite", 130), ("s04", "composite", 171),
        ("s05", "composite", 219)]
    assert ("item:s02-picture-9x16-cee22c6f.mov", "ExportFrame", (39,)) in world.calls
    assert "palette ok max 1" in capsys.readouterr().out


def test_palette_without_the_v1_item_exits_1_with_one_line(dirs, monkeypatch, capsys):
    world, project, cli = render_setup(dirs, monkeypatch)
    v1 = project.timelines[0].tracks["video"][0]
    v1[:] = [it for it in v1 if "s02-picture" not in it.clip.path]
    assert cli.main(["render", str(dirs.video), "--timeline", "demo 9x16 b001"]) == 1
    out = capsys.readouterr().out.strip().splitlines()
    assert out == ["demo 9x16 b001: no V1 item starts at 45 for s02"]
    assert world.page == "color" and project.current_timeline.name == "other"
    assert project.timelines[0].enabled == {("subtitle", 1): True}
