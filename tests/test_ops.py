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
