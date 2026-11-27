import json
import shutil
from pathlib import Path

import pytest

from cf.rbx import __main__ as cli
from cf.rbx import narration

WORLD = Path(__file__).resolve().parent / "fixtures" / "world"


@pytest.fixture
def doc():
    return json.loads((WORLD / "episode.json").read_text(encoding="utf-8"))


def frames(clock):
    return {sid: shot[1] for sid, shot in clock.shots.items()}


def test_clock_retimes_fish_to_eleven(doc):
    fish = narration.resolve(doc, WORLD)
    eleven = narration.resolve(doc, WORLD, WORLD / "words-eleven.json")
    assert fish.problems == [] and eleven.problems == []
    assert fish.shots == {"s01": (0, 35, True), "s02": (35, 20, True), "s03": (55, 10, False),
                          "s04": (65, 14, True), "s05": (79, 36, True), "s06": (115, 14, True),
                          "s07": (129, 12, False)}
    assert eleven.shots == {"s01": (0, 30, True), "s02": (30, 19, True), "s03": (49, 10, False),
                            "s04": (59, 14, True), "s05": (73, 34, True), "s06": (107, 15, True),
                            "s07": (122, 12, False)}
    assert (fish.end_f, eleven.end_f) == (141, 134)


def test_clock_lays_line_windows_and_slots_end_to_end(doc):
    clock = narration.resolve(doc, WORLD)
    l01, l02 = clock.lines["L01"], clock.lines["L02"]
    assert (l01["start_f"], l01["end_f"], l01["src_from_f"], l01["src_to_f"]) == (6, 61, 1, 56)
    assert l01["file"] == "audio/vo-fish/L01.wav"
    assert l01["words"][3] == ("nobody", 35, 45)
    assert clock.slots["m01"] == {"start_f": 65, "end_f": 83, "ref": "@sfx/vine-boom-sound-effect-kt89xiq",
                                  "tag": "vine boom", "kind": "hit"}
    assert (l02["start_f"], l02["end_f"], l02["src_from_f"], l02["src_to_f"]) == (89, 129, 0, 40)
    assert l02["words"][-1] == ("much?", 115, 125)


def test_clock_deterministic(doc):
    a, b = narration.resolve(doc, WORLD), narration.resolve(json.loads(json.dumps(doc)), WORLD)
    assert a == b


def test_a_stale_line_or_unknown_word_is_a_problem_and_leaves_no_shots(doc, tmp_path):
    for name in ("vo-lines-en.json", "words-fish.json"):
        shutil.copy(WORLD / name, tmp_path / name)
    script = json.loads((tmp_path / "vo-lines-en.json").read_text(encoding="utf-8"))
    script["lines"][1]["say"] = "Huh means how many?"
    (tmp_path / "vo-lines-en.json").write_text(json.dumps(script), encoding="utf-8")
    clock = narration.resolve(doc, tmp_path)
    assert clock.shots == {}
    assert clock.problems == ["narration line L02: the words file is stale (the line's text changed); align its take "
                              "again"]
    doc["shots"][1]["cut"] = {"line": "L01", "word": "everybody"}
    assert narration.resolve(doc, WORLD).problems == ["cut word 'everybody' (nth 1) is not in line L01 (0 found)"]


def test_a_flexible_shot_under_min_shot_f_is_a_problem(doc):
    doc["shots"][4]["cut"] = {"slot": "m01", "offset_f": 6}
    clock = narration.resolve(doc, WORLD)
    assert clock.shots == {}
    assert clock.problems == ["shots[3] s04: the narration clock gives it 6 frames, under min_shot_f 8; move its cut "
                              "or the next one"]


def test_a_missing_words_file_is_a_problem(doc, tmp_path):
    clock = narration.resolve(doc, WORLD, tmp_path / "words.json")
    assert clock.problems == [f"narration words file {tmp_path / 'words.json'} does not exist"]


def _video(tmp_path):
    for p in WORLD.iterdir():
        shutil.copy(p, tmp_path / p.name)
    sheet = {"schema": "cf-rbx-sound/2", "fps": 30, "unplaced": [], "cues": [
        {"ref": "@sfx/bruh", "kind": "hit", "shot": "s01", "at": 4},
        {"ref": "@sfx/vine-boom-sound-effect-kt89xiq", "kind": "hit", "slot": "m01", "shot": "s04", "at": 0}]}
    (tmp_path / "sound.json").write_text(json.dumps(sheet, indent=1) + "\n", encoding="utf-8")
    return tmp_path


def test_write_sets_shot_frames_and_slot_cues(tmp_path):
    video = _video(tmp_path)
    doc = json.loads((video / "episode.json").read_text(encoding="utf-8"))
    narration.write(video / "episode.json", narration.resolve(doc, video, video / "words-eleven.json"),
                    video / "sound.json")
    after = json.loads((video / "episode.json").read_text(encoding="utf-8"))
    assert [s["frames"] for s in after["shots"]] == [30, 19, 10, 14, 34, 15, 12]
    assert after == {**doc, "shots": [dict(s, frames=n) for s, n in zip(doc["shots"], [30, 19, 10, 14, 34, 15, 12])]}
    cues = json.loads((video / "sound.json").read_text(encoding="utf-8"))["cues"]
    assert cues[0] == {"ref": "@sfx/bruh", "kind": "hit", "shot": "s01", "at": 4}
    assert (cues[1]["shot"], cues[1]["at"]) == ("s04", 0)
    doc["shots"][3]["cut"] = {"slot": "m01", "offset_f": -3}
    narration.write(video / "episode.json", narration.resolve(doc, video, video / "words-eleven.json"),
                    video / "sound.json")
    cues = json.loads((video / "sound.json").read_text(encoding="utf-8"))["cues"]
    assert (cues[1]["shot"], cues[1]["at"]) == ("s04", 3)


def test_clock_round_trip(tmp_path):
    video = _video(tmp_path)
    doc = json.loads((video / "episode.json").read_text(encoding="utf-8"))
    fish = narration.resolve(doc, video)
    eleven = narration.resolve(doc, video, video / "words-eleven.json")
    narration.write(video / "episode.json", fish, video / "sound.json")
    first = (video / "episode.json").read_bytes(), (video / "sound.json").read_bytes()
    narration.write(video / "episode.json", eleven, video / "sound.json")
    assert (video / "episode.json").read_bytes() != first[0]
    narration.write(video / "episode.json", fish, video / "sound.json")
    assert ((video / "episode.json").read_bytes(), (video / "sound.json").read_bytes()) == first


def test_clock_cli_prints_the_shots_and_writes_them(tmp_path, capsys):
    video = _video(tmp_path)
    before = (video / "episode.json").read_bytes()
    assert cli.main(["clock", str(video), "--words", str(video / "words-eleven.json")]) == 0
    out = capsys.readouterr().out.splitlines()
    assert out[0].split() == ["s01", "0", "30", "cut", "(was", "35)"]
    assert out[2].split() == ["s03", "49", "10", "fixed"]
    assert out[-1] == "134 frames, 4.47 s"
    assert (video / "episode.json").read_bytes() == before
    assert cli.main(["clock", str(video), "--words", str(video / "words-eleven.json"), "--write"]) == 0
    assert [s["frames"] for s in json.loads((video / "episode.json").read_text())["shots"]] == [30, 19, 10, 14, 34,
                                                                                                15, 12]
    assert json.loads((video / "sound.json").read_text())["cues"][1]["at"] == 0
    assert "sound.json" in capsys.readouterr().out


def test_clock_cli_exits_1_on_a_problem(tmp_path, capsys):
    video = _video(tmp_path)
    assert cli.main(["clock", str(video), "--words", str(tmp_path / "none.json")]) == 1
    assert "does not exist" in capsys.readouterr().out


def test_clock_write_with_words_points_the_narration_at_that_take(tmp_path, capsys):
    from cf.rbx import episode

    video = _video(tmp_path)
    assert cli.main(["clock", str(video), "--words", str(video / "words-eleven.json"), "--write"]) == 0
    doc = json.loads((video / "episode.json").read_text(encoding="utf-8"))
    assert doc["narration"]["words"] == "words-eleven.json"
    assert episode.check_path(video, faces_manifest=tmp_path / "none.json").problems == []
    outside = tmp_path.parent / f"{tmp_path.name}-words.json"
    outside.write_bytes((WORLD / "words-fish.json").read_bytes())
    before = (video / "episode.json").read_bytes()
    capsys.readouterr()
    assert cli.main(["clock", str(video), "--words", str(outside), "--write"]) == 1
    assert "inside the Video folder" in capsys.readouterr().out
    assert (video / "episode.json").read_bytes() == before


def test_srt_refuses_a_take_the_cut_is_not_timed_to(tmp_path, capsys):
    video = _video(tmp_path)
    assert cli.main(["srt", str(video), "--words", str(video / "words-eleven.json")]) == 1
    assert "are not cut to these words" in capsys.readouterr().out
    assert cli.main(["srt", str(video), "--words", str(video / "words-fish.json")]) == 0
