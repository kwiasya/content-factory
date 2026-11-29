import subprocess
import wave
from pathlib import Path
from types import SimpleNamespace

import pytest

from cf import render_check
from cf.rbx import sound

needs_ffmpeg = pytest.mark.skipif(not Path(render_check.FFMPEG).exists(), reason="ffmpeg is not installed")


def _tone(path: Path, source: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run([render_check.FFMPEG, "-v", "error", "-y", "-f", "lavfi", "-i", source, "-ac", "1", str(path)],
                   check=True)
    return path


def _asset(name, duration_s=1.0, i=-14.0, tp=-1.0, root=Path("/pack")):
    return SimpleNamespace(ref=f"@sfx/{name}", name=name, root=root, primary={"path": f"sfx/{name}.wav"},
                           path=root / "sfx" / f"{name}.wav", duration_s=duration_s,
                           loudness={"i": i, "tp": tp, "lra": 0.0, "method": "loudnorm"})


class FakeLibrary:
    def __init__(self, *assets):
        self.by_ref = {a.ref: a for a in assets}

    def resolve(self, ref):
        return self.by_ref.get(ref)


def _shot(sid, frames, *cues):
    return {"id": sid, "frames": frames, "sound": list(cues)}


def test_hint_refs_become_cues_at_their_frame_in_their_shot():
    lib = FakeLibrary(_asset("boom"), _asset("huh"))
    ep = {"fps": 30, "shots": [
        _shot("s01", 40, {"kind": "hit", "at": 5, "hint": "@sfx/boom, light"}),
        _shot("s02", 30, {"kind": "interjection", "at": 3, "role": "mom", "hint": "@sfx/huh"},
              {"kind": "sfx", "at": 9, "hint": "door creak"}),
    ]}
    sheet = sound.draft(ep, lib)
    assert sheet["schema"] == "cf-rbx-sound/2" and sheet["fps"] == 30
    assert [(c["ref"], c["kind"], c["shot"], c["at"]) for c in sheet["cues"]] == [
        ("@sfx/boom", "hit", "s01", 5), ("@sfx/huh", "interjection", "s02", 3)]
    assert [c["at"] for c in sound.placed(sheet, ep)] == [5, 43]
    assert sheet["unplaced"] == [{"shot": "s02", "at": 9, "kind": "sfx", "hint": "door creak"}]


def test_each_cue_is_normalised_to_its_kind_target_without_its_peak_passing_minus_one():
    lib = FakeLibrary(_asset("boom", 1.25, i=-8.9, tp=-0.48), _asset("pop", 0.29, i=-25.6, tp=-5.0),
                      _asset("nooo", 3.4, i=-5.0, tp=-0.2))
    ep = {"fps": 30, "shots": [_shot("s01", 90, {"kind": "hit", "at": 0, "hint": "@sfx/boom"},
                                     {"kind": "hit", "at": 10, "hint": "@sfx/pop"},
                                     {"kind": "interjection", "at": 20, "role": "x", "hint": "@sfx/nooo"})]}
    boom, pop, nooo = sound.draft(ep, lib)["cues"]
    assert boom["gain_db"] == -7.1
    assert pop["gain_db"] == 4.0
    assert nooo["gain_db"] == -9.0
    assert (boom["src_start"], boom["dur"], boom["fade_out"]) == (0.0, 1.25, 0.0)
    assert (nooo["dur"], nooo["fade_out"]) == (2.0, 0.05)


def test_a_bed_span_plays_its_songs_as_continuous_runs_anchored_to_where_the_span_ends():
    lib = FakeLibrary(_asset("song", 30.0, i=-20.0, tp=-4.0), _asset("sting", 1.0, i=-24.0, tp=-6.0),
                      _asset("riser", 10.0, i=-24.0, tp=-6.0))
    ep = {"fps": 30, "shots": [
        _shot("s01", 40, {"kind": "bed", "at": 0, "hint": "sneaky: @sfx/song"}),
        _shot("s02", 40), _shot("s03", 40),
        _shot("s04", 60, {"kind": "bed", "at": 0, "hint": "@sfx/sting into @sfx/riser"}),
        _shot("s05", 30, {"kind": "bed", "at": 0, "hint": "@sfx/song again"}),
        _shot("s06", 70), _shot("s07", 70),
    ]}
    beds = [(c["shot"], c["at"], c["ref"], c["src_start"], c.get("dur"), c.get("until"))
            for c in sound.draft(ep, lib)["cues"]]
    assert beds == [
        ("s01", 0, "@sfx/song", 0.0, None, {"shot": "s04", "at": 0}),
        ("s04", 0, "@sfx/sting", 0.0, 1.0, None),
        ("s04", 30, "@sfx/riser", 0.0, None, {"shot": "s05", "at": 0}),
        ("s05", 0, "@sfx/song", 4.0, None, "end"),
    ]
    assert [round(c["dur"], 3) for c in sound.placed(sound.draft(ep, lib), ep)] == [4.0, 1.0, 1.0, 5.667]
    first = sound.draft(ep, lib)["cues"][0]
    assert (first["gain_db"], first["fade_in"], first["fade_out"]) == (-4.0, 0.02, 0.02)


def _bed_ends(sheet, ep):
    return [(c["at"], c["at"] + round(c["dur"] * ep["fps"])) for c in sound.placed(sheet, ep) if c["kind"] == "bed"]


@pytest.mark.parametrize("delta", [-6, 6])
def test_a_retime_inside_a_bed_span_moves_the_bed_end_with_its_boundary(delta):
    lib = FakeLibrary(_asset("a", 30.0, i=-24.0, tp=-10.0), _asset("b", 30.0, i=-24.0, tp=-10.0))
    ep = {"fps": 30, "shots": [_shot("s01", 40, {"kind": "bed", "at": 9, "hint": "@sfx/a"}), _shot("s02", 40),
                               _shot("s03", 40, {"kind": "bed", "at": 0, "hint": "@sfx/b"})]}
    sheet = sound.draft(ep, lib)
    retimed = {"fps": 30, "shots": [_shot("s01", 40), _shot("s02", 40 + delta), _shot("s03", 40)]}
    assert _bed_ends(sheet, retimed) == [(9, 80 + delta), (80 + delta, 120 + delta)]


def test_a_bed_without_an_anchor_whose_end_drifted_off_its_boundary_is_refused(tmp_path):
    lib = _hit_lib(tmp_path)
    ep = {"fps": 30, "shots": [_shot("s01", 30), _shot("s02", 30), _shot("s03", 30)]}
    lib.by_ref["@sfx/hit"].duration_s = 10.0
    sheet = _sheet(_cue("@sfx/hit", 0, kind="bed", dur=2.0), _cue("@sfx/hit", 9, "s02", kind="bed", dur=1.0333))
    assert sound.check(sheet, ep, lib) == [
        "cues[0] @sfx/hit s01+0: this bed ends at frame 60, past the next bed at frame 39; anchor its end with "
        "until, or shorten it",
        "cues[1] @sfx/hit s02+9: this bed ends at frame 70, in a later shot and short of the episode end at frame "
        "90; anchor its end with until where it should stop"]


def test_upgrade_anchors_a_bed_that_ends_on_the_next_bed_in_a_later_shot_and_keeps_hand_trims(tmp_path):
    ep = {"fps": 30, "shots": [_shot("s01", 30), _shot("s02", 30), _shot("s03", 30)]}
    sheet = _sheet(_cue("@sfx/a", 9, kind="bed", dur=1.7), _cue("@sfx/b", 0, "s03", kind="bed", dur=0.5),
                   _cue("@sfx/c", 15, "s03", kind="bed", dur=0.5))
    up = sound.upgrade(sheet, ep)
    assert [(c["shot"], c["at"], c.get("dur"), c.get("until")) for c in up["cues"]] == [
        ("s01", 9, None, {"shot": "s03", "at": 0}), ("s03", 0, 0.5, None), ("s03", 15, None, "end")]
    assert sound.upgrade(up, ep) == up


@needs_ffmpeg
def test_a_bed_that_continues_through_a_shot_cut_has_no_dip_at_the_cut(tmp_path):
    import numpy as np

    tone = _tone(tmp_path / "tone.wav", "sine=f=200:d=14,volume=-12dB")
    lib = FakeLibrary(SimpleNamespace(ref="@sfx/tone", path=tone, duration_s=14.0, loudness=None))
    ep = {"fps": 30, "shots": [_shot("s01", 90, {"kind": "bed", "at": 0, "hint": "@sfx/tone"}), _shot("s02", 90),
                               _shot("s03", 90), _shot("s04", 90)]}
    sheet = sound.draft(ep, lib)
    assert len(sheet["cues"]) == 1
    sound.mix(sheet, lib, tmp_path / "mix.wav", ep)
    with wave.open(str(tmp_path / "mix.wav")) as w:
        x = np.frombuffer(w.readframes(w.getnframes()), np.int16).reshape(-1, 2)[:, 0].astype(float)
    rms = [np.sqrt((x[c * 1600 - 480 + k * 240: c * 1600 - 480 + (k + 1) * 240] ** 2).mean())
           for c in (90, 180, 270) for k in range(4)]
    assert min(rms) > 0.9 * max(rms)


@needs_ffmpeg
def test_the_gain_boost_of_a_quiet_window_stops_at_12_db(tmp_path):
    quiet = _tone(tmp_path / "quiet.wav", "aevalsrc=0.003*sin(2*PI*1000*t):d=4")
    lib = FakeLibrary(SimpleNamespace(ref="@sfx/quiet", path=quiet, duration_s=4.0, loudness=None))
    ep = {"fps": 30, "shots": [_shot("s01", 60, {"kind": "bed", "at": 0, "hint": "@sfx/quiet"})]}
    assert sound.draft(ep, lib)["cues"][0]["gain_db"] == 12.0


def test_a_song_with_less_than_a_second_left_starts_again_at_its_onset():
    lib = FakeLibrary(_asset("song", 2.3, i=-24.0, tp=-10.0), _asset("other", 5.0, i=-24.0, tp=-10.0))
    ep = {"fps": 30, "shots": [_shot("s01", 60, {"kind": "bed", "at": 0, "hint": "@sfx/song"}),
                               _shot("s02", 30, {"kind": "bed", "at": 0, "hint": "@sfx/other"}),
                               _shot("s03", 30, {"kind": "bed", "at": 0, "hint": "@sfx/song"})]}
    assert [(c["shot"], c["src_start"]) for c in sound.draft(ep, lib)["cues"]] == [
        ("s01", 0.0), ("s02", 0.0), ("s03", 0.0)]


def test_cli_cues_upgrade_without_a_sheet_says_so(tmp_path, capsys):
    from cf.rbx import __main__ as cli

    video, _ = _video(tmp_path)
    assert cli.main(["cues", str(video), "--upgrade"]) == 1
    assert capsys.readouterr().out.strip() == (f"{video / 'sound.json'} does not exist; draft it with "
                                               f"`python -m cf.rbx cues <video>`")


def test_gaps_report_the_longest_stretch_without_a_hit_and_without_a_bed_change_up_to_the_end():
    ep = {"fps": 30, "shots": [_shot("s01", 100), _shot("s02", 200)]}
    bed = {"ref": "@sfx/a", "kind": "bed", "src_start": 0.0, "dur": 1.0}
    sheet = {"schema": sound.SCHEMA, "fps": 30, "cues": [
        {**bed, "shot": "s01", "at": 0}, {"kind": "hit", "shot": "s01", "at": 0},
        {"kind": "interjection", "shot": "s01", "at": 30}, {"kind": "stinger", "shot": "s01", "at": 90},
        {**bed, "shot": "s02", "at": 0}, {**bed, "ref": "@sfx/b", "shot": "s02", "at": 160},
        {**bed, "ref": "@sfx/b", "shot": "s02", "at": 190, "src_start": 1.0}]}
    assert sound.gaps(sheet, ep) == {
        "hit": {"max_s": 7.0, "from": 90, "to": 300},
        "bed": {"max_s": 5.333, "from": 100, "to": 260},
    }


@needs_ffmpeg
def test_mix_is_exactly_the_episode_long_at_minus_14_lufs_under_minus_1_5_dbtp(tmp_path):
    song = _tone(tmp_path / "pack" / "sfx" / "song.wav", "sine=f=220:d=8,volume=-12dB")
    hit = _tone(tmp_path / "pack" / "sfx" / "hit.wav", "anoisesrc=d=0.3:a=0.9")
    lib = FakeLibrary(
        SimpleNamespace(ref="@sfx/song", path=song, duration_s=8.0, loudness={"i": -15.0, "tp": -9.0}),
        SimpleNamespace(ref="@sfx/hit", path=hit, duration_s=0.3, loudness=None))
    beds = [(0, 1.0, 3.0, -6.0), (90, 0.0, 4.0, -14.0), (210, 2.0, 3.0, -4.0), (300, 0.0, 1.9, -12.0)]
    episode = {"fps": 30, "shots": [_shot("s01", 357)]}
    sheet = {"schema": sound.SCHEMA, "fps": 30, "cues": [
        *({"ref": "@sfx/song", "kind": "bed", "shot": "s01", "at": at, "src_start": src, "dur": dur, "gain_db": g,
           "fade_in": 0.02, "fade_out": 0.02} for at, src, dur, g in beds),
        *({"ref": "@sfx/hit", "kind": "hit", "shot": "s01", "at": at, "src_start": 0.0, "dur": 0.3, "gain_db": 0.0,
           "fade_in": 0.0, "fade_out": 0.0} for at in range(10, 357, 40))]}
    out = tmp_path / "audio" / "mix.wav"
    report = sound.mix(sheet, lib, out, episode)
    with wave.open(str(out)) as w:
        assert (w.getframerate(), w.getnchannels(), w.getnframes()) == (48000, 2, 357 * 1600)
    measured = render_check.measure_loudness(out, -14.0, -1.5)
    assert abs(measured["input_i"] + 14.0) <= 0.5
    assert measured["input_tp"] <= -1.4
    assert report["loudness"]["i"] == pytest.approx(measured["input_i"], abs=0.05)
    assert report["rounds"][0]["normalization_type"] == "linear"


@needs_ffmpeg
def test_a_source_without_library_loudness_is_measured(tmp_path):
    tone = _tone(tmp_path / "tone.wav", "aevalsrc=0.1*sin(2*PI*1000*t):d=2")
    lib = FakeLibrary(SimpleNamespace(ref="@sfx/tone", path=tone, duration_s=2.0, loudness=None))
    ep = {"fps": 30, "shots": [_shot("s01", 60, {"kind": "hit", "at": 0, "hint": "@sfx/tone"})]}
    assert sound.draft(ep, lib)["cues"][0]["gain_db"] == pytest.approx(-16.0 + 23.0, abs=0.2)


def _video(tmp_path):
    import json

    from library_fixture import make_library

    _, root, db = make_library(tmp_path)
    _tone(tmp_path / "pack" / "sfx" / "boom.mp3", "anoisesrc=d=0.4:a=0.8")
    _tone(tmp_path / "pack" / "music" / "pixabay.mp3", "sine=f=330:d=10")
    meta = tmp_path / "pack" / "_meta" / "sfx" / "boom.mp3.json"
    meta.parent.mkdir(parents=True)
    meta.write_text(json.dumps({"title": "Boom!", "page_url": "https://example.test/boom/", "licence": "unknown"}))
    video = tmp_path / "videos" / "ep"
    video.mkdir(parents=True)
    (video / "episode.json").write_text(json.dumps({"fps": 30, "shots": [
        _shot("s01", 45, {"kind": "bed", "at": 0, "hint": "@music/pixabay"},
              {"kind": "hit", "at": 0, "hint": "@sfx/boom"}, {"kind": "hit", "at": 30, "hint": "@sfx/boom"}),
        _shot("s02", 45, {"kind": "sfx", "at": 10, "hint": "door creak"},
              {"kind": "hit", "at": 20, "hint": "@sfx/boom"}),
    ]}))
    (video / "assets.json").write_text(json.dumps({"video": "ep", "models": [{"title": "m"}], "sounds": []}))
    return video, ["--shared-root", str(root), "--db", str(db)]


@needs_ffmpeg
def test_cli_mix_drafts_the_cue_sheet_mixes_it_and_credits_every_used_sound(tmp_path, capsys):
    import json

    from cf.rbx import __main__ as cli

    video, lib_args = _video(tmp_path)
    assert cli.main(["mix", str(video), *lib_args]) == 0
    sheet = json.loads((video / "sound.json").read_text())
    assert sheet["schema"] == "cf-rbx-sound/2" and len(sheet["cues"]) == 4
    with wave.open(str(video / "audio" / "mix.wav")) as w:
        assert w.getnframes() == 90 * 1600
    credits = json.loads((video / "assets.json").read_text())
    assert credits["models"] == [{"title": "m"}]
    assert credits["sounds"] == [
        {"title": "pixabay", "ref": "@music/pixabay", "pack": "fixture", "file": "music/pixabay.mp3",
         "page_url": None, "licence": "free", "used_as": ["bed"]},
        {"title": "Boom!", "ref": "@sfx/boom", "pack": "fixture", "file": "sfx/boom.mp3",
         "page_url": "https://example.test/boom/", "licence": "unknown", "used_as": ["hit"]},
    ]
    out = capsys.readouterr().out
    assert "largest hit gap: 1.167 s (frames 30-65)" in out
    assert "unplaced: s02+10 sfx: door creak" in out


def test_cli_cues_keeps_an_existing_cue_sheet_unless_forced(tmp_path):
    from cf.rbx import __main__ as cli

    video, lib_args = _video(tmp_path)
    (video / "sound.json").write_text("{}")
    assert cli.main(["cues", str(video), *lib_args]) == 1
    assert (video / "sound.json").read_text() == "{}"
    assert cli.main(["cues", str(video), "--force", *lib_args]) == 0
    assert "cf-rbx-sound/2" in (video / "sound.json").read_text()


@needs_ffmpeg
def test_cues_skip_the_leading_silence_of_their_source(tmp_path):
    late = _tone(tmp_path / "late.wav", "aevalsrc=if(gte(t\\,0.5)\\,0.5*sin(2*PI*440*t)\\,0):d=1.5")
    song = _tone(tmp_path / "song.wav", "aevalsrc=if(gte(t\\,0.3)\\,0.2*sin(2*PI*220*t)\\,0):d=9")
    lib = FakeLibrary(SimpleNamespace(ref="@sfx/late", path=late, duration_s=1.5, loudness={"i": -16.0, "tp": -6.0}),
                      SimpleNamespace(ref="@sfx/song", path=song, duration_s=9.0, loudness={"i": -24.0, "tp": -14.0}))
    ep = {"fps": 30, "shots": [_shot("s01", 60, {"kind": "bed", "at": 0, "hint": "@sfx/song"},
                                     {"kind": "hit", "at": 10, "hint": "@sfx/late"})]}
    bed, hit = sound.placed(sound.draft(ep, lib), ep)
    assert hit["src_start"] == pytest.approx(0.5, abs=0.02)
    assert hit["dur"] == pytest.approx(1.0, abs=0.02)
    assert bed["src_start"] == pytest.approx(0.3, abs=0.02)
    assert bed["dur"] == 2.0


def test_a_bed_source_that_runs_out_just_before_its_span_ends_does_not_restart_for_a_few_frames():
    lib = FakeLibrary(_asset("song", 1.0, i=-24.0, tp=-10.0))
    ep = {"fps": 30, "shots": [_shot("s01", 33, {"kind": "bed", "at": 0, "hint": "@sfx/song"})]}
    assert [(c["at"], c["dur"]) for c in sound.draft(ep, lib)["cues"]] == [(0, 1.0)]


def _sheet(*cues):
    return {"schema": sound.SCHEMA, "fps": 30, "cues": list(cues), "unplaced": []}


def _cue(ref, at, shot="s01", **kw):
    return {"ref": ref, "kind": "hit", "shot": shot, "at": at, "src_start": 0.0, "dur": 0.3, "gain_db": 0.0,
            "fade_in": 0.0, "fade_out": 0.0, **kw}


def _hit_lib(tmp_path):
    hit = tmp_path / "hit.wav"
    hit.write_bytes(b"wav")
    return FakeLibrary(SimpleNamespace(ref="@sfx/hit", path=hit, duration_s=0.3, loudness=None))


def test_a_retimed_episode_moves_every_cue_with_its_shot_and_keeps_the_hand_edits(tmp_path):
    lib = _hit_lib(tmp_path)
    sheet = _sheet(_cue("@sfx/hit", 10, "s01", gain_db=-3.0), _cue("@sfx/hit", 5, "s02"))
    retimed = {"fps": 30, "shots": [_shot("s01", 60), _shot("s02", 45)]}
    assert sound.check(sheet, retimed, lib) == []
    assert [(c["at"], c["gain_db"]) for c in sound.placed(sheet, retimed)] == [(10, -3.0), (65, 0.0)]


def test_only_the_cues_that_no_longer_fit_their_shot_are_refused(tmp_path):
    lib = _hit_lib(tmp_path)
    sheet = _sheet(_cue("@sfx/hit", 10, "s01"), _cue("@sfx/hit", 40, "s01"), _cue("@sfx/hit", 5, "s09"))
    shorter = {"fps": 30, "shots": [_shot("s01", 30), _shot("s02", 45)]}
    assert sound.check(sheet, shorter, lib) == [
        "cues[1] @sfx/hit s01+40: s01 is 30 frames now; move the cue into it or drop it",
        "cues[2] @sfx/hit s09+5: the episode has no shot s09; move the cue to a shot or drop it"]
    assert sound.check({**sheet, "fps": 60}, shorter, lib) == [
        "sound.json: the sheet is at 60 fps and the episode at 30; draft it again with "
        "`python -m cf.rbx cues <video> --force`"]
    with pytest.raises(sound.SheetError, match="s01 is 30 frames now"):
        sound.mix(sheet, lib, tmp_path / "mix.wav", shorter)
    assert not (tmp_path / "mix.wav").exists()


def test_a_v1_sheet_with_absolute_frames_upgrades_against_the_episode_it_was_drafted_for():
    ep = {"fps": 30, "shots": [_shot("s01", 45), _shot("s02", 45)]}
    v1 = {"schema": "cf-rbx-sound/1", "fps": 30, "frames": 90, "cuts": [0, 45], "notes": "hand",
          "cues": [{**_cue("@sfx/hit", 10, "s01"), "gain_db": -3.0}, _cue("@sfx/hit", 50, "s02")],
          "unplaced": [{"shot": "s02", "at": 55, "kind": "sfx", "hint": "door"}]}
    up = sound.upgrade(v1, ep)
    assert up["schema"] == "cf-rbx-sound/2" and up["notes"] == "hand" and "frames" not in up and "cuts" not in up
    assert [(c["shot"], c["at"], c["gain_db"]) for c in up["cues"]] == [("s01", 10, -3.0), ("s02", 5, 0.0)]
    assert up["unplaced"] == [{"shot": "s02", "at": 10, "kind": "sfx", "hint": "door"}]
    retimed = {"fps": 30, "shots": [_shot("s01", 60), _shot("s02", 45)]}
    with pytest.raises(sound.SheetError, match="the episode was retimed after this cf-rbx-sound/1 sheet"):
        sound.upgrade(v1, retimed)


@needs_ffmpeg
@pytest.mark.parametrize(("cues", "message"), [
    ([], "no cues"),
    ([_cue("@sfx/hush", 10)], "the mix is silent"),
])
def test_a_sheet_that_would_mix_to_silence_is_refused_before_any_gain(tmp_path, cues, message):
    hush = _tone(tmp_path / "hush.wav", "anullsrc=d=1")
    lib = FakeLibrary(SimpleNamespace(ref="@sfx/hush", path=hush, duration_s=1.0, loudness=None))
    ep = {"fps": 30, "shots": [_shot("s01", 300)]}
    with pytest.raises(sound.SheetError, match=message):
        sound.mix(_sheet(*cues), lib, tmp_path / "mix.wav", ep)
    assert not (tmp_path / "mix.wav").exists()


@pytest.mark.parametrize(("cue", "message"), [
    (_cue("@sfx/nope", 5), "cues[1] @sfx/nope s01+5: not in the Library"),
    (_cue("@sfx/gone", 5), "cues[1] @sfx/gone s01+5: its file is missing: /pack/sfx/gone.wav"),
    (_cue("@sfx/hit", -5), "cues[1] @sfx/hit s01+-5: at must be a whole frame >= 0"),
    (_cue("@sfx/hit", 5, fade_out=0.4),
     "cues[1] @sfx/hit s01+5: fade_in + fade_out (0.4 s) is longer than dur (0.3 s)"),
    (_cue("@sfx/hit", 5, fade_out=-0.1), "cues[1] @sfx/hit s01+5: fade_out must be a number >= 0"),
    (_cue("@sfx/hit", 5, dur=0.0), "cues[1] @sfx/hit s01+5: dur must be > 0"),
    (_cue("@sfx/hit", 5, src_start=0.2),
     "cues[1] @sfx/hit s01+5: plays past the end of its source (0.2 + 0.3 s > 0.3 s)"),
    (_cue("@sfx/hit", 5, gain_db="loud"), "cues[1] @sfx/hit s01+5: gain_db must be a number"),
])
def test_a_hand_edit_error_is_one_line_that_names_the_cue(tmp_path, cue, message):
    lib = _hit_lib(tmp_path)
    lib.by_ref["@sfx/gone"] = SimpleNamespace(ref="@sfx/gone", path=Path("/pack/sfx/gone.wav"), duration_s=1.0,
                                              loudness=None)
    ep = {"fps": 30, "shots": [_shot("s01", 300)]}
    assert sound.check(_sheet(_cue("@sfx/hit", 0), cue), ep, lib) == [message]


def test_cli_mix_prints_the_sheet_problems_and_writes_nothing(tmp_path, capsys):
    import json

    from cf.rbx import __main__ as cli

    video, lib_args = _video(tmp_path)
    assert cli.main(["cues", str(video), *lib_args]) == 0
    sheet = json.loads((video / "sound.json").read_text())
    sheet["cues"][1]["fade_out"] = 9.0
    (video / "sound.json").write_text(json.dumps(sheet))
    capsys.readouterr()
    assert cli.main(["mix", str(video), *lib_args]) == 1
    assert capsys.readouterr().out.startswith("cues[1] @sfx/boom s01+0: fade_in + fade_out (9 s) is longer than dur")
    assert not (video / "audio" / "mix.wav").exists()


@needs_ffmpeg
def test_a_cue_running_past_the_episode_end_fades_out_on_the_last_sample(tmp_path):
    import numpy as np

    tone = _tone(tmp_path / "tone.wav", "aevalsrc=0.3*sin(2*PI*300*t):d=12")
    lib = FakeLibrary(SimpleNamespace(ref="@sfx/tone", path=tone, duration_s=12.0, loudness=None))
    ep = {"fps": 30, "shots": [_shot("s01", 150), _shot("s02", 150)]}
    cues = [_cue("@sfx/tone", 0, kind="bed", dur=4.0, gain_db=-6.0), _cue("@sfx/tone", 120, kind="bed", dur=4.0),
            _cue("@sfx/tone", 90, "s02", kind="bed", src_start=4.0, dur=8.0, fade_in=0.5)]
    sound.mix(_sheet(*cues), lib, tmp_path / "mix.wav", ep)
    with wave.open(str(tmp_path / "mix.wav")) as w:
        x = np.frombuffer(w.readframes(w.getnframes()), np.int16).reshape(-1, 2)[:, 0].astype(float)
    assert len(x) == 300 * 1600
    peak = np.abs(x[-4800:]).max()
    assert np.abs(x[-48:]).max() < 0.05 * peak
    assert np.abs(x[-1920:-1440]).max() > 0.5 * peak


def test_a_bed_source_a_few_frames_short_of_its_chunk_starts_earlier_to_cover_it():
    lib = FakeLibrary(_asset("song", 2.0, i=-24.0, tp=-10.0), _asset("other", 5.0, i=-24.0, tp=-10.0))
    ep = {"fps": 30, "shots": [_shot("s01", 30, {"kind": "bed", "at": 0, "hint": "@sfx/song"}),
                               _shot("s02", 30, {"kind": "bed", "at": 0, "hint": "@sfx/other"}),
                               _shot("s03", 33, {"kind": "bed", "at": 0, "hint": "@sfx/song"})]}
    beds = [(c["ref"], c["src_start"], round(c["dur"], 3)) for c in sound.placed(sound.draft(ep, lib), ep)]
    assert beds == [("@sfx/song", 0.0, 1.0), ("@sfx/other", 0.0, 1.0), ("@sfx/song", 0.9, 1.1)]


@pytest.mark.parametrize(("cue", "message"), [
    ({"ref": "@sfx/hit", "shot": "s01", "at": 5},
     "cues[1] @sfx/hit s01+5: kind missing (ref, kind, shot, at are required)"),
    ({"ref": "@sfx/hit", "kind": "hit", "at": 5},
     "cues[1] @sfx/hit None+5: shot missing (ref, kind, shot, at are required)"),
    ({**_cue("@sfx/hit", 5), "kind": "boom"},
     "cues[1] @sfx/hit s01+5: kind 'boom' is not one of bed, hit, interjection, stinger, sfx"),
])
def test_a_cue_without_a_required_field_is_one_line(tmp_path, cue, message):
    ep = {"fps": 30, "shots": [_shot("s01", 300)]}
    assert sound.check(_sheet(_cue("@sfx/hit", 0), cue), ep, _hit_lib(tmp_path)) == [message]


@needs_ffmpeg
def test_a_hand_added_cue_needs_only_ref_kind_shot_and_at(tmp_path):
    hit = _tone(tmp_path / "hit.wav", "anoisesrc=d=0.5:a=0.5")
    lib = FakeLibrary(SimpleNamespace(ref="@sfx/hit", path=hit, duration_s=0.5, loudness=None))
    ep = {"fps": 30, "shots": [_shot("s01", 90), _shot("s02", 90)]}
    sheet = _sheet(*({"ref": "@sfx/hit", "kind": "hit", "shot": s, "at": at} for s in ("s01", "s02") for at in (0, 40)))
    assert sound.check(sheet, ep, lib) == []
    assert [(c["at"], c["src_start"], c["dur"], c["gain_db"]) for c in sound.placed(sheet, ep, lib)][1:3] == [
        (40, 0.0, 0.5, 0.0), (90, 0.0, 0.5, 0.0)]
    sound.mix(sheet, lib, tmp_path / "mix.wav", ep)
    with wave.open(str(tmp_path / "mix.wav")) as w:
        assert w.getnframes() == 180 * 1600


def test_cli_cues_upgrade_rewrites_a_v1_sheet_with_its_hand_edits(tmp_path):
    import json

    from cf.rbx import __main__ as cli

    video, _ = _video(tmp_path)
    v1 = {"schema": "cf-rbx-sound/1", "fps": 30, "frames": 90, "cuts": [0, 45], "notes": "hand",
          "cues": [_cue("@sfx/boom", 65, "s02", gain_db=-2.5)], "unplaced": []}
    (video / "sound.json").write_text(json.dumps(v1))
    assert cli.main(["cues", str(video), "--upgrade"]) == 0
    up = json.loads((video / "sound.json").read_text())
    assert (up["schema"], up["notes"], up["cues"][0]["at"], up["cues"][0]["gain_db"]) == (
        "cf-rbx-sound/2", "hand", 20, -2.5)


def test_cli_mix_warns_when_loudnorm_does_not_converge(tmp_path, capsys, monkeypatch):
    from cf.rbx import __main__ as cli

    video, lib_args = _video(tmp_path)
    report = {"loudness": {"i": -15.2, "tp": -1.8, "lra": 3.0}, "samples": 90 * 1600, "converged": False,
              "rounds": [{"normalization_type": "dynamic"}, {"normalization_type": "dynamic"}]}
    monkeypatch.setattr(sound, "mix", lambda *a, **k: report)
    assert cli.main(["mix", str(video), *lib_args]) == 0
    out = capsys.readouterr().out
    assert ("- WARN loudness -15.2 LUFS / -1.8 dBTP is not within 0.5 LU of -14 LUFS under -1.5 dBTP after 2 "
            "loudnorm rounds") in out


@needs_ffmpeg
def test_gain_comes_from_the_window_that_plays_not_the_whole_file(tmp_path):
    song = _tone(tmp_path / "song.wav", "aevalsrc=if(lt(t\\,3)\\,0.05\\,0.3)*sin(2*PI*1000*t):d=10")
    whole = render_check.measure_loudness(song)
    lib = FakeLibrary(
        SimpleNamespace(ref="@sfx/song", path=song, duration_s=10.0,
                        loudness={"i": whole["input_i"], "tp": whole["input_tp"]}),
        _asset("pop", 0.3, i=-20.0, tp=-6.0))
    ep = {"fps": 30, "shots": [_shot("s01", 60, {"kind": "bed", "at": 0, "hint": "@sfx/song"},
                                     {"kind": "hit", "at": 10, "hint": "@sfx/pop"})]}
    bed, pop = sound.placed(sound.draft(ep, lib), ep)
    assert whole["input_i"] > -15.0
    assert (bed["src_start"], bed["dur"]) == (0.0, 2.0)
    assert bed["gain_db"] == pytest.approx(-24.0 + 29.03, abs=0.3)
    assert pop["gain_db"] == 4.0


@needs_ffmpeg
def test_a_covering_bed_never_starts_inside_its_source_leading_silence(tmp_path):
    lead = _tone(tmp_path / "lead.wav", "aevalsrc=if(gte(t\\,0.3)\\,0.3*sin(2*PI*220*t)\\,0):d=2")
    lib = FakeLibrary(SimpleNamespace(ref="@sfx/lead", path=lead, duration_s=2.0, loudness={"i": -20.0, "tp": -10.0}))
    ep = {"fps": 30, "shots": [_shot("s01", 57, {"kind": "bed", "at": 0, "hint": "@sfx/lead"})]}
    (bed,) = sound.placed(sound.draft(ep, lib), ep)
    assert bed["src_start"] == pytest.approx(0.3, abs=0.02)
    assert bed["dur"] == pytest.approx(1.7, abs=0.04)


def test_credits_prefer_the_library_rights_and_read_a_nested_sidecar(tmp_path):
    import json

    meta = tmp_path / "pack" / "_meta" / "music"
    meta.mkdir(parents=True)
    (meta / "theme.wav.json").write_text(json.dumps({"kind": "music", "sidecar": {
        "id": "theme-t1", "title": "Theme", "licence": "ElevenLabs paid plan"}}))
    (meta / "meme.wav.json").write_text(json.dumps({"title": "Meme", "page_url": "https://example.test/m/",
                                                    "licence": "unknown"}))

    def asset(name, rights):
        return SimpleNamespace(ref=f"@music/{name}", name=name, pack="p", root=tmp_path / "pack",
                               primary={"path": f"music/{name}.wav"}, rights=rights)

    lib = FakeLibrary(asset("theme", "unknown"), asset("meme", "own"), asset("bare", "unknown"))
    ep = {"fps": 30, "shots": [_shot("s01", 90)]}
    sheet = _sheet(*(_cue(f"@music/{n}", at, kind="bed") for n, at in (("theme", 0), ("meme", 30), ("bare", 60))))
    assert [(c["title"], c["page_url"], c["licence"]) for c in sound.credits(sheet, lib, ep)] == [
        ("Theme", None, "ElevenLabs paid plan"), ("Meme", "https://example.test/m/", "own"), ("bare", None, "unknown")]


@needs_ffmpeg
def test_a_tiny_hand_edited_offset_still_mixes(tmp_path):
    hit = _tone(tmp_path / "hit.wav", "anoisesrc=d=0.5:a=0.5")
    lib = FakeLibrary(SimpleNamespace(ref="@sfx/hit", path=hit, duration_s=0.5, loudness=None))
    ep = {"fps": 30, "shots": [_shot("s01", 60)]}
    sheet = _sheet(_cue("@sfx/hit", 0, src_start=0.00001), _cue("@sfx/hit", 30, fade_out=0.00002))
    sound.mix(sheet, lib, tmp_path / "mix.wav", ep)
    with wave.open(str(tmp_path / "mix.wav")) as w:
        assert w.getnframes() == 60 * 1600


def test_upgrade_anchors_a_bed_that_ends_on_a_later_cut_short_of_the_next_bed():
    ep = {"fps": 30, "shots": [_shot("s01", 30), _shot("s02", 30), _shot("s03", 30)]}
    sheet = _sheet(_cue("@sfx/a", 9, kind="bed", dur=0.7), _cue("@sfx/b", 9, "s02", kind="bed", dur=0.2))
    assert [(c.get("dur"), c.get("until")) for c in sound.upgrade(sheet, ep)["cues"]] == [
        (None, {"shot": "s02", "at": 0}), (0.2, None)]


def test_a_bed_that_stops_because_its_source_ran_out_is_not_refused(tmp_path):
    lib = _hit_lib(tmp_path)
    lib.by_ref["@sfx/hit"].duration_s = 2.0
    ep = {"fps": 30, "shots": [_shot("s01", 30), _shot("s02", 32), _shot("s03", 30)]}
    sheet = _sheet(_cue("@sfx/hit", 0, kind="bed", src_start=0.1, dur=1.9),
                   _cue("@sfx/hit", 0, "s03", kind="bed", dur=1.0))
    assert sound.check(sheet, ep, lib) == []


def _retimed(ep, sid, delta):
    return {**ep, "shots": [{**s, "frames": s["frames"] + (delta if s["id"] == sid else 0)} for s in ep["shots"]]}


@pytest.mark.parametrize("delta", [-1, 1, 6, 15])
def test_a_bed_drafted_to_the_episode_end_follows_the_end_through_a_retime_of_the_last_shot(tmp_path, delta):
    lib = _hit_lib(tmp_path)
    lib.by_ref["@sfx/hit"].duration_s = 20.0
    lib.by_ref["@sfx/hit"].loudness = {"i": -24.0, "tp": -10.0}
    ep = {"fps": 30, "shots": [_shot("s01", 60, {"kind": "bed", "at": 0, "hint": "@sfx/hit"}), _shot("s02", 60)]}
    sheet = sound.draft(ep, lib)
    assert sheet["cues"][0]["until"] == "end"
    retimed = _retimed(ep, "s02", delta)
    assert sound.check(sheet, retimed, lib) == []
    assert _bed_ends(sheet, retimed) == [(0, 120 + delta)]


def test_upgrade_turns_an_anchor_at_the_last_shot_end_into_the_episode_end():
    ep = {"fps": 30, "shots": [_shot("s01", 30), _shot("s02", 30)]}
    sheet = _sheet({**_cue("@sfx/a", 0, kind="bed"), "until": {"shot": "s02", "at": 30}})
    del sheet["cues"][0]["dur"]
    assert sound.upgrade(sheet, ep)["cues"][0]["until"] == "end"


def _ran_out_sheet(tmp_path, **flags):
    lib = _hit_lib(tmp_path)
    lib.by_ref["@sfx/hit"].duration_s = 2.0
    ep = {"fps": 30, "shots": [_shot("s01", 30), _shot("s02", 32), _shot("s03", 30)]}
    sheet = _sheet(_cue("@sfx/hit", 0, kind="bed", src_start=0.1, dur=1.9),
                   {**_cue("@sfx/hit", 0, "s03", kind="bed", **flags), "until": "end"})
    del sheet["cues"][1]["dur"]
    return lib, ep, sheet


def test_a_silence_in_the_bed_longer_than_a_quarter_second_is_refused_unless_marked(tmp_path):
    lib, ep, sheet = _ran_out_sheet(tmp_path)
    assert sound.check(sheet, ep, lib) == []
    longer = _retimed(ep, "s02", 9)
    assert sound.check(sheet, longer, lib) == [
        "cues[0] @sfx/hit s01+0: the bed is silent for 0.47 s after it (frames 57-71); extend a bed over it, or "
        "mark it intentional with silence_before on the bed after it"]
    lib, ep, marked = _ran_out_sheet(tmp_path, silence_before=True)
    assert sound.check(marked, longer, lib) == []


def test_a_silence_after_a_last_bed_that_ran_out_is_refused_unless_marked(tmp_path):
    lib = _hit_lib(tmp_path)
    lib.by_ref["@sfx/hit"].duration_s = 1.5
    ep = {"fps": 30, "shots": [_shot("s01", 30), _shot("s02", 30)]}
    sheet = _sheet(_cue("@sfx/hit", 0, kind="bed", dur=1.5))
    assert sound.check(sheet, ep, lib) == [
        "cues[0] @sfx/hit s01+0: the bed is silent for 0.50 s after it (frames 45-60); extend a bed over it, or "
        "mark it intentional with silence_after on this bed"]
    sheet["cues"][0]["silence_after"] = True
    assert sound.check(sheet, ep, lib) == []


def _loop(sheet):
    return {**sheet, "loop": True}


def _long_lib(tmp_path, duration_s=20.0):
    lib = _hit_lib(tmp_path)
    lib.by_ref["@sfx/hit"].duration_s = duration_s
    return lib


def test_in_a_loop_a_bed_whose_until_comes_before_its_start_plays_through_the_end_and_on_from_frame_0(tmp_path):
    lib = _long_lib(tmp_path)
    ep = {"fps": 30, "shots": [_shot("s01", 30), _shot("s02", 60)]}
    wrapped = {**_cue("@sfx/hit", 0, "s02", kind="bed", silence_after=True), "until": {"shot": "s01", "at": 0}}
    del wrapped["dur"]
    sheet = _sheet(wrapped)
    assert sound.check(sheet, ep, lib) == [
        "cues[0] @sfx/hit s02+0: until s01+0 is not after the cue's start; set \"loop\": true to let it wrap"]
    assert sound.check(_loop(sheet), ep, lib) == []
    assert [(c["at"], c["dur"]) for c in sound.placed(_loop(sheet), ep, lib)] == [(30, 2.0)]
    wrapped["until"] = {"shot": "s01", "at": 15}
    assert [(c["at"], c["dur"]) for c in sound.placed(_loop(sheet), ep, lib)] == [(30, 2.5)]


def test_in_a_loop_a_bed_ending_where_it_starts_or_a_cue_longer_than_the_loop_is_refused(tmp_path):
    lib = _long_lib(tmp_path)
    ep = {"fps": 30, "shots": [_shot("s01", 30), _shot("s02", 60)]}
    same = {**_cue("@sfx/hit", 0, "s02", kind="bed"), "until": {"shot": "s02", "at": 0}}
    del same["dur"]
    assert sound.check(_loop(_sheet(same)), ep, lib) == [
        "cues[0] @sfx/hit s02+0: until s02+0 is the cue's own start"]
    assert sound.check(_loop(_sheet(_cue("@sfx/hit", 0, kind="bed", dur=3.5))), ep, lib) == [
        "cues[0] @sfx/hit s01+0: dur 3.5 s is longer than the loop (3 s); it would overlap itself"]
    assert sound.check({**_sheet(_cue("@sfx/hit", 0, kind="bed", dur=3.0)), "loop": "yes"}, ep, lib) == [
        "sound.json: loop must be true or false"]


def _seam_sheet(until_b, **a_flags):
    a = {**_cue("@sfx/hit", 5, kind="bed", **a_flags), "until": {"shot": "s02", "at": 0}}
    b = {**_cue("@sfx/hit", 0, "s02", kind="bed", src_start=2.0), "until": until_b}
    del a["dur"], b["dur"]
    return _sheet(a, b)


def test_in_a_loop_the_silence_on_both_sides_of_the_seam_counts_as_one_stretch(tmp_path):
    lib = _long_lib(tmp_path)
    ep = {"fps": 30, "shots": [_shot("s01", 30), _shot("s02", 60)]}
    sheet = _seam_sheet({"shot": "s02", "at": 55})
    assert sound.check(sheet, ep, lib) == []
    assert sound.check(_loop(sheet), ep, lib) == [
        "cues[1] @sfx/hit s02+0: the bed is silent for 0.33 s after it (frames 85-90 and 0-5, across the loop seam); "
        "extend a bed over it, or mark it intentional with silence_before on the bed after it"]
    assert sound.check(_loop(_seam_sheet({"shot": "s02", "at": 55}, silence_before=True)), ep, lib) == []
    assert sound.check(_loop(_seam_sheet({"shot": "s01", "at": 5})), ep, lib) == []


def test_in_a_loop_a_wrapped_bed_that_runs_past_the_first_bed_is_refused(tmp_path):
    lib = _long_lib(tmp_path)
    ep = {"fps": 30, "shots": [_shot("s01", 30), _shot("s02", 60)]}
    assert sound.check(_loop(_seam_sheet({"shot": "s01", "at": 10})), ep, lib) == [
        "cues[1] @sfx/hit s02+0: this bed ends at frame 10 after the loop seam, past the next bed at frame 5; "
        "move its until, or shorten it"]


def test_in_a_loop_gaps_are_measured_around_the_seam():
    ep = {"fps": 30, "shots": [_shot("s01", 100), _shot("s02", 200)]}
    bed = {"ref": "@sfx/a", "kind": "bed", "src_start": 0.0}
    hits = [{"kind": "hit", "shot": "s01", "at": 60}, {"kind": "hit", "shot": "s02", "at": 100}]
    wrapped = {**bed, "ref": "@sfx/b", "shot": "s02", "at": 100, "until": {"shot": "s01", "at": 80}}
    sheet = {"schema": sound.SCHEMA, "fps": 30, "cues": [*hits, {**bed, "shot": "s01", "at": 80, "dur": 4.0},
                                                        wrapped]}
    assert sound.gaps(sheet, ep) == {
        "hit": {"max_s": 4.667, "from": 60, "to": 200},
        "bed": {"max_s": 4.0, "from": 80, "to": 200},
    }
    assert sound.gaps({**sheet, "loop": True}, ep) == {
        "hit": {"max_s": 5.333, "from": 200, "to": 60},
        "bed": {"max_s": 6.0, "from": 200, "to": 80},
    }


def test_in_a_loop_a_bed_at_frame_0_that_goes_on_with_the_song_that_ends_the_loop_is_not_a_change():
    ep = {"fps": 30, "shots": [_shot("s01", 300)]}
    cues = [{"ref": "@sfx/a", "kind": "bed", "shot": "s01", "at": 0, "src_start": 3.3333, "dur": 3.3333},
            {"ref": "@sfx/b", "kind": "bed", "shot": "s01", "at": 100, "src_start": 0.0, "dur": 3.3333},
            {"ref": "@sfx/a", "kind": "bed", "shot": "s01", "at": 200, "src_start": 0.0, "dur": 3.3333}]
    sheet = {"schema": sound.SCHEMA, "fps": 30, "loop": True, "cues": cues}
    assert sound.gaps(sheet, ep)["bed"] == {"max_s": 6.667, "from": 200, "to": 100}
    cues[0]["src_start"] = 9.0
    assert sound.gaps(sheet, ep)["bed"] == {"max_s": 3.333, "from": 0, "to": 100}


def _samples(path):
    import numpy as np

    with wave.open(str(path)) as w:
        return np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").reshape(-1, 2)[:, 0].astype(float)


def _rms(x):
    import numpy as np

    return float(np.sqrt(np.mean(x ** 2)))


def _loop_lib(tmp_path):
    song = _tone(tmp_path / "song.wav", "aevalsrc=0.4*sin(2*PI*220*t)*(0.7+0.3*sin(2*PI*0.25*t)):d=8")
    hit = _tone(tmp_path / "hit.wav", "anoisesrc=d=0.3:a=0.9")
    return FakeLibrary(SimpleNamespace(ref="@sfx/song", path=song, duration_s=8.0, loudness={"i": -16.0, "tp": -8.0}),
                       SimpleNamespace(ref="@sfx/hit", path=hit, duration_s=0.3, loudness=None))


LOOP_EP = {"fps": 30, "shots": [_shot("s01", 90), _shot("s02", 90)]}


def _bed_cue(at, shot, until, **kw):
    return {"ref": "@sfx/song", "kind": "bed", "shot": shot, "at": at, "src_start": 0.0, "gain_db": 0.0,
            "fade_in": 0.0, "fade_out": 0.0, "until": until, **kw}


@needs_ffmpeg
def test_a_loop_mix_runs_a_wrapped_bed_on_across_the_seam_with_no_end_fade(tmp_path):
    lib = _loop_lib(tmp_path)
    sheet = _loop(_sheet(_bed_cue(30, "s01", {"shot": "s02", "at": 60}),
                         _bed_cue(60, "s02", {"shot": "s01", "at": 30}, src_start=4.0)))
    assert sound.check(sheet, LOOP_EP, lib) == []
    out = tmp_path / "mix.wav"
    report = sound.mix(sheet, lib, out, LOOP_EP)
    y = _samples(out)
    assert len(y) == 180 * 1600
    assert report["loop"] is True
    assert _rms(y[-960:]) == pytest.approx(_rms(y[:960]), rel=0.15)
    seam = sound.seam(out)
    assert seam["jump"] <= seam["p999"]
    assert abs(seam["end_db"] - seam["before_end_db"]) < 2.0
    assert abs(seam["start_db"] - seam["after_start_db"]) < 2.0


@needs_ffmpeg
def test_a_one_shot_running_past_the_end_of_a_loop_goes_on_at_the_start(tmp_path):
    lib = _loop_lib(tmp_path)
    cues = [_bed_cue(30, "s01", {"shot": "s02", "at": 85}, silence_after=True),
            {**_cue("@sfx/hit", 85, "s02"), "kind": "hit"}]
    looped, plain = tmp_path / "loop.wav", tmp_path / "plain.wav"
    sound.mix(_loop(_sheet(*cues)), lib, looped, LOOP_EP)
    sound.mix(_sheet(*cues), lib, plain, LOOP_EP)
    y, p = _samples(looped), _samples(plain)
    assert _rms(y[:6000]) > 300
    assert abs(y[9000:45000]).max() < 30
    assert abs(p[:45000]).max() < 30


def _wav(path, y):
    import numpy as np

    pcm = np.repeat((np.asarray(y) * 32767).astype("<i2")[:, None], 2, axis=1)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(48000)
        w.writeframes(pcm.tobytes())
    return path


def test_the_seam_report_flags_a_click_and_a_fade_at_the_seam(tmp_path):
    import numpy as np

    t = np.arange(96000) / 48000
    smooth = 0.5 * np.sin(2 * np.pi * 240 * t)
    assert sound.seam(_wav(tmp_path / "smooth.wav", smooth))["ok"] is True
    click = sound.seam(_wav(tmp_path / "click.wav", 0.5 * np.cos(2 * np.pi * 240 * t + 0.3)[: 96000 - 50]))
    assert click["jump"] > 10 * click["p999"] and click["ok"] is False
    faded = smooth * np.minimum(1.0, (96000 - np.arange(96000)) / 2400)
    report = sound.seam(_wav(tmp_path / "faded.wav", faded))
    assert report["before_end_db"] - report["end_db"] > 10 and report["ok"] is False


def test_in_a_loop_a_fade_at_the_seam_is_a_warning():
    ep = {"fps": 30, "shots": [_shot("s01", 30), _shot("s02", 60)]}
    first = {**_cue("@sfx/a", 0, kind="bed", fade_in=0.02, fade_out=0.02), "until": {"shot": "s02", "at": 0}}
    last = {**_cue("@sfx/b", 0, "s02", kind="bed", fade_in=0.02, fade_out=0.05), "until": "end"}
    del first["dur"], last["dur"]
    assert sound.loop_warnings(_sheet(first, last), ep) == []
    assert sound.loop_warnings(_loop(_sheet(first, last)), ep) == [
        "the bed @sfx/a at s01+0 fades in at the loop seam (fade_in 0.02 s); set fade_in 0 for a seamless loop",
        "the bed @sfx/b at s02+0 fades out at the loop seam (fade_out 0.05 s); set fade_out 0 for a seamless loop"]
    wrapped = {**last, "until": {"shot": "s01", "at": 10}}
    later = {**first, "at": 10}
    assert sound.loop_warnings(_loop(_sheet(later, wrapped)), ep) == []


def test_upgrade_keeps_a_wrapped_until_and_hand_set_offsets_in_a_loop():
    ep = {"fps": 30, "shots": [_shot("s01", 30), _shot("s02", 60)]}
    first = {**_cue("@sfx/a", 10, kind="bed", src_start=1.234), "until": {"shot": "s02", "at": 0}}
    wrapped = {**_cue("@sfx/a", 0, "s02", kind="bed", src_start=3.9), "until": {"shot": "s01", "at": 10}}
    del first["dur"], wrapped["dur"]
    sheet = _loop(_sheet(first, wrapped, _cue("@sfx/b", 5, "s02", src_start=0.07)))
    assert sound.upgrade(sheet, ep) is sheet


@needs_ffmpeg
def test_cli_mix_of_a_loop_reports_the_seam_and_warns_on_seam_fades_and_dynamic_loudnorm(tmp_path, capsys,
                                                                                           monkeypatch):
    import json

    from cf.rbx import __main__ as cli

    video, lib_args = _video(tmp_path)
    assert cli.main(["cues", str(video), *lib_args]) == 0
    sheet = json.loads((video / "sound.json").read_text())
    (video / "sound.json").write_text(json.dumps({**sheet, "loop": True}))
    real = sound.mix

    def dynamic(*a, **k):
        return {**real(*a, **k), "rounds": [{"round": 1, "normalization_type": "dynamic"}]}

    monkeypatch.setattr(sound, "mix", dynamic)
    capsys.readouterr()
    assert cli.main(["mix", str(video), *lib_args]) == 0
    out = capsys.readouterr().out
    assert ("- WARN loudnorm round 1 fell back to dynamic: in a loop its gain rides differently on the two sides "
            "of the seam") in out
    assert "- WARN the bed @music/pixabay at s01+0 fades in at the loop seam (fade_in 0.02 s)" in out
    seam = sound.seam(video / "audio" / "mix.wav")
    assert (f"loop seam: jump {seam['jump']:g} (p99.9 {seam['p999']:g}); last 20 ms {seam['end_db']:g} dBFS against "
            f"{seam['before_end_db']:g} before; first 20 ms {seam['start_db']:g} against {seam['after_start_db']:g} "
            f"after") in out


def _click_lib(tmp_path):
    import numpy as np

    click = np.zeros(4800)
    click[0] = 0.9
    late = np.zeros(14400)
    late[7200] = 0.9
    lib = _loop_lib(tmp_path)
    for name, y in (("click", click), ("late", late)):
        lib.by_ref[f"@sfx/{name}"] = SimpleNamespace(ref=f"@sfx/{name}", path=_wav(tmp_path / f"{name}.wav", y),
                                                      duration_s=len(y) / 48000, loudness={"i": -30.0, "tp": -1.0})
    return lib


def _clicks(y, near):
    import numpy as np

    return [int(n - 800 + np.argmax(abs(y[n - 800:n + 800]))) for n in near]


@needs_ffmpeg
def test_a_loop_mix_keeps_every_click_on_its_sample_and_wraps_one_onto_its_exact_sample(tmp_path):
    lib = _click_lib(tmp_path)
    clicks = [(10, "s01"), (40, "s02"), (76, "s02")]
    cues = [*({**_cue("@sfx/click", at, shot), "dur": 0.1} for at, shot in clicks),
            {**_cue("@sfx/late", 87, "s02"), "dur": 0.3},
            _bed_cue(0, "s01", "end", gain_db=-30.0)]
    looped, plain = tmp_path / "loop.wav", tmp_path / "plain.wav"
    sound.mix(_loop(_sheet(*cues)), lib, looped, LOOP_EP)
    sound.mix(_sheet(*cues), lib, plain, LOOP_EP)
    y, p = _samples(looped), _samples(plain)
    expected = [10 * 1600, 130 * 1600, 166 * 1600]
    assert _clicks(p, expected) == expected
    assert _clicks(y, expected) == expected
    wrapped = y[:4800] - p[:4800]
    assert _clicks(wrapped, [2400]) == [2400]
    assert abs(wrapped[2400]) > 10 * abs(wrapped[1000:2390]).max()


def _levels(path):
    import numpy as np

    t = np.arange(96000) / 48000
    amp = np.full(96000, 0.3)
    amp[:960], amp[960:960 + 12000] = 0.5, 0.1
    amp[-960:], amp[-960 - 12000:-960] = 0.5, 0.05
    return _wav(path, amp * np.sin(2 * np.pi * 250 * t))


def test_the_seam_report_compares_each_edge_with_the_250_ms_beside_it(tmp_path):
    report = sound.seam(_levels(tmp_path / "levels.wav"))
    assert report["end_db"] == pytest.approx(-9.03, abs=0.1)
    assert report["before_end_db"] == pytest.approx(-29.03, abs=0.1)
    assert report["start_db"] == pytest.approx(-9.03, abs=0.1)
    assert report["after_start_db"] == pytest.approx(-23.01, abs=0.1)


def test_a_fade_in_at_frame_0_under_a_bed_that_wraps_over_the_seam_is_no_warning():
    ep = {"fps": 30, "shots": [_shot("s01", 30), _shot("s02", 60)]}
    first = {**_cue("@sfx/a", 0, kind="bed", fade_in=0.02), "until": {"shot": "s02", "at": 0}}
    wrapped = {**_cue("@sfx/b", 0, "s02", kind="bed"), "until": {"shot": "s01", "at": 10}}
    del first["dur"], wrapped["dur"]
    assert sound.loop_warnings(_loop(_sheet(first, wrapped)), ep) == []
    assert sound.loop_warnings(_loop(_sheet(first, {**wrapped, "until": "end"})), ep) == [
        "the bed @sfx/a at s01+0 fades in at the loop seam (fade_in 0.02 s); set fade_in 0 for a seamless loop"]


@pytest.fixture
def long_mix(tmp_path):
    """Two minutes across a cut, with 20 hits per minute and 24 seconds between onsets of the same hit."""
    path = tmp_path / "tone.wav"
    path.touch()
    lib = FakeLibrary(*(SimpleNamespace(ref=f"@sfx/{name}", path=path, duration_s=120)
                        for name in ["bed", *range(14)]))
    ep = {"format": "roblox-family-long", "fps": 30, "shots": [_shot("s01", 1800), _shot("s02", 1800)]}
    bed = _cue("@sfx/bed", 0, kind="bed", dur=120)
    hits = [_cue(f"@sfx/{i % 8}", i * 90 % 1800, ep["shots"][i // 20]["id"]) for i in range(40)]
    return ep, _sheet(bed, *hits), lib


def test_long_draft_keeps_the_reacting_role_and_its_palette():
    hint = {"kind": "interjection", "role": "mom", "at": 0, "hint": "@sfx/huh"}
    ep = {"format": "roblox-family-long", "fps": 30, "shots": [_shot("s01", 60, hint, {**hint, "at": 30})]}
    sheet = sound.draft(ep, FakeLibrary(_asset("huh")))
    assert [c["role"] for c in sheet["cues"]] == ["mom", "mom"]
    assert sheet["palettes"] == {"mom": ["@sfx/huh"]}


def test_long_reaction_ref_must_belong_to_its_own_role(long_mix):
    ep, sheet, lib = long_mix
    sheet["cues"][1].update(kind="interjection", role="mom")
    sheet["palettes"] = {"mom": ["@sfx/1"], "dad": ["@sfx/0"]}
    problems = sound.check(sheet, ep, lib)
    problem, = problems
    assert all(name in problem for name in ("@sfx/0", "mom", "palette", "@sfx/1"))
    sheet["palettes"]["mom"].append("@sfx/0")
    assert sound.check(sheet, ep, lib) == []


@pytest.mark.parametrize("cue_ref,palette_ref", [("@sfx/0", "@sfx/alias"), ("@sfx/alias", "@sfx/0")])
def test_palette_membership_resolves_library_aliases(long_mix, cue_ref, palette_ref):
    ep, sheet, lib = long_mix
    lib.by_ref["@sfx/alias"] = lib.resolve("@sfx/0")
    sheet["cues"][1].update(kind="interjection", role="mom", ref=cue_ref)
    sheet["palettes"] = {"mom": [palette_ref]}
    assert sound.check(sheet, ep, lib) == []


def test_unknown_refs_in_an_unused_palette_are_reported(long_mix):
    ep, sheet, lib = long_mix
    sheet["palettes"] = {"dad": ["@sfx/missing", "not a ref"]}
    problems = sound.check(sheet, ep, lib)
    assert len(problems) == 2
    for ref in sheet["palettes"]["dad"]:
        assert any(all(name in p for name in ("dad", "palette", ref)) for p in problems)


def test_malformed_ref_in_a_palette_and_its_cue_reports_problems(tmp_path):
    from library_fixture import make_library

    lib, _, _ = make_library(tmp_path)
    ep = {"format": "roblox-family-long", "fps": 30, "shots": [_shot("s01", 90)]}
    sheet = _sheet(_cue("bad ref", 0, role="mom"))
    sheet["palettes"] = {"mom": ["bad ref"]}
    problems = sound.check(sheet, ep, lib)
    assert any(all(name in p for name in ("mom", "palette", "bad ref")) for p in problems)
    assert any("cues[0]" in p and "bad ref" in p for p in problems)


@pytest.mark.usefixtures("gate_tokens")
@pytest.mark.parametrize("too_many", [False, True])
def test_long_hit_count_in_a_rolling_minute_across_a_cut(long_mix, too_many):
    """Each aligned minute stays inside the allowed range while a window across the cut falls outside it."""
    ep, sheet, lib = long_mix
    if too_many:
        for shot, start, ref in [("s01", 1350, 8), ("s02", 0, 11)]:
            sheet["cues"].extend(_cue(f"@sfx/{ref + i}", start + 45 + 90 * i, shot) for i in range(3))
    else:
        del sheet["cues"][18:24]
    assert sound.check(sheet, ep, lib) == []
    warning, = sound.density_warnings(sheet, ep)
    assert f"{26 if too_many else 14} hits" in warning and "60 s" in warning and "15-25" in warning
    assert "nearest shot s" in warning
@pytest.mark.usefixtures("gate_tokens")
def test_long_hits_in_any_one_second_include_other_one_shots(long_mix):
    ep, sheet, lib = long_mix
    early = _cue("@sfx/8", 1795, kind="stinger")
    late = _cue("@sfx/9", 24, "s02", kind="sfx")
    sheet["cues"].extend([early, late])
    assert sound.check(sheet, ep, lib) == []
    warning, = sound.density_warnings(sheet, ep)
    assert all(value in warning for value in ("3 hits", "1 s window", "59.833 s", "nearest shot s02", "0-2"))
    late["at"] += 1
    assert sound.density_warnings(sheet, ep) == []


@pytest.mark.usefixtures("gate_tokens")
@pytest.mark.parametrize("split_bed", [False, True])
def test_long_repeated_sound_needs_twenty_seconds_across_kinds(long_mix, split_bed):
    ep, sheet, lib = long_mix
    bed = sheet["cues"][0]
    bed.update(until={"shot": "s02", "at": 0}, silence_after=True)
    del bed["dur"]
    if split_bed:
        sheet["cues"].append({**bed, "at": 300, "src_start": 10})
        bed["until"] = {"shot": "s01", "at": 300}
    again = _cue("@sfx/bed", 599, "s02")
    sheet["cues"].append(again)
    assert any("@sfx/bed" in p and "20 s" in p for p in sound.check(sheet, ep, lib))
    again["at"] += 1
    assert sound.check(sheet, ep, lib) == []
@pytest.mark.usefixtures("gate_tokens")
def test_one_shot_repeat_waits_from_the_last_played_sample(long_mix):
    ep, sheet, lib = long_mix
    first = _cue("@sfx/13", 0, kind="stinger", src_start=119.875)
    del first["dur"]
    again = _cue("@sfx/13", 603)
    sheet["cues"].extend([first, again])
    problem, = sound.check(sheet, ep, lib)
    assert "0.125 s" in problem and "20 s" in problem
    again["at"] = 604
    assert sound.check(sheet, ep, lib) == []
@pytest.mark.usefixtures("gate_tokens")
def test_only_the_same_role_can_repeat_its_palette_sound_after_ten_seconds(long_mix):
    ep, sheet, lib = long_mix
    first = sheet["cues"][1]
    first.update(kind="interjection", role="mom")
    first["dur"] = 2
    again = {**first, "at": 359}
    del sheet["cues"][9]
    sheet["cues"].append(again)
    sheet["palettes"] = {"mom": [first["ref"]], "dad": [first["ref"]]}
    assert any("10 s" in p for p in sound.check(sheet, ep, lib))
    again["at"] = 360
    assert sound.check(sheet, ep, lib) == []
    again["role"] = "dad"
    assert any("20 s" in p for p in sound.check(sheet, ep, lib))
    del again["role"]
    assert any("20 s" in p for p in sound.check(sheet, ep, lib))


@pytest.mark.parametrize("gap", ["head", "middle", "tail", "whole"])
def test_long_bed_silence_over_a_quarter_second_needs_full_marking(long_mix, gap):
    ep, sheet, lib = long_mix
    bed = sheet["cues"].pop(0)
    start, end = {"head": (0, 8), "middle": (1794, 1806), "tail": (3592, 3600), "whole": (0, 3600)}[gap]

    def anchor(at):
        return {"shot": ep["shots"][at // 1800]["id"], "at": at % 1800} if at < 3600 else "end"

    if start:
        sheet["cues"].append({**bed, "dur": start / 30})
    if end < 3600:
        sheet["cues"].append({**bed, **anchor(end), "ref": "@sfx/13", "dur": (3600 - end) / 30})
    problem, = sound.check(sheet, ep, lib)
    assert "silent" in problem and "silence ranges" in problem
    sheet["silence"] = [{"from": anchor(start + 1), "until": anchor(end)}]
    assert any("silent" in p for p in sound.check(sheet, ep, lib))
    sheet["silence"][0]["from"] = anchor(start)
    assert sound.check(sheet, ep, lib) == []


def test_long_mix_rejects_a_loop_sheet(long_mix, sound_format):
    ep, sheet, lib = long_mix
    ep["format"] = sound_format("test-long", allow_loop=False, trim_peak_overshoot=True)
    sheet["loop"] = True
    assert any("loop" in p for p in sound.check(sheet, ep, lib))


@pytest.fixture
def sound_format(tmp_path, monkeypatch):
    import json

    from cf.rbx import episode

    sound_tokens = episode.format_style("roblox-family-long")["sound"]
    monkeypatch.setattr(episode, "REPO_ROOT", tmp_path)

    def write(fmt, *, inherit=True, **overrides):
        path = tmp_path / "formats" / fmt / "style.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        tokens = {**sound_tokens, **overrides} if inherit else overrides
        path.write_text(json.dumps({"sound": tokens}), encoding="utf-8")
        return fmt

    return write


@pytest.fixture
def gate_tokens(tmp_path, monkeypatch):
    """The long Format's style with the density the gate tests are written against, whatever the author sets."""
    import json

    from cf.rbx import episode

    style = episode.format_style("roblox-family-long")
    style["sound"] = {"hits_per_min": [15, 25], "max_hits_per_s": 2, "no_repeat_s": 20, "palette_repeat_s": 10,
                      "bed_silence_max_s": 0.25, "bed_silence_marked_only": True}
    path = tmp_path / "gate-formats" / "formats" / "roblox-family-long" / "style.json"
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps(style), encoding="utf-8")
    monkeypatch.setattr(episode, "REPO_ROOT", tmp_path / "gate-formats")


def test_the_long_format_sets_the_v06_density_ducking_and_audibility():
    from cf.rbx import episode

    tokens = episode.format_style("roblox-family-long")["sound"]
    assert {k: tokens[k] for k in ("hits_per_min", "max_hits_per_s", "max_hit_gap_s", "bed_change_max_s",
                                   "bed_duck_db", "bed_duck_s", "audible_rise_db")} == {
        "hits_per_min": [60, 80], "max_hits_per_s": 4, "max_hit_gap_s": 1.5, "bed_change_max_s": 5,
        "bed_duck_db": 4, "bed_duck_s": 0.25, "audible_rise_db": 3}
    assert tokens["allow_loop"] is False and tokens["trim_peak_overshoot"] is True


def test_an_unrelated_sound_token_keeps_shorts_defaults(long_mix, sound_format):
    ep, sheet, lib = long_mix
    ep["format"] = sound_format("test-format", inherit=False, gain_db=0)
    sheet["loop"] = True
    assert sound.check(sheet, ep, lib) == []
    del sheet["loop"]
    sheet["cues"] = [_cue("@sfx/0", at) for at in (0, 1, 2)]
    assert sound.check(sheet, ep, lib) == [] and sound.density_warnings(sheet, ep) == []
    ep["shots"][0]["sound"] = [{"kind": "interjection", "at": 0, "role": "mom", "hint": "@sfx/huh"}]
    draft = sound.draft(ep, FakeLibrary(_asset("huh")))
    assert "palettes" not in draft and "role" not in draft["cues"][0]


@pytest.mark.parametrize("kind", ["hit", "sfx", "interjection", "stinger"])
def test_generic_repeat_token_changes_only_hits(long_mix, sound_format, kind):
    ep, sheet, lib = long_mix
    ep["format"] = sound_format("test-format", generic_repeat_s=3)
    first = _cue("@sfx/13", 0, kind=kind, dur=1)
    again = {**first, "at": 119}
    sheet["cues"].extend((first, again))
    wait = 3 if kind == "hit" else 20
    problem, = sound.check(sheet, ep, lib)
    assert f"allow {wait} s" in problem
    again["at"] = (1 + wait) * 30
    assert sound.check(sheet, ep, lib) == []


@pytest.mark.parametrize("allow", [True, False])
def test_loop_permission_comes_from_format_sound_tokens(long_mix, sound_format, allow):
    ep, sheet, lib = long_mix
    ep["format"] = sound_format("test-format", allow_loop=allow)
    sheet["loop"] = True
    problems = sound.check(sheet, ep, lib)
    if allow:
        assert problems == []
    else:
        problem, = problems
        assert "test-format" in problem and "loop" in problem


def test_long_split_bed_continuing_the_same_recording_is_one_use(long_mix):
    ep, sheet, lib = long_mix
    bed = sheet["cues"][0]
    bed["dur"] = 4
    sheet["cues"].append({**bed, "at": 120, "src_start": 4, "dur": 116})
    assert sound.check(sheet, ep, lib) == []
    sheet["cues"][-1]["src_start"] = 0
    assert sound.check(sheet, ep, lib) == []
    sheet["cues"][-1]["at"] += 1
    assert any("20 s" in p for p in sound.check(sheet, ep, lib))


@needs_ffmpeg
def test_ten_second_bed_loops_under_two_minutes_from_draft_to_wav(tmp_path, sound_format, caplog):
    tone = _tone(tmp_path / "bed.wav", "sine=f=330:d=10")
    lib = FakeLibrary(SimpleNamespace(ref="@sfx/bed", path=tone, duration_s=10, loudness=None))
    hint = {"kind": "bed", "at": 0, "hint": "@sfx/bed"}
    fmt = sound_format("test-long", allow_loop=False, trim_peak_overshoot=True, bed_change_max_s=10)
    ep = {"format": fmt, "fps": 30,
          "shots": [_shot("s01", 1800, hint), _shot("s02", 1800)]}
    sheet = sound.draft(ep, lib)
    assert len(sheet["cues"]) == 12 and all(c["src_start"] == 0 for c in sheet["cues"])
    assert sound.check(sheet, ep, lib) == []
    out = tmp_path / "mix.wav"
    report = sound.mix(sheet, lib, out, ep)
    assert report["loop"] is False
    warning, = report["warnings"]
    assert "0 hits" in warning and "60 s window" in warning
    assert f"- WARN {warning}" in caplog.messages
    with wave.open(str(out)) as wav:
        assert wav.getnframes() == wav.getframerate() * 120
        wav.setpos(wav.getframerate() * 115)
        assert any(wav.readframes(4800))


def test_long_bed_anchored_to_end_reports_a_short_source(long_mix):
    ep, sheet, lib = long_mix
    lib.resolve("@sfx/bed").duration_s = 119
    assert any("past the end of its source" in p for p in sound.check(sheet, ep, lib))


def test_long_bed_silence_uses_the_played_duration_at_sixty_fps(long_mix):
    ep, sheet, lib = long_mix
    ep["fps"] = sheet["fps"] = 60
    for shot in ep["shots"]:
        shot["frames"] *= 2
    for cue in sheet["cues"]:
        cue["at"] *= 2
    bed = sheet["cues"][0]
    bed["dur"] = lib.resolve(bed["ref"]).duration_s = 119.75
    assert sound.check(sheet, ep, lib) == []
    bed["dur"] -= 0.001
    assert any("silent" in p for p in sound.check(sheet, ep, lib))
@pytest.mark.usefixtures("gate_tokens")
def test_long_repeat_counts_two_library_refs_for_the_same_sound(long_mix):
    ep, sheet, lib = long_mix
    lib.by_ref["@sfx/alias"] = lib.resolve("@sfx/0")
    sheet["cues"].append(_cue("@sfx/alias", 150))
    assert any("@sfx/alias" in p and "20 s" in p for p in sound.check(sheet, ep, lib))


def test_long_silence_marker_requires_a_valid_shot_range(long_mix):
    ep, sheet, lib = long_mix
    sheet["silence"] = [{"from": {"shot": "s01", "at": 1801}, "until": "end"}]
    assert any("silence[0]" in p for p in sound.check(sheet, ep, lib))


def test_shorts_without_sound_tokens_keeps_its_existing_gates(long_mix):
    ep, sheet, lib = long_mix
    ep["format"] = "roblox-family"
    sheet["cues"] = [_cue("@sfx/0", at) for at in [0, 1, 2]]
    assert sound.check(sheet, ep, lib) == []


@needs_ffmpeg
@pytest.mark.parametrize("trim_peak", [True, False, None])
def test_format_controls_peak_trim_after_downsampling(tmp_path, sound_format, trim_peak):
    """High-frequency bursts on a quiet bed exercise dynamic loudnorm and its 48 kHz output peak."""
    import numpy as np

    t = np.arange(15 * 48000) / 48000
    signal = 0.015 * np.sin(2 * np.pi * 440 * t)
    signal += np.where(t % 5 < 0.015, np.sin(2 * np.pi * 17003 * t) * 0.94, 0)
    path = tmp_path / "pulses.wav"
    with wave.open(str(path), "wb") as wav:
        wav.setparams((1, 2, 48000, 0, "NONE", "NONE"))
        wav.writeframes((signal * 32767).astype("<i2").tobytes())
    lib = FakeLibrary(SimpleNamespace(ref="@sfx/bed", path=path, duration_s=15))
    flags = {"trim_peak_overshoot": trim_peak} if trim_peak is not None else {}
    ep = {"format": sound_format("test-format", inherit=False, allow_loop=True, **flags),
          "fps": 30, "shots": [_shot("s01", 450)]}
    report = sound.mix(_sheet(_cue("@sfx/bed", 0, kind="bed", dur=15)), lib, tmp_path / "mix.wav", ep)
    assert report["loop"] is False
    if trim_peak:
        assert report["converged"] and report["loudness"]["tp"] <= sound.MIX_TP
    else:
        assert report["loudness"]["tp"] == pytest.approx(report["rounds"][-1]["tp"], abs=0.02)


def test_a_bed_continues_when_its_duration_is_a_hand_rounded_frame_span(long_mix):
    ep, sheet, lib = long_mix
    bed = sheet["cues"][0]
    sheet["cues"][0] = {**bed, "dur": 3.3333}
    for k in range(1, 4):
        sheet["cues"].append({**bed, "at": 100 * k, "src_start": 3.3333 * k, "dur": 3.3333})
    sheet["cues"].append({**bed, "at": 400, "src_start": 13.3332, "dur": 106.6667})
    assert not any("@sfx/bed" in p for p in sound.check(sheet, ep, lib))
    sheet["cues"][-2]["at"] += 2
    assert any("@sfx/bed" in p for p in sound.check(sheet, ep, lib))


def _rms_db(path, a_s, b_s):
    import numpy as np

    with wave.open(str(path)) as w:
        x = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").reshape(-1, 2) / 32768.0
    part = x[int(a_s * 48000):int(b_s * 48000)]
    return 20 * np.log10(np.sqrt(np.mean(part ** 2)))


@needs_ffmpeg
def test_the_bed_ducks_by_the_format_token_for_a_quarter_second_on_each_hit(tmp_path, sound_format):
    song = _tone(tmp_path / "song.wav", "sine=f=220:d=5,volume=-12dB")
    tick = _tone(tmp_path / "tick.wav", "sine=f=3000:d=0.03")
    lib = FakeLibrary(SimpleNamespace(ref="@sfx/song", path=song, duration_s=5.0, loudness=None),
                      SimpleNamespace(ref="@sfx/tick", path=tick, duration_s=0.03, loudness=None))
    sheet = {"schema": sound.SCHEMA, "fps": 30, "cues": [
        _cue("@sfx/song", 0, kind="bed", dur=4.0), _cue("@sfx/tick", 45, dur=0.03)]}
    drops = {}
    for name, tokens in (("plain", {}), ("duck", {"bed_duck_db": 4, "bed_duck_s": 0.25})):
        ep = {"format": sound_format(name, inherit=False, **tokens), "fps": 30, "shots": [_shot("s01", 120)]}
        out = tmp_path / f"{name}.wav"
        sound.mix(sheet, lib, out, ep)
        drops[name] = _rms_db(out, 1.58, 1.72) - _rms_db(out, 1.0, 1.4)
        assert _rms_db(out, 2.2, 2.6) - _rms_db(out, 1.0, 1.4) == pytest.approx(0.0, abs=0.3)
    assert drops["plain"] == pytest.approx(0.0, abs=0.3)
    assert drops["duck"] == pytest.approx(-4.0, abs=0.4)


def test_a_hit_gap_and_a_long_bed_outside_marked_silence_warn(sound_format):
    ep = {"format": sound_format("gap-format", inherit=False, max_hit_gap_s=1.5, bed_change_max_s=5), "fps": 30,
          "shots": [_shot("s01", 300), _shot("s02", 300)]}
    hits = [_cue("@sfx/hit", at) for at in (0, 30, 120)] + [_cue("@sfx/hit", at, "s02") for at in (0, 100)]
    beds = [_cue("@sfx/bed", 0, kind="bed", dur=4.0), _cue("@sfx/song", 120, kind="bed", until="end")]
    sheet = {"schema": sound.SCHEMA, "fps": 30, "cues": [*beds, *hits],
             "silence": [{"from": {"shot": "s01", "at": 120}, "until": {"shot": "s02", "at": 100}}]}
    gap, bed = sound.density_warnings(sheet, ep)
    assert "no hit for 3.000 s" in gap and "frames 30-120" in gap and "1.5 s" in gap
    assert "bed runs 16.000 s" in bed and "frame 120" in bed and "5 s" in bed


@needs_ffmpeg
def test_a_cue_buried_under_the_bed_warns_after_the_mix(tmp_path, sound_format):
    song = _tone(tmp_path / "song.wav", "sine=f=220:d=5,volume=-6dB")
    tick = _tone(tmp_path / "tick.wav", "anoisesrc=d=0.2:a=0.9")
    lib = FakeLibrary(SimpleNamespace(ref="@sfx/song", path=song, duration_s=5.0, loudness=None),
                      SimpleNamespace(ref="@sfx/tick", path=tick, duration_s=0.2, loudness=None))
    ep = {"format": sound_format("rise-format", inherit=False, audible_rise_db=3), "fps": 30,
          "shots": [_shot("s01", 120)]}
    sheet = {"schema": sound.SCHEMA, "fps": 30, "cues": [
        _cue("@sfx/song", 0, kind="bed", dur=4.0), _cue("@sfx/tick", 30, dur=0.2, gain_db=-40.0),
        _cue("@sfx/tick", 75, dur=0.2, gain_db=0.0)]}
    report = sound.mix(sheet, lib, tmp_path / "mix.wav", ep)
    warning, = report["warnings"]
    assert "1 of 2 cues" in warning and "s01+30 @sfx/tick" in warning and "s01+75" not in warning
    assert "3 dB" in warning


def test_a_cue_late_in_a_long_mix_at_22050_hz_is_measured_at_its_own_time():
    import numpy as np

    rate = 22050
    x = (np.random.default_rng(1).standard_normal(200 * rate) * 0.05).astype(np.float32)
    start = 190 * rate
    x[start:start + rate // 10] *= 3.2
    late, = sound.rise_db(x, rate, [190.0])
    assert late == pytest.approx(10.1, abs=1.5)


def _family_mix_sha(tmp_path, ep):
    import hashlib

    song = _tone(tmp_path / "golden" / "song.wav", "sine=f=220:d=5,volume=-12dB")
    tick = _tone(tmp_path / "golden" / "tick.wav", "sine=f=3000:d=0.1")
    lib = FakeLibrary(SimpleNamespace(ref="@sfx/song", path=song, duration_s=5.0, loudness=None),
                      SimpleNamespace(ref="@sfx/tick", path=tick, duration_s=0.1, loudness=None))
    sheet = {"schema": sound.SCHEMA, "fps": 30, "cues": [
        _cue("@sfx/song", 0, kind="bed", dur=4.0, gain_db=-4.0, fade_in=0.02, fade_out=0.02),
        _cue("@sfx/tick", 20, dur=0.1), _cue("@sfx/tick", 75, dur=0.1, gain_db=-3.0)]}
    out = tmp_path / "golden" / "mix.wav"
    sound.mix(sheet, lib, out, ep)
    return hashlib.sha256(out.read_bytes()).hexdigest()


@needs_ffmpeg
def test_a_family_short_mix_is_byte_identical_to_its_golden(tmp_path):
    ep = {"format": "roblox-family", "fps": 30, "shots": [_shot("s01", 120)]}
    assert _family_mix_sha(tmp_path, ep) == "947e6102e14c9d9889d9880f4d845d9ddae18c6f14cced37a3f2a97eb67fa734"


@needs_ffmpeg
def test_a_ducked_family_mix_is_byte_identical_to_its_golden(tmp_path, sound_format):
    ep = {"format": sound_format("duck-golden", inherit=False, bed_duck_db=4, bed_duck_s=0.25,
                                 trim_peak_overshoot=True), "fps": 30, "shots": [_shot("s01", 120)]}
    assert _family_mix_sha(tmp_path, ep) == "f0bf92cedd5835b47819a8b230bb1df443f84aaae9f66481e731b46882dad56b"


WORLD = Path(__file__).resolve().parent / "fixtures" / "world"
BOOM = "@sfx/vine-boom-sound-effect-kt89xiq"


def _world(tmp_path):
    import json
    import shutil

    from cf.rbx import narration

    video = tmp_path / "world"
    video.mkdir()
    for p in WORLD.iterdir():
        shutil.copy(p, video / p.name)
    _tone(video / "audio" / "vo-fish" / "L01.wav", "sine=f=1000:d=2.0")
    _tone(video / "audio" / "vo-fish" / "L02.wav", "sine=f=1000:d=1.5,volume=-4dB")
    doc = json.loads((video / "episode.json").read_text(encoding="utf-8"))
    return video, doc, narration.resolve(doc, video)


def _world_lib(tmp_path):
    boom = _tone(tmp_path / "pack" / "boom.wav", "sine=f=3000:d=1.2,volume=-6dB")
    bed = _tone(tmp_path / "pack" / "bed.wav", "sine=f=220:d=8,volume=-12dB")
    meta = {"root": tmp_path / "pack", "pack": "test", "loudness": None}
    return FakeLibrary(SimpleNamespace(ref=BOOM, name="boom", path=boom, duration_s=1.2, primary={"path": "boom.wav"},
                                       **meta),
                       SimpleNamespace(ref="@sfx/bed", name="bed", path=bed, duration_s=8.0,
                                       primary={"path": "bed.wav"}, **meta))


@needs_ffmpeg
def test_draft_puts_each_narration_slot_cue_on_its_clock_frame_cut_to_the_slot(tmp_path):
    video, doc, clock = _world(tmp_path)
    sheet = sound.draft(doc, _world_lib(tmp_path), clock)
    slot, = [c for c in sheet["cues"] if "slot" in c]
    assert {k: slot[k] for k in ("ref", "kind", "slot", "shot", "at")} == {
        "ref": BOOM, "kind": "hit", "slot": "m01", "shot": "s04", "at": 0}
    assert slot["dur"] == 0.6 and slot["fade_out"] == sound.TAIL_FADE_S


def _slot_cue(**kw):
    return _cue(BOOM, 0, "s04", **{"slot": "m01", "dur": 0.6, **kw})


@needs_ffmpeg
def test_a_meme_over_a_narration_word_is_an_overlap_unless_it_is_the_bed_or_an_sfx_under_the_voice(tmp_path):
    video, doc, clock = _world(tmp_path)
    lib = _world_lib(tmp_path)
    clean = _sheet(_cue("@sfx/bed", 0, kind="bed", until="end"), _slot_cue(),
                   _cue(BOOM, 0, "s02", kind="sfx", dur=0.3, under_voice=True))
    assert sound.voice_overlaps(clean, doc, clock, lib) == []
    over = _sheet(_slot_cue(), _cue(BOOM, 0, "s02", dur=0.3))
    assert sound.voice_overlaps(over, doc, clock, lib) == [
        f"cues[1] {BOOM} s02+0: plays over the word 'nobody' of line L01 (frames 35-45, guard 2 frames); move it "
        f"into a gap between lines, or mark an sfx under_voice"]
    near = _sheet(_cue(BOOM, 7, "s05", dur=0.15))
    assert sound.voice_overlaps(near, doc, clock, lib)[0].startswith(f"cues[0] {BOOM} s05+7: plays over the "
                                                                     f"word 'Huh' of line L02 (frames 91-99")
    clear = _sheet(_cue(BOOM, 7, "s05", dur=0.1))
    assert sound.voice_overlaps(clear, doc, clock, lib) == []


def test_span_envelope_holds_the_depth_over_each_span_widened_by_the_pad():
    total, pad = 96000, round(0.08 * 48000)
    gain = sound.span_envelope([(48000, 72000)], total, 9.0, 0.08)
    low = 10 ** (-9 / 20)
    assert gain[:48000 - pad - round(sound.DUCK_ATTACK_S * 48000)].min() == 1.0
    assert gain[48000 - pad:72000 + pad] == pytest.approx(low)
    assert gain[72000 + pad + round(sound.DUCK_RELEASE_S * 48000):].min() == 1.0
    assert len(gain) == total


def _tone_db(path, f, t0, t1):
    import numpy as np

    with wave.open(str(path)) as w:
        x = np.frombuffer(w.readframes(w.getnframes()), np.int16).reshape(-1, 2)[:, 0] / 32768
    seg = x[round(t0 * 48000):round(t1 * 48000)]
    t = np.arange(len(seg)) / 48000
    return 20 * np.log10(2 * abs(np.mean(seg * np.exp(-2j * np.pi * f * t))))


def _world_sheet(**slot):
    return _sheet(_cue("@sfx/bed", 0, kind="bed", until="end", gain_db=-6.0), _slot_cue(**slot))


@needs_ffmpeg
def test_a_narrated_mix_lays_the_voice_on_the_clock_and_ducks_the_bed_under_every_line(tmp_path):
    video, doc, clock = _world(tmp_path)
    out = tmp_path / "mix.wav"
    report = sound.mix(_world_sheet(), _world_lib(tmp_path), out, doc, clock, video)
    with wave.open(str(out)) as w:
        assert (w.getframerate(), w.getnchannels(), w.getnframes()) == (48000, 2, 141 * 1600)
    measured = render_check.measure_loudness(out, -14.0, -1.5)
    assert abs(measured["input_i"] + 14.0) <= 0.5 and measured["input_tp"] <= -1.0
    assert report["converged"]
    ducked = _tone_db(out, 220, 0.8, 1.6) - _tone_db(out, 220, 4.45, 4.65)
    assert ducked == pytest.approx(-9.0, abs=0.5)
    assert _tone_db(out, 1000, 0.8, 1.6) == pytest.approx(_tone_db(out, 1000, 3.2, 3.8), abs=0.5)
    assert _tone_db(out, 1000, 0.05, 0.12) < _tone_db(out, 1000, 0.8, 1.6) - 40


@needs_ffmpeg
def test_a_narrated_mix_refuses_a_meme_over_a_word(tmp_path):
    video, doc, clock = _world(tmp_path)
    sheet = _world_sheet()
    sheet["cues"].append(_cue(BOOM, 0, "s02", dur=0.3))
    with pytest.raises(sound.SheetError, match=r"cues\[2\] .* s02\+0: plays over the word 'nobody'"):
        sound.mix(sheet, _world_lib(tmp_path), tmp_path / "mix.wav", doc, clock, video)
    assert not (tmp_path / "mix.wav").exists()


@needs_ffmpeg
def test_a_narrated_mix_refuses_a_slot_cue_off_its_clock_frame_or_an_unknown_slot(tmp_path):
    video, doc, clock = _world(tmp_path)
    lib = _world_lib(tmp_path)
    moved = _world_sheet()
    moved["cues"][1]["at"] = 3
    with pytest.raises(sound.SheetError) as e:
        sound.mix(moved, lib, tmp_path / "mix.wav", doc, clock, video)
    assert str(e.value) == (f"cues[1] {BOOM} s04+3: slot m01 starts at s04+0 on the narration clock; run "
                            f"`python -m cf.rbx clock <video> --write`")
    with pytest.raises(sound.SheetError, match=r"cues\[1\] .*: slot 'm09' is not a narration slot"):
        sound.mix(_world_sheet(slot="m09"), lib, tmp_path / "mix.wav", doc, clock, video)
    doc["shots"][0]["frames"] = 30
    with pytest.raises(sound.SheetError, match=r"s01 is 30 frames, the narration clock gives it 35; run "):
        sound.mix(_world_sheet(), lib, tmp_path / "mix.wav", doc, clock, video)


@needs_ffmpeg
def test_cli_cues_and_mix_of_a_narrated_episode_run_on_its_clock(tmp_path, monkeypatch, capsys):
    import json

    from cf.rbx import __main__ as cli

    video, doc, clock = _world(tmp_path)
    monkeypatch.setattr(cli, "_library", lambda args: _world_lib(tmp_path))
    assert cli.main(["cues", str(video)]) == 0
    sheet = json.loads((video / "sound.json").read_text(encoding="utf-8"))
    assert [(c["slot"], c["shot"], c["at"]) for c in sheet["cues"] if "slot" in c] == [("m01", "s04", 0)]
    sheet["cues"].append(_cue(BOOM, 0, "s02", dur=0.3))
    (video / "sound.json").write_text(json.dumps(sheet), encoding="utf-8")
    capsys.readouterr()
    assert cli.main(["mix", str(video)]) == 1
    assert "plays over the word 'nobody'" in capsys.readouterr().out
    (video / "sound.json").write_text(json.dumps(_world_sheet()), encoding="utf-8")
    assert cli.main(["mix", str(video)]) == 0
    assert _tone_db(video / "audio" / "mix.wav", 1000, 0.8, 1.6) > -30


def test_cli_cues_and_mix_of_a_narrated_episode_without_its_words_file_say_so(tmp_path, monkeypatch, capsys):
    from cf.rbx import __main__ as cli

    video, doc, clock = _world(tmp_path)
    (video / "words-fish.json").unlink()
    monkeypatch.setattr(cli, "_library", lambda args: _world_lib(tmp_path))
    for cmd in ("cues", "mix"):
        assert cli.main([cmd, str(video)]) == 1
        assert f"narration words file {video / 'words-fish.json'} does not exist" in capsys.readouterr().out
    assert not (video / "sound.json").exists()


@needs_ffmpeg
def test_each_voice_line_fades_in_and_out_at_its_window_edges(tmp_path):
    import numpy as np

    video, doc, clock = _world(tmp_path)
    out = tmp_path / "mix.wav"
    sound.mix(_sheet(_slot_cue()), _world_lib(tmp_path), out, doc, clock, video)
    with wave.open(str(out)) as w:
        x = np.abs(np.frombuffer(w.readframes(w.getnframes()), np.int16).reshape(-1, 2)[:, 0].astype(float))
    start, end = 6 * 1600, 61 * 1600
    assert x[start:start + 72].max() < 0.5 * x[start + 720:start + 1440].max()
    assert x[end - 72:end].max() < 0.5 * x[end - 1440:end - 720].max()
