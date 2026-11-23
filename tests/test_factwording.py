"""Fact-line wording: every number sits next to the label it belongs to. Invented sources only."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
import facts
import textfacts


def test_a_row_of_within_shares_says_within_when_outside_is_asked(monkeypatch):
    # 748e2730 / 63004a12: a printed row of within shares was read as the outside share ("share outside one hour"
    # answered 24.21, the within share). The row's direction is now stated in the fact itself.
    page = "Table 7. Share within one hour of a clinic, by scenario.\nNorth district 11.5 22.5 33.5"
    monkeypatch.setattr(textfacts.tools, "name", lambda s: "invented_survey.pdf")
    monkeypatch.setattr(textfacts, "pages", lambda s: [("invented_survey.pdf, page 1", page)])
    out = " ".join(x[0] for x in textfacts.table_facts("For North district, what share is outside one hour?", ["x"]))
    assert "North district" in out and "within-zone shares" in out and "100 minus each value" in out
    within = " ".join(x[0] for x in textfacts.table_facts("For North district, what share is within one hour?", ["x"]))
    assert "within-zone shares" not in within


def test_escooter_counts_keep_their_own_collision_count(monkeypatch):
    # ae2da702: '247 ... in 246 collisions; 190 ... in 184 collisions' was written as 247 records in 184 collisions.
    # Vehicle and casualty lines are separate now, each with its own collision count next to it.
    import pandas as pd
    import stats19facts
    cb = pd.DataFrame([{"table": "collision", "field name": "police_force", "code/format": "99", "label": "Testshire"},
                       {"table": "vehicle", "field name": "vehicle_type", "code/format": "11", "label": "Bus or coach"}])
    col = pd.DataFrame({"collision_index": ["c1", "c2", "c3"], "date": ["01/01/2025"] * 3, "police_force": [99] * 3})
    veh = pd.DataFrame({"collision_index": ["c1", "c2", "c2", "c3"], "vehicle_reference": [1, 2, 3, 4],
                        "escooter_flag": [1, 1, 1, 0], "vehicle_type": [11, 11, 11, 11]})
    cas = pd.DataFrame({"collision_index": ["c1", "c2"], "vehicle_reference": [1, 2], "casualty_reference": [1, 1],
                        "escooter_flag": [1, 1], "casualty_class": [1, 1], "age_of_casualty": [20, 20]})
    frames = {"collision": ("z", col), "vehicle": ("v", veh), "casualty": ("k", cas)}
    monkeypatch.setattr(stats19facts, "_codes", lambda sids: ("g", cb))
    monkeypatch.setattr(stats19facts, "_tab", lambda sids, word: frames.get(word, (None, None)))
    monkeypatch.setattr(stats19facts.tools, "name", lambda s: s + ".csv")
    out = [x[0] for x in stats19facts.stats19_facts(
        "In Testshire, how many vehicle records are flagged e-scooter, and how many collisions do they belong to?",
        "", ["z", "v", "k"])]
    veh_line = [x for x in out if "vehicle records flagged" in x][0]
    cas_line = [x for x in out if "casualty records flagged" in x][0]
    assert "vehicle records flagged e-scooter: 3, spread over 2 collisions" in veh_line
    assert "casualty records flagged e-scooter: 2, spread over 2 collisions" in cas_line


def test_absolute_change_and_percent_change_are_named_separately():
    # f6242c9d: 'change +100.73 (+63.62%)' was written as a change of +100.73% (+63.62%).
    c = {"entity": "Hall", "measure": "Use kWh", "sheet": "S", "periods": ["2020", "2021"],
         "stored": {"from": 100.0, "to": 200.0, "difference": 100.0, "percent_change": 100.0}}
    fs = facts.fact_list({"changes_between_the_cells_read": {"a": c}}, "How did Hall's use change from 2020 to 2021?", "", 2)
    line = [x for x in fs if "Hall" in x][0]
    assert "change +100" in line and "percent change +100%" in line
