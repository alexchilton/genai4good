"""The fact modules behind the Test answers. Each test names the wrong number it prevents."""
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
import cityjsonfacts
import inventoryfacts
import loadseries
import stats19facts

TETRA = [[[0, 2, 1]], [[0, 1, 3]], [[0, 3, 2]], [[1, 2, 3]]]   # unit tetrahedron, volume 1/6


def page():
    part = {"type": "BuildingPart", "parents": ["NL.B1"], "geometry": [{"type": "Solid", "lod": "2.2", "boundaries": [TETRA]}]}
    feat = {"vertices": [[0, 0, 0], [1, 0, 0], [0, 1, 0], [0, 0, 1]],
            "CityObjects": {"NL.B1": {"type": "Building", "attributes": {}}, "NL.B1-0": part}}
    return {"type": "FeatureCollection", "metadata": {"type": "CityJSON", "transform": {"scale": [1, 1, 1], "translate": [0, 0, 0]}},
            "features": [feat]}


def test_building_on_two_pages_counts_once():
    # A building returned on both API pages had its geometry added twice: double roof area and volume (3DBAG rows).
    b = cityjsonfacts._buildings([("p1", page()), ("p2", page())])
    assert len(b) == 1 and b["NL.B1"]["pages"] == 2 and len(b["NL.B1"]["parts"]) == 1
    g, V = b["NL.B1"]["parts"][0]
    assert abs(cityjsonfacts._volume(g, V) - 1 / 6) < 1e-12


def test_over_mature_does_not_also_select_mature():
    # 'Over Mature' named in the question also matched 'Mature', so the count added both age classes (DCC rows).
    s = pd.Series(["Mature", "Over Mature", "Young", "Mature"], dtype="string")   # pandas 3 str dtype, the other break
    assert inventoryfacts._value("How many trees are Over Mature?", s) == ["Over Mature"]
    assert inventoryfacts._value("How many trees are Mature?", s) == ["Mature"]


def test_stats19_casualty_word_picks_the_casualty_file(monkeypatch):
    # '-casualty-' matched all three files ('dft-road-casualty-statistics-...'), so casualty counts came from the
    # collision table.
    names = {"c": "dft-road-casualty-statistics-collision-2023.csv", "v": "dft-road-casualty-statistics-vehicle-2023.csv",
             "k": "dft-road-casualty-statistics-casualty-2023.csv", "r": "dft-road-casualty-statistics-historical-revisions-data.csv"}
    monkeypatch.setattr(stats19facts.tools, "name", names.get)
    monkeypatch.setattr(stats19facts, "_read", lambda s: s)
    assert [stats19facts._tab(list(names), w)[0] for w in ("collision", "vehicle", "casualty", "historical")] == ["c", "v", "k", "r"]


def test_load_panel_needs_increasing_subdaily_labels(monkeypatch):
    # A CSV with repeated timestamps has a zero median step: 24 / 0 raised ZeroDivisionError and killed the question.
    t = pd.date_range("2014-01-01", periods=600, freq="15min").astype(str)
    panel = pd.DataFrame({"time": t, "MT_1": 1.0, "MT_2": 2.0, "MT_3": 3.0})
    flat = panel.assign(time="2014-01-01 00:00:00")
    tabs = {"p": panel, "f": flat}
    monkeypatch.setattr(loadseries.tools, "name", lambda s: s + ".csv")
    monkeypatch.setattr(loadseries.tools, "table", lambda s: tabs[s].copy())
    assert loadseries._panel(["f"]) is None
    sid, _, tc, num, step = loadseries._panel(["f", "p"])
    assert sid == "p" and step == pd.Timedelta(minutes=15) and num == ["MT_1", "MT_2", "MT_3"]


def test_period_sheet_with_a_numeric_label_still_parses(tmp_path, monkeypatch):
    # A float in the label column (a total row, a stray number) raised TypeError on str.strip, and the module dropped
    # every period fact of the workbook (eThekwini rows).
    import periodseries
    x = pd.DataFrame([["Year", "kWh sold"], ["2015/2016", 10], ["2016/2017", 12], ["2017/2018", 15], [2018.0, 99]])
    f = tmp_path / "e.xlsx"
    x.to_excel(f, header=False, index=False)
    monkeypatch.setattr(periodseries.tools, "name", lambda s: "e.xlsx")
    monkeypatch.setattr(periodseries.tools, "path", lambda s: f)
    (sid, sh, head, d, shape), = periodseries._tables(["e"])
    assert list(d.index) == ["2015/2016", "2016/2017", "2017/2018"] and list(d["kWh sold"]) == [10, 12, 15]


def test_answer_is_not_cut_inside_a_quoted_name():
    # The writer split “Fire Eng. Ho.” at its full stop, dropped the second half for a number, and answered
    # "For the fire-engine house marked “Fire Eng." (Test 0f22c57c). An inch mark (7") is not a quote.
    from common import sentences
    assert sentences("The house marked “Fire Eng. Ho.” in block L has 1 storey. It is frame.") == [
        "The house marked “Fire Eng. Ho.” in block L has 1 storey.", "It is frame."]
    assert len(sentences('The main is 7" wide. The other is 4" wide.')) == 2
