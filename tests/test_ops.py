"""The record operations behind the answers. Each test names the wrong answer it prevents."""
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
import ops


def tables():
    d = pd.DataFrame({"ref": ["A1", "A1", "B2", " ", None, "C3"], "genus": ["Tilia", "Tilia", "Acer", "Acer", "Tilia", " "],
                      "h": ["10", "20", "x", "5", None, "15"]})
    e = pd.DataFrame({"ref": ["A1", "B2", "D4"]})
    t1, t2 = ops.Table("T1", "SRC_x", "", d), ops.Table("T2", "SRC_y", "", e)
    t1.numeric = ["h"]
    return [t1, t2]


def run(**op):
    return ops.execute(op, tables())


def test_blank_is_trim_aware():
    # A space-only cell counted as present would understate missing references (the guides' trim-aware rule).
    assert run(op="count_blank", table="T1", field="ref", where=[])["value"]["blank_or_null"] == 2


def test_records_vs_distinct_keys():
    # "counts mean records unless distinct keys are asked": a duplicate key must count twice as records, once as distinct.
    assert run(op="count", table="T1", field="none", where=["T1.ref == 'A1'"])["value"] == 2
    assert run(op="count_distinct", table="T1", field="ref", where=[])["value"] == 3


def test_most_common_ignores_blank_and_header():
    # The v2 Test failure: the column's own name came back as the most common value with a 100% share.
    top = run(op="most_common", table="T1", field="genus", where=[])["value"]["top"]
    assert top[0]["value"] == "Tilia" and top[0]["count"] == 3 and round(top[0]["percent_of_rows"], 2) == 50.0


def test_mean_skips_non_numeric():
    # A text cell coerced to 0 would drag the mean down: (10 + 20 + 5 + 15) / 4, not / 6.
    assert run(op="mean", table="T1", field="h", where=[])["value"]["value"] == 12.5


def test_only_in_first_both_directions():
    # A join check that reports one direction only misses keys present in the second file.
    v = run(op="only_in_first", table="T1", field="ref", where=[], table2="T2", field2="ref")["value"]
    assert (v["only_in_first"], v["only_in_second"], v["in_both"]) == (1, 1, 2)


def test_predicates_only_from_values_in_data():
    # A predicate on a value that does not occur would silently filter to zero rows and report 0.
    _, p = ops.candidate_predicates(tables(), "How many Tilia trees have reference A1?")   # (shown, allowed): the enum
    assert "T1.genus == 'Tilia'" in p and "T1.ref == 'A1'" in p and not any("Quercus" in x for x in p)


def test_file_name_is_not_a_value():
    # "tpo-groups.csv" matched the value 'group' and added a filter nobody asked for (dev10: 24 instead of 28).
    _, p = ops.candidate_predicates(tables(), "How many records in tilia-list.csv have reference A1?")
    assert "T1.genus == 'Tilia'" not in p and "T1.ref == 'A1'" in p


def test_value_must_match_a_whole_word():
    # "the groups CSV" must not filter on the value 'group' (a plural noun in the question is not a category).
    t = tables(); t[0].df.loc[0, "genus"] = "group"
    assert not any("'group'" in x for x in ops.candidate_predicates(t, "How many references are in the groups CSV?")[1])


def _files(tmp_path, monkeypatch, files):
    """Synthetic sources: {source_id: (file name, bytes)}; tools.path / tools.name read them instead of the manifest."""
    import tools
    paths = {}
    for sid, (name, data) in files.items():
        p = tmp_path / name; p.write_bytes(data); paths[sid] = (p, name)
    monkeypatch.setattr(tools, "path", lambda sid: paths[sid][0])
    monkeypatch.setattr(tools, "name", lambda sid: paths[sid][1])


def test_record_list_json_becomes_a_table(tmp_path, monkeypatch):
    # DLR.json / DCC.json (16k records each) were dropped by the GIS reader: 84 Test questions cite such a file.
    import json
    recs = [{"id": 1, "addr": {"town": "Dublin"}, "tags": ["a"]}, {"id": 2, "addr": {"town": "Cork"}, "tags": []},
            {"id": 3, "addr": {"town": "Dublin"}, "tags": ["b", "c"]}]
    _files(tmp_path, monkeypatch, {"SRC_r": ("records.json", json.dumps(recs).encode())})
    t = ops.case_tables(["SRC_r"])
    assert len(t) == 1 and len(t[0].df) == 3 and "addr.town" in t[0].df.columns
    assert ops.execute({"op": "count", "table": t[0].tid, "field": "none", "where": [f"{t[0].tid}.addr.town == 'Dublin'"]}, t)["value"] == 2


def test_metadata_dict_json_is_not_a_table(tmp_path, monkeypatch):
    # A metadata dict (CKAN result, DatasetMetadata) made into a one-row table would offer fields that are not data.
    import json
    _files(tmp_path, monkeypatch, {"SRC_m": ("metadata.json", json.dumps({"help": "x", "result": {"name": "y"}}).encode())})
    assert ops.records_json("SRC_m") is None


def test_gtfs_zip_members_become_tables(tmp_path, monkeypatch):
    # The GTFS zips (22 Test questions) were never opened: no trip, stop or route could be counted.
    import io, zipfile
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("trips.txt", "route_id,trip_id,bikes_allowed\nR1,T1,1\nR1,T2,2\nR2,T3,2\n")
        z.writestr("stops.txt", "stop_id,stop_name\nS1,A\nS2,B\n")
    _files(tmp_path, monkeypatch, {"SRC_g": ("feed.zip", b.getvalue())})
    t = {x.where: x for x in ops.case_tables(["SRC_g"])}
    assert set(t) == {"member trips.txt", "member stops.txt"} and len(t["member trips.txt"].df) == 3
    tr = t["member trips.txt"]
    assert ops.execute({"op": "count", "table": tr.tid, "field": "none", "where": [f"{tr.tid}.bikes_allowed == '2'"]}, list(t.values()))["value"] == 2


def test_one_character_value_only_next_to_its_column():
    # 'ward C' was never offered (values under 2 characters were skipped), so the plan summed every ward (syn16);
    # a lone 'c' or '1' elsewhere in the question must still not become a filter.
    d = pd.DataFrame({"ward": ["A", "C", "C"], "n": ["1", "2", "1"]})
    t = [ops.Table("T1", "SRC_w", "", d)]
    _, p = ops.candidate_predicates(t, "What is the total area of permits in ward C?")
    assert "T1.ward == 'C'" in p and not any("T1.n ==" in x for x in p)
    _, p = ops.candidate_predicates(t, "Give 1 total for plan C.")
    assert not any("== 'C'" in x or "== '1'" in x for x in p)


def test_value_before_a_full_stop_is_still_a_filter():
    # 'in ward A1.' tokenised as 'a1.', so ward A1 was never offered and the plan counted every ward (synth2: 49, not 14).
    d = pd.DataFrame({"species": ["Tilia"] * 3 + ["Acer"] * 2, "ward": ["A1", "A1", "B2", "A1", "B2"]})
    _, p = ops.candidate_predicates([ops.Table("T1", "SRC_w", "", d)], "Count the register's Tilia records in ward A1.")
    assert "T1.ward == 'A1'" in p


def test_distinct_count_of_a_filtered_column_counts_records():
    # count_distinct species where species = 'Tilia' is always 1; the answer printed "1.00 trees" beside 2 records.
    d = pd.DataFrame({"species": ["Tilia"] * 3 + ["Acer"] * 2, "ward": ["A1", "A1", "B2", "A1", "B2"]})
    r = ops.execute({"op": "count_distinct", "table": "T1", "field": "species",
                     "where": ["T1.species == 'Tilia'", "T1.ward == 'A1'"]}, [ops.Table("T1", "SRC_w", "", d)])
    assert r["value"] == 2 and r["op"] == "count"


# --- a question number is a filter only on a column the question names (2026-11-13) ---

def _incidents():
    return pd.DataFrame({"incident_ref": [f"R{i:03d}" for i in range(60)],
                         "district_code": [41] * 5 + [7] * 55, "road_no": [41] * 3 + [9] * 57, "second_road_no": [41] * 2 + [0] * 58,
                         "victim_kind": [41] * 12 + [3] * 48, "victim_age": [41] * 4 + [30] * 56,
                         "event_year": [2031] * 60, "plot_ref": [2031] * 2 + [5] * 58})


def test_number_in_several_columns_filters_only_the_named_column():
    # 'victim_kind 41' was offered as district_code == '41', road_no == '41' and victim_age == '41' too; the 3B filtered on
    # all of them, 0 rows matched, and '0' became the answer to 'how many rows did that select?' (twin of ae4f7601).
    shown, _ = ops.candidate_predicates([ops.Table("T1", "SRC_w", "", _incidents())],
                                        "Someone filtered all incidents to victim_kind 41 and called it a total. How many rows did that select?")
    assert "T1.victim_kind == '41'" in shown
    assert not any("district_code" in p or "road_no" in p or "victim_age" in p for p in shown)


def test_number_no_column_is_named_for_is_no_filter():
    # 'Our slide says 41 pedestrian casualties' was offered as road_no == '41' and second_road_no == '41'; the lookup's
    # 16 rows went into the evidence and the facts (twin of 2b40448a, '308 pedestrian casualties').
    shown, _ = ops.candidate_predicates([ops.Table("T1", "SRC_w", "", _incidents())], "Our slide says 41 pedestrian casualties. Is that everyone?")
    assert not any("'41'" in p for p in shown)


def test_year_stays_a_filter_on_the_year_column_only():
    shown, _ = ops.candidate_predicates([ops.Table("T1", "SRC_w", "", _incidents())], "How many 2031 incidents are there?")
    assert "T1.event_year == '2031'" in shown and not any("plot_ref" in p for p in shown)


def test_number_in_one_column_is_still_offered():
    # the guard must not remove the ordinary case: a value that occurs in one column only
    d = pd.DataFrame({"ref": [f"R{i}" for i in range(30)], "ward_no": [12] * 10 + [3] * 20})
    shown, _ = ops.candidate_predicates([ops.Table("T1", "SRC_w", "", d)], "How many records are in 12?")
    assert "T1.ward_no == '12'" in shown


def test_plan_splits_two_values_of_one_column_and_retargets(monkeypatch):
    # a6baced deleted the three `pp = _parse_pred(p)` lines: 162 of 600 Test rows answered ERROR NameError/UnboundLocalError,
    # and the box-vs-box label score fell from 0.758 to 0.551. 'Tilia' AND 'Acer' on one column match 0 rows; the plan
    # must become one count per genus, and the same count must run on the other file that has the column.
    import ground, retrieve
    e = pd.DataFrame({"ref": ["Q1", "Q2", "Q3"], "genus": ["Tilia", "Acer", "Acer"]})
    tabs = tables() + [ops.Table("T3", "SRC_z", "", e)]
    monkeypatch.setattr(ops, "case_tables", lambda *a, **k: tabs)
    monkeypatch.setattr(retrieve, "named_files", lambda *a, **k: [])
    plan = {"ops": [{"op": "count", "table": "T1", "field": "ref", "where": ["T1.genus == 'Tilia'", "T1.genus == 'Acer'"]}]}
    monkeypatch.setattr(ground, "json_call", lambda *a, **k: plan)
    facts, ev, done = ops.plan_and_run({"Question": "How many Tilia and Acer trees are there?", "Context": ""}, ["SRC_x"],
                                       None, None, log=lambda *_: None)
    assert sorted(tuple(o["where"]) for o in done if o["op"] == "count")[:2] == [("T1.genus == 'Acer'",), ("T1.genus == 'Tilia'",)]
    assert any("same operation on other files" in v for v in facts.values() if isinstance(v, dict))
