import json
import subprocess
from pathlib import Path

import numpy as np
import pytest

from cf import render_check
from cf.rbx import pace
from cf.rbx.__main__ import main

MOVING = 0.01


def _shot(sid, frames, chapter="g01", **extra):
    return {"id": sid, "chapter": chapter, "frames": frames, **extra}


def _episode(*shots):
    return {"format": "roblox-family-long", "fps": 30, "shots": list(shots)}


def test_a_still_second_inside_a_shot_counts_as_one_long_still_run():
    ep = _episode(_shot("s01", 60), _shot("s02", 60))
    c2 = np.full(120, MOVING)
    c2[20:50] = 0.0
    out = pace.picture(c2, ep)
    assert out["still_runs_05_per_min"]["value"] == pytest.approx(15.0)
    assert out["still_runs_1_per_min"]["value"] == pytest.approx(15.0)
    assert out["longest_still_s"]["value"] == pytest.approx(1.0)
    assert out["still_share"]["value"] == pytest.approx(0.25)
    assert out["motion_share"]["value"] == pytest.approx(0.75)
    assert out["longest_still_s"]["pass"] is True
    assert out["still_share"]["pass"] is False


def test_pov_card_frames_are_not_measured_and_the_picture_after_must_move_within_six_frames():
    card = {"type": "pov_card", "at": 0, "frames": 40}
    ep = _episode(_shot("s01", 90, inserts=[card]))
    c2 = np.full(90, MOVING)
    c2[:48] = 0.0
    out = pace.picture(c2, ep)
    assert out["motion_share"]["value"] == pytest.approx(42 / 50, abs=0.001)
    assert out["still_runs_05_per_min"]["value"] == 0
    assert out["card_motion_f"] == {"value": 8, "max": 6, "pass": False}
    c2[44:] = MOVING
    assert pace.picture(c2, ep)["card_motion_f"]["pass"] is True


def test_each_gag_moves_on_its_own_and_the_worst_gag_decides():
    ep = _episode(_shot("a1", 60, "g01"), _shot("b1", 60, "g02"))
    c2 = np.full(120, MOVING)
    c2[70:100] = 0.0
    out = pace.picture(c2, ep)["gag_motion_share"]
    assert out["value"] == pytest.approx(0.5)
    assert out["gags"] == {"g01": 1.0, "g02": 0.5}
    assert out["pass"] is False


def _faces(*pairs):
    return [{"role": "lil_bro", "faces": [{"key": k, "at": at} for k, at in pairs]}]


def test_shot_criteria_come_from_the_episode_cut():
    ep = _episode(
        _shot("s1", 84, camera="wide", inserts=[{"type": "pov_card", "at": 0, "frames": 39}]),
        _shot("s2", 36, camera="face_xcu", impulses=[{"kind": "punch_in", "at": 4}, {"kind": "push", "at": 20}]),
        _shot("s3", 100, camera="wide"),
        _shot("s4", 30, camera="face_xcu", impulse={"kind": "shake", "at": 6},
              cast=_faces(("neutral", 0), ("shocked", 4))),
        _shot("c-01", 210, camera="wide", hold="end screen space"),
    )
    out = pace.shots(ep)
    assert out["median_shot_s"] == {"value": 2.8, "min": 1.1, "max": 1.5, "pass": False}
    assert out["long_shot_share"]["value"] == pytest.approx(0.6)
    assert out["shots_over_max"]["value"] == 1 and out["shots_over_max"]["shots"] == ["s3"]
    assert out["impulses_per_shot"] == {"value": 0.6, "min": 0.5, "pass": True}
    assert out["wide_share"]["value"] == pytest.approx(0.6) and out["wide_share"]["pass"] is False
    assert out["pov_card_frames"]["value"] == [39] and out["pov_card_frames"]["pass"] is True
    assert out["end_face_f"]["gags"] == {"g01": 26} and out["end_face_f"]["pass"] is True


def test_a_card_shot_may_run_its_card_plus_45_frames():
    card = [{"type": "pov_card", "at": 0, "frames": 45}]
    assert pace.shots(_episode(_shot("s1", 90, inserts=card)))["shots_over_max"]["value"] == 0
    assert pace.shots(_episode(_shot("s1", 96, inserts=card)))["shots_over_max"]["shots"] == ["s1"]


RATE = 22050


def _noise(seconds, amp, seed=0):
    return (np.random.default_rng(seed).standard_normal(int(seconds * RATE)) * amp).astype(np.float32)


def _cue(kind, shot, at, **extra):
    return {"ref": f"@sfx/{kind}", "kind": kind, "shot": shot, "at": at, **extra}


def _sheet(*cues, **extra):
    return {"schema": "cf-rbx-sound/2", "fps": 30, "cues": list(cues), **extra}


def test_a_cue_is_audible_when_it_lifts_the_mix_three_db_over_the_bed():
    x = _noise(3.0, 0.05)
    x[RATE:RATE + RATE // 10] *= 3.2
    x[2 * RATE:2 * RATE + RATE // 10] *= 1.2
    ep = _episode(_shot("s1", 90))
    sheet = _sheet(_cue("bed", "s1", 0, dur=3.0), _cue("hit", "s1", 30), _cue("hit", "s1", 60))
    out = pace.sound(x, RATE, sheet, ep)
    assert out["audible_share"]["value"] == pytest.approx(0.5)
    assert out["audible_share"]["pass"] is False
    assert out["audible_per_min"]["value"] == pytest.approx(20.0)
    loud, buried = out["audible_share"]["rise_db"]
    assert loud == pytest.approx(10.1, abs=1.5) and buried < 3


def test_hit_density_gaps_and_interjections_come_from_the_cue_sheet():
    ep = _episode(_shot("s1", 900, "g01"), _shot("s2", 900, "g02"))
    cues = [_cue("hit", "s1", at) for at in (0, 5, 10, 15, 20)]
    cues += [_cue("interjection", "s1", 30 + 30 * k) for k in range(16)]
    cues += [_cue("hit", "s1", at) for at in range(500, 900, 40) if not 700 < at < 790]
    cues += [_cue("hit", "s1", 790)]
    cues += [_cue("interjection", "s2", 0), _cue("interjection", "s2", 60)]
    cues += [_cue("hit", "s2", at) for at in range(200, 900, 40)]
    sheet = _sheet(*cues, silence=[{"from": {"shot": "s2", "at": 0}, "until": {"shot": "s2", "at": 200}}])
    out = pace.sound(_noise(60.0, 0.05), RATE, sheet, ep)
    assert out["hits_per_min"]["value"] == [len(cues), len(cues)]
    assert out["hits_per_s_max"] == {"value": 5, "max": 4, "pass": False}
    assert out["max_hit_gap_s"]["value"] == pytest.approx(3.0)
    assert out["max_hit_gap_s"]["gaps"] == [[700 / 30, 790 / 30]]
    assert out["interjections_per_min"] == {"value": 18.0, "min": 15, "pass": True}
    assert out["interjections_per_gag"]["gags"] == {"g01": 16, "g02": 2}
    assert out["interjections_per_gag"]["pass"] is False


def test_the_bed_changes_where_a_new_song_or_a_jump_in_it_starts():
    ep = _episode(_shot("s1", 450))
    sheet = _sheet(_cue("bed", "s1", 0, src_start=1.0, dur=2.0), _cue("bed", "s1", 60, src_start=3.0, dur=2.0),
                   _cue("bed", "s1", 120, dur=6.0), _cue("bed", "s1", 300, dur=5.0))
    out = pace.sound(_noise(15.0, 0.05), RATE, sheet, ep)["bed_segment_median_s"]
    assert out == {"value": 5.0, "max": 5, "pass": True, "segments_s": [4.0, 6.0, 5.0]}


def test_a_silent_second_is_dead_air_unless_the_sheet_marks_it():
    x = _noise(10.0, 0.05)
    x[4 * RATE:5 * RATE] = 0.0
    ep = _episode(_shot("s1", 300))
    out = pace.sound(x, RATE, _sheet(), ep)
    assert out["dead_air_runs"]["value"] == 1 and out["dead_air_runs"]["pass"] is False
    assert out["dead_air_share"]["value"] == pytest.approx(0.1, abs=0.03)
    assert out["bed_present"]["value"] == pytest.approx(0.9, abs=0.05) and out["bed_present"]["pass"] is False
    marked = _sheet(silence=[{"from": {"shot": "s1", "at": 115}, "until": {"shot": "s1", "at": 155}}])
    assert pace.sound(x, RATE, marked, ep)["dead_air_runs"]["value"] == 0


def test_a_bed_far_under_the_hits_is_too_quiet():
    x = _noise(10.0, 0.005)
    for k in range(20):
        x[k * RATE // 2:k * RATE // 2 + RATE // 15] = _noise(1 / 15, 0.5, seed=k)[:RATE // 15]
    ep = _episode(_shot("s1", 300))
    level = pace.sound(x, RATE, _sheet(), ep)["bed_level_db"]
    assert level["value"] < -15.5 and level["pass"] is False
    assert pace.sound(_noise(10.0, 0.05), RATE, _sheet(), ep)["bed_level_db"]["pass"] is True


needs_ffmpeg = pytest.mark.skipif(not Path(render_check.FFMPEG).exists(), reason="ffmpeg is not installed")


def _ff(*args):
    subprocess.run([render_check.FFMPEG, "-v", "error", "-y", *args], check=True)


@needs_ffmpeg
def test_cli_pace_measures_the_latest_cut_of_a_video_folder_and_fails_what_misses(tmp_path, capsys):
    video = tmp_path / "ep"
    video.mkdir()
    _ff("-f", "lavfi", "-i", "testsrc=s=320x180:r=30:d=2", "-pix_fmt", "yuv420p", str(video / "ep-v01.mp4"))
    _ff("-f", "lavfi", "-i", "color=c=gray:s=640x360:r=30:d=2", "-f", "lavfi", "-i", "anoisesrc=d=2:a=0.1",
        "-shortest", "-pix_fmt", "yuv420p", str(video / "ep-v02.mp4"))
    _ff("-f", "lavfi", "-i", "anoisesrc=d=2:a=0.1", "-ar", "48000", "-ac", "2", str(video / "mix-v02.wav"))
    ep = _episode(_shot("s1", 30, camera="wide"), _shot("s2", 30, camera="face_xcu"))
    (video / "episode.json").write_text(json.dumps({**ep, "schema": "cf-rbx-episode/2"}))
    (video / "sound.json").write_text(json.dumps(_sheet(_cue("hit", "s1", 0), _cue("hit", "s2", 10))))
    out = tmp_path / "pace.json"
    assert main(["pace", str(video), "--out", str(out)]) == 1
    report = json.loads(out.read_text())
    assert Path(report["video"]).name == "ep-v02.mp4" and Path(report["mix"]).name == "mix-v02.wav"
    pic, snd = report["picture"], report["sound"]
    assert pic["size"] == {"value": [640, 360], "expected": [3840, 2160], "pass": False}
    assert pic["fps"]["value"] == 30
    assert pic["length_s"]["value"] == pytest.approx(2.0) and pic["length_s"]["pass"] is False
    assert pic["motion_share"]["value"] == pytest.approx(0.0, abs=0.07)
    assert snd["hits_per_s_max"]["value"] == 1
    assert "lufs" in snd and "true_peak_db" in snd
    assert "motion_share" in report["failed"] and report["pass"] is False
    assert "FAIL motion_share" in capsys.readouterr().out


def test_validate_problems_fail_the_gate_and_warnings_are_counted_as_info(tmp_path, monkeypatch):
    from cf.rbx import episode, timing

    found = episode.Findings(problems=[], warnings=["shots[2] s03: one-shot frozen 20 frames"])
    monkeypatch.setattr(episode, "check_path", lambda path: found)
    monkeypatch.setattr(timing, "check_timing", lambda doc: [])
    monkeypatch.setattr(episode, "load", lambda path: {})
    out = pace.validation(tmp_path / "episode.json")
    assert out["value"] == {"problems": 0, "warnings": 1} and out["pass"] is True
    assert out["lines"] == ["WARN shots[2] s03: one-shot frozen 20 frames"]
    found.problems.append("shots[0]: missing field 'id'")
    assert pace.validation(tmp_path / "episode.json")["pass"] is False


def _two_gags(video):
    noise = "nullsrc=s=320x180:r=30:d=1,geq=lum=random(1)*255:cb=128:cr=128"
    _ff("-f", "lavfi", "-i", "color=c=gray:s=320x180:r=30:d=1", "-f", "lavfi", "-i", noise,
        "-filter_complex", "[0:v][1:v]concat=n=2:v=1[v]", "-map", "[v]", "-pix_fmt", "yuv420p",
        str(video / "ep-v01.mp4"))
    ep = _episode(_shot("a1", 30, "g01", camera="wide"), _shot("b1", 12, "g02", camera="face_xcu"),
                  _shot("b2", 18, "g02", camera="face_xcu"))
    (video / "episode.json").write_text(json.dumps({**ep, "schema": "cf-rbx-episode/2"}))
    return ep


@needs_ffmpeg
def test_cli_pace_skips_the_sound_of_a_silent_pilot_and_says_why(tmp_path, capsys):
    video = tmp_path / "ep"
    video.mkdir()
    _two_gags(video)
    out = tmp_path / "pace.json"
    main(["pace", str(video), "--out", str(out)])
    report = json.loads(out.read_text())
    assert report["sound"] == {} and "no audio stream" in report["sound_skipped"]
    assert "SKIP sound: " in capsys.readouterr().out
    _ff("-i", str(video / "ep-v01.mp4"), "-f", "lavfi", "-i", "anoisesrc=d=2:a=0.1", "-shortest", "-c:v", "copy",
        str(video / "ep-v02.mp4"))
    main(["pace", str(video), "--no-sound", "--out", str(out)])
    report = json.loads(out.read_text())
    assert report["sound"] == {} and "--no-sound" in report["sound_skipped"]


@needs_ffmpeg
@pytest.mark.parametrize("cut", ["episode", "chapter"])
def test_cli_pace_chapter_measures_one_gag_from_the_whole_cut_or_its_own(tmp_path, cut):
    video = tmp_path / "ep"
    video.mkdir()
    _two_gags(video)
    if cut == "chapter":
        _ff("-i", str(video / "ep-v01.mp4"), "-vf", "trim=start_frame=30,setpts=PTS-STARTPTS", "-pix_fmt",
            "yuv420p", str(video / "ep-v02.mp4"))
    out = tmp_path / "pace.json"
    main(["pace", str(video), "--no-sound", "--chapter", "g02", "--out", str(out)])
    pic = json.loads(out.read_text())["picture"]
    assert pic["motion_share"]["value"] > 0.9
    assert list(pic["gag_motion_share"]["gags"]) == ["g02"]
    assert pic["median_shot_s"]["value"] == pytest.approx(0.5)
    assert pic["wide_share"]["value"] == 0
    assert "pass" not in pic["length_s"] and pic["length_s"]["skipped"] == "--chapter g02"


@needs_ffmpeg
def test_cli_pace_chapter_measures_loudness_on_that_chapter_only(tmp_path):
    video = tmp_path / "ep"
    video.mkdir()
    _two_gags(video)
    _ff("-f", "lavfi", "-i", "anoisesrc=d=1:a=0.5:c=pink", "-f", "lavfi", "-i", "anoisesrc=d=1:a=0.02:c=pink",
        "-filter_complex", "[0:a][1:a]concat=n=2:v=0:a=1[a]", "-map", "[a]", "-ar", "48000", "-ac", "2",
        str(video / "mix-v01.wav"))
    whole, gag = tmp_path / "whole.json", tmp_path / "gag.json"
    main(["pace", str(video), "--out", str(whole)])
    main(["pace", str(video), "--chapter", "g02", "--out", str(gag)])
    whole_lufs = json.loads(whole.read_text())["sound"]["lufs"]["value"]
    gag_lufs = json.loads(gag.read_text())["sound"]["lufs"]["value"]
    assert gag_lufs < whole_lufs - 20


@needs_ffmpeg
def test_cli_pace_chapter_refuses_a_mix_that_is_neither_the_episode_nor_the_chapter_long(tmp_path, capsys):
    video = tmp_path / "ep"
    video.mkdir()
    _two_gags(video)
    _ff("-f", "lavfi", "-i", "anoisesrc=d=1.5:a=0.1", "-ar", "48000", "-ac", "2", str(video / "mix-v01.wav"))
    assert main(["pace", str(video), "--chapter", "g02", "--out", str(tmp_path / "pace.json")]) == 2
    assert "mix-v01.wav" in capsys.readouterr().out
    assert not (tmp_path / "pace.json").exists()


def test_final_size_is_twice_the_long_canvas_and_a_preview_is_named():
    from cf.rbx.pace import size_criterion

    assert size_criterion(3840, 2160, None) == {"value": [3840, 2160], "expected": [3840, 2160], "pass": True}
    preview = size_criterion(1920, 1080, None)
    assert preview["pass"] is False and "preview" in preview["note"]
