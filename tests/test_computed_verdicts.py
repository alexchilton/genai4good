"""Computed Yes/No on Test rows whose guide said cannot_determine and were led "No." against their own facts."""
import csv
import sys
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
try:                          # see test_celltables.py
    import llm  # noqa: F401
except Exception:
    sys.modules["llm"] = types.SimpleNamespace(chat=lambda *a, **k: "", Budget=object, MAX_CALLS=15, MAX_TOKENS=12000,
                                               CODE_TRIES=6, MODEL="x", CAN_THINK=False, THINK=False)

TEST = ROOT / "data" / "raw" / "Test.csv"


def _row(prefix):
    if not TEST.exists():
        pytest.skip("Test.csv not in data/raw")
    for r in csv.DictReader(open(TEST, encoding="utf-8")):
        if r["ID"].startswith(prefix):
            return r
    pytest.skip(f"{prefix} not in Test.csv")


def _verdicts(prefix):
    import json
    import agent
    import factmodules
    r = _row(prefix)
    import verdict
    rf, lf = factmodules.computed_facts(r, json.loads(r["Source_IDs"]), agent.context_decimals(r["Question"] + " " + r["Context"]), log=lambda *a: None)
    return {verdict.predicate_verdict(r["Question"], t[4]) if str(t[4]).strip().startswith("~") else t[4] for t in rf + lf if len(t) > 4 and t[4]} - {""}


@pytest.mark.parametrize("prefix", [
    "5681338e",   # every X6 group holds all four orientations (192 of 192)
    "26d00e48",   # the formula reproduces 281.89
    "108e75f2",   # 281 and 281 BIS both link to 46JPDFD7KW3E
    "7357a6a2",   # 10,143 blank-after-trim Site_name with 0 JSON nulls
    "5b0c8179",   # 32 blank-Location rows still have a Site_name
    "d52e8a63",   # Height>0 keeps 16,139, Act_height>0 keeps 15,876
    "eda74293",   # the trip's service is active on Saturday 7 November
    "f592d5ac",   # the arrival is past 24:00
    "90267fa9",   # gattung Prunus is filled where gattung_deutsch is blank
    "c937a180",   # Outremont: 0 Latitude/Longitude pairs but 7,679 Coord_X/Coord_Y pairs
    "6bf68aff",   # the 07:30 N50 runs 3 min late; the 07:30 N52 still connects to the 08:25 N57 (KLIA2 08:45)
])
def test_computed_yes(prefix):
    assert _verdicts(prefix) == {"Yes"}


@pytest.mark.parametrize("prefix", ["3f802599", "997501b5", "a9aa8b52", "bf4885d2", "ec451de6", "8037ac50"])
def test_alternative_questions_get_no_lead(prefix):
    import verdict
    assert not verdict.has_yes_no(_row(prefix)["Question"])


@pytest.mark.parametrize("prefix", ["0c8afc53", "8be76725", "c2c73306", "a672a8a9", "6676a336"])
def test_negated_alternative_still_yes_no(prefix):
    # "..., or can I put zero?", "..., or would that be misleading?", "..., or is that the wrong date?"
    import verdict
    assert verdict.has_yes_no(_row(prefix)["Question"])
