import hashlib
import json
from pathlib import Path

from cf.toon import words


class FakeAligner:
    name = "fake-aligner 1"

    def __init__(self, script: dict[str, list[tuple[str, float, float]]] | None = None):
        self.script = script or {}
        self.calls: list[tuple[str, str]] = []

    def align(self, wav: Path, text: str) -> list[tuple[str, float, float]]:
        self.calls.append((Path(wav).name, text))
        if text in self.script:
            return self.script[text]
        return [(w, 0.25 * i, 0.25 * i + 0.2) for i, w in enumerate(text.split())]


def make_video(tmp_path: Path, shots: dict[str, list[dict]]) -> Path:
    toon = tmp_path / "video" / "toon"
    (toon / "vo").mkdir(parents=True)
    doc_shots = []
    for sid, lines in shots.items():
        for ln in lines:
            if ln.get("vo"):
                (toon / ln["vo"]).write_bytes(b"RIFF")
        doc_shots.append({"id": sid, "dur_f": 90, "lines": lines})
    doc = {"schema": "cf-episode/1", "id": "ep", "fps": 30, "scenes": [{"id": "sc01", "shots": doc_shots}]}
    (toon / "episode.json").write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
    return tmp_path / "video"


def line(text: str, vo: str | None) -> dict:
    return {"cast": "narrator", "text": text, "at_f": 0, "dur_f": 60, "vo": vo}


def read(video: Path) -> dict:
    return json.loads((video / "toon" / "vo" / "words.json").read_text())


def test_words_json_has_frames_per_word_from_the_start_of_the_file(tmp_path):
    video = make_video(tmp_path, {"s01": [line("Don't run to town.", "vo/s01.l1.wav")]})
    fake = FakeAligner({"Don't run to town.": [("Don't", 0.10, 0.31), (" run", 0.34, 0.52), ("to", 0.52, 0.6),
                                                ("town.", 0.61, 1.02)]})
    assert words.run(video, aligner=fake, out=[].append) == 0
    doc = read(video)
    assert doc["schema"] == "cf-toon-words/1"
    assert doc["episode"] == "ep"
    assert doc["fps"] == 30
    assert doc["aligner"] == "fake-aligner 1"
    entry = doc["lines"]["s01.l1"]
    assert entry["file"] == "vo/s01.l1.wav"
    assert entry["text_sha"] == hashlib.sha256("Don't run to town.".encode()).hexdigest()
    assert entry["words"] == [{"w": "Don't", "at_f": 3, "end_f": 9}, {"w": "run", "at_f": 10, "end_f": 16},
                              {"w": "to", "at_f": 16, "end_f": 18}, {"w": "town.", "at_f": 18, "end_f": 31}]


def test_a_fresh_entry_is_kept_and_a_stale_one_is_aligned_again(tmp_path):
    video = make_video(tmp_path, {"s01": [line("One two.", "vo/a.wav")], "s02": [line("Three four.", "vo/b.wav")]})
    fake = FakeAligner()
    assert words.run(video, aligner=fake, out=[].append) == 0
    assert len(fake.calls) == 2

    ep_path = video / "toon" / "episode.json"
    ep = json.loads(ep_path.read_text())
    ep["scenes"][0]["shots"][1]["lines"][0]["text"] = "Three five."
    ep_path.write_text(json.dumps(ep), encoding="utf-8")
    (video / "toon" / "vo" / "c.wav").write_bytes(b"RIFF")
    ep["scenes"][0]["shots"][0]["lines"][0]["vo"] = "vo/c.wav"
    ep_path.write_text(json.dumps(ep), encoding="utf-8")

    rows: list[str] = []
    again = FakeAligner()
    assert words.run(video, aligner=again, out=rows.append) == 0
    assert sorted(again.calls) == [("b.wav", "Three five."), ("c.wav", "One two.")]
    assert [w["w"] for w in read(video)["lines"]["s02.l1"]["words"]] == ["Three", "five."]

    third = FakeAligner()
    rows = []
    assert words.run(video, aligner=third, out=rows.append) == 0
    assert third.calls == []
    assert any("s01.l1" in r and "cached" in r for r in rows)


def test_stale_reports_each_line_whose_file_or_text_changed(tmp_path):
    video = make_video(tmp_path, {"s01": [line("One two.", "vo/a.wav"), line("Three.", "vo/b.wav")]})
    words.run(video, aligner=FakeAligner(), out=[].append)
    ep_path = video / "toon" / "episode.json"
    ep = json.loads(ep_path.read_text())
    ep["scenes"][0]["shots"][0]["lines"][1]["text"] = "Four."
    ep_path.write_text(json.dumps(ep), encoding="utf-8")
    assert words.stale(video) == ["s01.l2"]


def test_a_word_count_mismatch_fails_that_line_by_id_and_keeps_the_others(tmp_path):
    video = make_video(tmp_path, {"s01": [line("One two three.", "vo/a.wav")], "s02": [line("Four.", "vo/b.wav")]})
    fake = FakeAligner({"One two three.": [("One", 0.0, 0.2), ("twothree.", 0.3, 0.8)]})
    rows: list[str] = []
    assert words.run(video, aligner=fake, out=rows.append) == 1
    doc = read(video)
    assert "s01.l1" not in doc["lines"]
    assert "s02.l1" in doc["lines"]
    assert any(r.startswith("s01.l1") and "failed" in r and "2 words" in r and "3" in r for r in rows)


def test_times_that_go_backwards_fail_the_line(tmp_path):
    video = make_video(tmp_path, {"s01": [line("One two.", "vo/a.wav")]})
    fake = FakeAligner({"One two.": [("One", 0.5, 0.7), ("two.", 0.2, 0.4)]})
    rows: list[str] = []
    assert words.run(video, aligner=fake, out=rows.append) == 1
    assert "s01.l1" not in read(video)["lines"]
    assert any(r.startswith("s01.l1") and "not monotonic" in r for r in rows)


def test_only_aligns_the_named_lines_and_keeps_the_other_entries(tmp_path):
    video = make_video(tmp_path, {"s01": [line("One.", "vo/a.wav")], "s02": [line("Two.", "vo/b.wav")]})
    words.run(video, aligner=FakeAligner(), out=[].append)
    (video / "toon" / "vo" / "words.json").write_text(
        json.dumps({**read(video), "lines": {**read(video)["lines"], "s02.l1": {"file": "x", "text_sha": "y",
                                                                                "words": []}}}))
    fake = FakeAligner()
    assert words.run(video, only=["s01.l1"], aligner=fake, out=[].append) == 0
    assert fake.calls == []
    assert read(video)["lines"]["s02.l1"]["file"] == "x"


def test_a_line_without_a_take_is_skipped_not_failed(tmp_path):
    video = make_video(tmp_path, {"s01": [line("One.", None)]})
    rows: list[str] = []
    assert words.run(video, aligner=FakeAligner(), out=rows.append) == 0
    assert read(video)["lines"] == {}
    assert any(r.startswith("s01.l1") and "no vo" in r for r in rows)


def test_an_unknown_only_id_stops_the_run(tmp_path):
    video = make_video(tmp_path, {"s01": [line("One.", "vo/a.wav")]})
    rows: list[str] = []
    assert words.run(video, only=["s09.l1"], aligner=FakeAligner(), out=rows.append) == 2
    assert any("s09.l1" in r for r in rows)
