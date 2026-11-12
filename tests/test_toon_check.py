import json

from cf.toon import check


def reference(**over) -> dict:
    doc = {
        "schema": "cf-bench-reference/1",
        "fps": 30,
        "end_f": 300,
        "cuts_f": [100, 200],
        "soft_cuts_f": [],
        "vo": [],
        "captions": [],
    }
    doc.update(over)
    return doc


def timeline(shots: list[int], lines: list[tuple[str, int, int]] = (), captions: list[tuple[str, int]] = ()) -> dict:
    starts = [0]
    for dur in shots:
        starts.append(starts[-1] + dur)
    return {
        "fps": 30,
        "duration_f": starts[-1],
        "shots": [{"id": f"s{n:02d}", "record_f": s, "dur_f": d} for n, (s, d) in enumerate(zip(starts, shots), 1)],
        "lines": [{"id": f"x.l{n}", "text": t, "record_f": r, "dur_f": d} for n, (t, r, d) in enumerate(lines, 1)],
        "captions": [{"id": f"x.c{n}", "text": t, "record_f": r, "dur_f": 20} for n, (t, r) in enumerate(captions, 1)],
    }


def rows_of(rows: list[dict], kind: str) -> list[dict]:
    return [r for r in rows if r["kind"] == kind]


def test_exact_and_one_off_cuts_pass_two_off_fails():
    ref = reference(cuts_f=[100, 200, 250])
    rows = rows_of(check.gap(ref, timeline([100, 101, 51, 48])), "cut")
    assert [(r["ref_f"], r["ours_f"], r["delta_f"], r["status"]) for r in rows] == [
        (100, 100, 0, "pass"),
        (200, 201, 1, "pass"),
        (250, 252, 2, "fail"),
    ]


def test_soft_cut_allows_three():
    ref = reference(cuts_f=[100, 200], soft_cuts_f=[200])
    rows = rows_of(check.gap(ref, timeline([98, 105, 97])), "cut")
    assert [(r["ref_f"], r["delta_f"], r["tol_f"], r["status"]) for r in rows] == [
        (100, -2, 1, "fail"),
        (200, 3, 3, "pass"),
    ]
    rows = rows_of(check.gap(ref, timeline([100, 104, 96])), "cut")
    assert rows[1]["status"] == "fail"


def test_vo_start_within_four_frames():
    ref = reference(vo=[
        {"n": 1, "text": "When the kettle sings at noon,", "start_f": 4, "end_f": 60},
        {"n": 2, "text": "keep the lid on tight.", "start_f": 90, "end_f": 118},
    ])
    lines = [("When the kettle sings at noon,", 8, 56), ("Keep the lid on tight.", 95, 23)]
    rows = rows_of(check.gap(ref, timeline([300], lines)), "vo")
    assert [(r["ref_f"], r["ours"], r["ours_f"], r["delta_f"], r["status"]) for r in rows] == [
        (4, "x.l1", 8, 4, "pass"),
        (90, "x.l2", 95, 5, "fail"),
    ]


def test_merged_line_matches_its_first_segment():
    ref = reference(vo=[
        {"n": 7, "text": "Mira's first plan is to walk down to", "start_f": 10, "end_f": 56},
        {"n": 8, "text": "the pier and count every boat.", "start_f": 56, "end_f": 92},
        {"n": 9, "text": "Wait.", "start_f": 100, "end_f": 118},
    ])
    lines = [("Mira's first plan is to walk down to the pier and count every boat.", 11, 82),
             ("Wait.", 100, 18)]
    rows = rows_of(check.gap(ref, timeline([300], lines)), "vo")
    assert [(r["item"], r["ours"], r["ours_f"], r["status"]) for r in rows] == [
        ("vo 7", "x.l1", 11, "pass"),
        ("vo 8", "x.l1", None, "merged"),
        ("vo 9", "x.l2", 100, "pass"),
    ]


def test_line_running_into_the_next_fails():
    ref = reference(vo=[
        {"n": 1, "text": "Keep the lid on tight.", "start_f": 10, "end_f": 40},
        {"n": 2, "text": "Wait.", "start_f": 50, "end_f": 68},
    ])
    rows = rows_of(check.gap(ref, timeline([300], [("Keep the lid on tight.", 10, 40), ("Wait.", 50, 18)])), "vo")
    assert [r["status"] for r in rows] == ["pass", "pass"]
    rows = rows_of(check.gap(ref, timeline([300], [("Keep the lid on tight.", 10, 43), ("Wait.", 50, 18)])), "vo")
    assert [r["status"] for r in rows] == ["fail", "pass"]
    assert "x.l2" in rows[0]["note"] and "3" in rows[0]["note"]


def test_rows_after_end_f_are_marked_extended():
    ref = reference(
        end_f=100,
        cuts_f=[60],
        vo=[
            {"n": 1, "text": "That is where the gulls sleep all winter.", "start_f": 10, "end_f": 58},
            {"n": 2, "text": "Later,", "start_f": 70, "end_f": 74},
            {"n": 3, "text": "Mira paints for half an hour", "start_f": 86, "end_f": 136},
        ],
        captions=[
            {"text": "THAT IS WHERE", "start_f": 16, "end_f": 40},
            {"text": "LATER, MIRA PAINTS", "start_f": 90, "end_f": 110},
        ],
    )
    lines = [("That is where the gulls sleep all winter.", 10, 48),
             ("Later, Mira paints for half an hour.", 70, 70)]
    caps = [("THAT IS", 12), ("WHERE THE GULLS", 30), ("LATER", 70), ("MIRA PAINTS", 92)]
    rows = check.gap(ref, timeline([60, 150], lines, caps))
    assert [(r["item"], r["status"]) for r in rows_of(rows, "vo")] == [
        ("vo 1", "pass"), ("vo 2", "pass"), ("vo 3", "extended"),
    ]
    assert [(r["ref_f"], r["ours_f"], r["delta_f"], r["status"]) for r in rows_of(rows, "caption")] == [
        (16, 12, -4, "info"), (90, 92, 2, "extended"),
    ]
    count = rows_of(rows, "caption count")[0]
    assert (count["ref_f"], count["ours_f"], count["status"]) == (2, 4, "info")
    assert not check.failed(rows)


def test_cli_writes_gap_md_and_exits_1_on_a_failed_row(tmp_path, capsys):
    (tmp_path / "reference").mkdir()
    (tmp_path / "toon").mkdir()
    ref = reference(cuts_f=[100], vo=[{"n": 1, "text": "Wait.", "start_f": 120, "end_f": 138}])
    (tmp_path / "reference" / "reference.json").write_text(json.dumps(ref))
    (tmp_path / "toon" / "timeline.json").write_text(json.dumps(timeline([100, 200], [("Wait.", 121, 18)])))
    assert check.main([str(tmp_path)]) == 0
    md = (tmp_path / "reference" / "gap.md").read_text()
    assert "| cut |" in md and "| vo 1 |" in md
    assert json.loads((tmp_path / "reference" / "gap.json").read_text())["failed"] == 0
    assert "vo 1" in capsys.readouterr().out

    (tmp_path / "toon" / "timeline.json").write_text(json.dumps(timeline([102, 198], [("Wait.", 121, 18)])))
    assert check.main([str(tmp_path)]) == 1
    doc = json.loads((tmp_path / "reference" / "gap.json").read_text())
    assert doc["failed"] == 1
    assert [r["status"] for r in doc["rows"] if r["kind"] == "cut"] == ["fail"]
    assert "| fail |" in (tmp_path / "reference" / "gap.md").read_text()


def test_items_after_a_planned_shift_are_compared_shifted_and_say_so():
    ref = reference(
        cuts_f=[100, 200],
        vo=[
            {"n": 1, "text": "The kettle hums.", "start_f": 50, "end_f": 80},
            {"n": 2, "text": "Nobody answers.", "start_f": 210, "end_f": 240},
        ],
        captions=[{"text": "NOBODY ANSWERS", "start_f": 212, "end_f": 240}],
        shifts=[{"at_f": 150, "by_f": 30, "note": "s02 lengthened for its line"}],
    )
    lines = [("The kettle hums.", 50, 30), ("Nobody answers.", 241, 30)]
    rows = check.gap(ref, timeline([100, 130, 70], lines, [("NOBODY ANSWERS", 242)]))
    cuts = rows_of(rows, "cut")
    assert [(r["ref_f"], r["shift_f"], r["ours_f"], r["delta_f"], r["status"]) for r in cuts] == [
        (100, 0, 100, 0, "pass"),
        (200, 30, 230, 0, "pass"),
    ]
    assert "shifted +30" in cuts[1]["note"] and cuts[0]["note"] == ""
    vo = rows_of(rows, "vo")
    assert [(r["shift_f"], r["delta_f"], r["status"]) for r in vo] == [(0, 0, "pass"), (30, 1, "pass")]
    assert rows_of(rows, "caption")[0]["delta_f"] == 0
