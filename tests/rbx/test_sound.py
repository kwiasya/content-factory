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


def test_hint_refs_become_cues_at_absolute_episode_frames():
    lib = FakeLibrary(_asset("boom"), _asset("huh"))
    ep = {"fps": 30, "shots": [
        _shot("s01", 40, {"kind": "hit", "at": 5, "hint": "@sfx/boom, light"}),
        _shot("s02", 30, {"kind": "interjection", "at": 3, "role": "mom", "hint": "@sfx/huh"},
              {"kind": "sfx", "at": 9, "hint": "door creak"}),
    ]}
    sheet = sound.draft(ep, lib)
    assert sheet["schema"] == "cf-rbx-sound/1"
    assert sheet["fps"] == 30 and sheet["frames"] == 70
    assert [(c["ref"], c["kind"], c["at"], c["shot"]) for c in sheet["cues"]] == [
        ("@sfx/boom", "hit", 5, "s01"), ("@sfx/huh", "interjection", 43, "s02")]
    assert sheet["unplaced"] == [{"shot": "s02", "at": 49, "kind": "sfx", "hint": "door creak"}]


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


def test_bed_spans_run_to_the_next_bed_hint_and_split_on_shot_boundaries_into_chunks_of_at_most_4_s():
    lib = FakeLibrary(_asset("song", 30.0, i=-20.0, tp=-4.0), _asset("sting", 1.0, i=-24.0, tp=-6.0),
                      _asset("riser", 10.0, i=-24.0, tp=-6.0))
    ep = {"fps": 30, "shots": [
        _shot("s01", 40, {"kind": "bed", "at": 0, "hint": "sneaky: @sfx/song"}),
        _shot("s02", 40), _shot("s03", 40),
        _shot("s04", 60, {"kind": "bed", "at": 0, "hint": "@sfx/sting into @sfx/riser"}),
        _shot("s05", 30, {"kind": "bed", "at": 0, "hint": "@sfx/song again"}),
        _shot("s06", 70), _shot("s07", 70),
    ]}
    beds = [(c["at"], c["ref"], c["src_start"], c["dur"]) for c in sound.draft(ep, lib)["cues"] if c["kind"] == "bed"]
    assert beds == [
        (0, "@sfx/song", 0.0, 4.0),
        (120, "@sfx/sting", 0.0, 1.0),
        (150, "@sfx/riser", 0.0, 1.0),
        (180, "@sfx/song", 4.0, 3.333),
        (280, "@sfx/song", 4.0, 2.333),
    ]
    first = sound.draft(ep, lib)["cues"][0]
    assert (first["gain_db"], first["fade_in"], first["fade_out"]) == (-4.0, 0.02, 0.02)


def test_gaps_report_the_longest_stretch_without_a_hit_and_without_a_bed_change_up_to_the_end():
    sheet = {"fps": 30, "frames": 300, "cues": [
        {"kind": "bed", "at": 0}, {"kind": "hit", "at": 0}, {"kind": "interjection", "at": 30},
        {"kind": "stinger", "at": 90}, {"kind": "bed", "at": 100}, {"kind": "bed", "at": 260}]}
    assert sound.gaps(sheet) == {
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
    sheet = {"schema": sound.SCHEMA, "fps": 30, "frames": 357, "cues": [
        *({"ref": "@sfx/song", "kind": "bed", "at": at, "src_start": src, "dur": dur, "gain_db": g,
           "fade_in": 0.02, "fade_out": 0.02} for at, src, dur, g in beds),
        *({"ref": "@sfx/hit", "kind": "hit", "at": at, "src_start": 0.0, "dur": 0.3, "gain_db": 0.0, "fade_in": 0.0,
           "fade_out": 0.0} for at in range(10, 357, 40))]}
    out = tmp_path / "audio" / "mix.wav"
    report = sound.mix(sheet, lib, out)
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
    assert sheet["schema"] == "cf-rbx-sound/1" and len(sheet["cues"]) == 4
    with wave.open(str(video / "audio" / "mix.wav")) as w:
        assert w.getnframes() == 90 * 1600
    credits = json.loads((video / "assets.json").read_text())
    assert credits["models"] == [{"title": "m"}]
    assert credits["sounds"] == [
        {"title": "pixabay", "ref": "@music/pixabay", "pack": "fixture", "file": "music/pixabay.mp3",
         "page_url": None, "licence": "unknown", "used_as": ["bed"]},
        {"title": "Boom!", "ref": "@sfx/boom", "pack": "fixture", "file": "sfx/boom.mp3",
         "page_url": "https://example.test/boom/", "licence": "unknown", "used_as": ["hit"]},
    ]
    out = capsys.readouterr().out
    assert "largest hit gap: 1.167 s (frames 30-65)" in out
    assert "unplaced: s02 frame 55 sfx: door creak" in out


def test_cli_cues_keeps_an_existing_cue_sheet_unless_forced(tmp_path):
    from cf.rbx import __main__ as cli

    video, lib_args = _video(tmp_path)
    (video / "sound.json").write_text("{}")
    assert cli.main(["cues", str(video), *lib_args]) == 1
    assert (video / "sound.json").read_text() == "{}"
    assert cli.main(["cues", str(video), "--force", *lib_args]) == 0
    assert "cf-rbx-sound/1" in (video / "sound.json").read_text()


@needs_ffmpeg
def test_cues_skip_the_leading_silence_of_their_source(tmp_path):
    late = _tone(tmp_path / "late.wav", "aevalsrc=if(gte(t\\,0.5)\\,0.5*sin(2*PI*440*t)\\,0):d=1.5")
    song = _tone(tmp_path / "song.wav", "aevalsrc=if(gte(t\\,0.3)\\,0.2*sin(2*PI*220*t)\\,0):d=9")
    lib = FakeLibrary(SimpleNamespace(ref="@sfx/late", path=late, duration_s=1.5, loudness={"i": -16.0, "tp": -6.0}),
                      SimpleNamespace(ref="@sfx/song", path=song, duration_s=9.0, loudness={"i": -24.0, "tp": -14.0}))
    ep = {"fps": 30, "shots": [_shot("s01", 60, {"kind": "bed", "at": 0, "hint": "@sfx/song"},
                                     {"kind": "hit", "at": 10, "hint": "@sfx/late"})]}
    bed, hit = sound.draft(ep, lib)["cues"]
    assert hit["src_start"] == pytest.approx(0.5, abs=0.02)
    assert hit["dur"] == pytest.approx(1.0, abs=0.02)
    assert bed["src_start"] == pytest.approx(0.3, abs=0.02)
    assert bed["dur"] == 2.0


def test_a_bed_source_that_runs_out_just_before_its_span_ends_does_not_restart_for_a_few_frames():
    lib = FakeLibrary(_asset("song", 1.0, i=-24.0, tp=-10.0))
    ep = {"fps": 30, "shots": [_shot("s01", 33, {"kind": "bed", "at": 0, "hint": "@sfx/song"})]}
    assert [(c["at"], c["dur"]) for c in sound.draft(ep, lib)["cues"]] == [(0, 1.0)]
