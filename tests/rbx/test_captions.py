import json
from pathlib import Path

from cf.rbx import captions, narration

WORLD = Path(__file__).resolve().parent / "fixtures" / "world"


def _blocks(text):
    out = []
    for block in text.strip().split("\n\n"):
        n, times, *rows = block.split("\n")
        out.append((int(n), times, rows))
    return out


def _clock(text, step_f=10, gap_f=2):
    words, at = [], 0
    for w in text.split():
        words.append((w, at, at + step_f))
        at += step_f + gap_f
    return narration.Clock(lines={"L1": {"start_f": 0, "end_f": at, "words": words}}), {
        "lines": [{"id": "L1", "text": text}]}


def test_srt_has_one_cue_per_short_line_in_its_written_form_and_a_tag_cue_over_each_slot():
    doc = json.loads((WORLD / "episode.json").read_text(encoding="utf-8"))
    script = json.loads((WORLD / "vo-lines-en.json").read_text(encoding="utf-8"))
    text = captions.srt(narration.resolve(doc, WORLD), script, 30)
    assert text == ("1\n00:00:00,267 --> 00:00:01,900\nIn this world, nobody talks.\n\n"
                    "2\n00:00:02,167 --> 00:00:02,767\n[vine boom]\n\n"
                    "3\n00:00:03,033 --> 00:00:04,167\n\"Huh\" means \"how much?\"\n")


def test_a_long_line_breaks_at_punctuation_into_cues_of_two_balanced_rows_of_42():
    clock, script = _clock("When you walk into the bakery, the baker stares at you, and you have to stare back "
                           "until somebody blinks first.", step_f=6, gap_f=1)
    cues = _blocks(captions.srt(clock, script, 30))
    assert [rows for _, _, rows in cues] == [
        ["When you walk into the bakery,", "the baker stares at you,"],
        ["and you have to stare back", "until somebody blinks first."]]
    assert cues[0][1] == "00:00:00,000 --> 00:00:02,533"
    assert cues[1][1] == "00:00:02,567 --> 00:00:04,867"


def test_a_cue_lasts_at_most_five_seconds():
    clock, script = _clock("one two three four five six seven eight nine ten", step_f=20, gap_f=4)
    cues = _blocks(captions.srt(clock, script, 30))
    assert [rows for _, _, rows in cues] == [["one two three four five six"], ["seven eight nine ten"]]
    assert cues[0][1] == "00:00:00,000 --> 00:00:04,667"


def test_a_written_form_with_other_words_than_the_take_spreads_over_its_words():
    clock, script = _clock("Duke Nukem three D shipped.")
    script["lines"][0]["text"] = "Duke Nukem 3D shipped."
    (cue,) = _blocks(captions.srt(clock, script, 30))
    assert cue == (1, "00:00:00,000 --> 00:00:01,933", ["Duke Nukem 3D shipped."])


def test_cli_srt_writes_the_episode_srt_beside_it(tmp_path, capsys):
    import shutil

    from cf.rbx import __main__ as cli

    video = tmp_path / "world"
    shutil.copytree(WORLD, video)
    assert cli.main(["srt", str(video)]) == 0
    out = video / "world.en.srt"
    assert capsys.readouterr().out.strip() == str(out)
    assert out.read_text(encoding="utf-8").startswith("1\n00:00:00,267 --> 00:00:01,900\nIn this world")
    assert cli.main(["srt", str(video), "--words", str(tmp_path / "none.json")]) == 1
    assert "does not exist" in capsys.readouterr().out
