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


def _sources(monkeypatch, files):
    """files: {sid: (name, path or None, text)} served through tools.name/path/text."""
    import tools
    monkeypatch.setattr(tools, "name", lambda s: files[s][0])
    monkeypatch.setattr(tools, "path", lambda s: files[s][1])
    monkeypatch.setattr(tools, "text", lambda s: files[s][2])


def test_admissible_filter_drops_out_of_range_cells_without_clipping(tmp_path, monkeypatch):
    # f66e1f41: "how many pixels fail our admissibility rule, and what p95 remains". Without the guide's 0 <= DSM-DTM <= 30
    # filter the facts only had the raw p95 of all cells, so the 415 m spike and the negative cells stayed in.
    import numpy as np
    import rasterio
    from rasterio.transform import from_origin
    import raster
    d = np.array([[-1.0, 0.0, 5.0, 30.0], [31.0, 415.0, 2.5, 7.25], [1.0, 1.0, 1.0, 1.0], [3.0, 3.0, 3.0, 3.0]])
    dtm = np.full((4, 4), 100.0, dtype="float32")   # exact in float32, so the 30.0 cell sits on the inclusive bound
    for nm, arr in (("surface.tif", (dtm + d).astype("float32")), ("terrain.tif", dtm)):
        with rasterio.open(tmp_path / nm, "w", driver="GTiff", height=4, width=4, count=1, dtype="float32",
                           crs="EPSG:27700", transform=from_origin(0, 4, 1, 1)) as ds:
            ds.write(arr, 1)
    _sources(monkeypatch, {"S": ("surface.tif", tmp_path / "surface.tif", ""), "T": ("terrain.tif", tmp_path / "terrain.tif", ""),
                           "G": ("Analysis.md", None, "Only when a question asks for the admissible statistic, retain 0 <= DSM-DTM <= 30 metres, inclusive.")})
    facts = " ".join(f[0] for f in raster.raster_facts("What is the raw maximum height difference, how many pixels fail our admissibility rule, and what p95 remains?",
                                                       ["S", "T", "G"]))
    f32 = (dtm + d).astype("float32").astype("float64") - dtm.astype("float64")
    ok = f32[(f32 >= 0) & (f32 <= 30)]
    assert "3 cells fail the rule" in facts and "13 admissible cells" in facts
    assert f"admissible 95th percentile {np.percentile(ok, 95):.4f}" in facts
    assert "Raw 95th" not in facts                    # no raw p95 beside the admissible one for the 3B to confuse


def test_point_on_the_polygon_boundary_is_selected(tmp_path, monkeypatch):
    # Analysis.md: "for point selections include polygon boundaries". contains_xy dropped them: Eastern blocks lost 7 of
    # 3,135,675 records (53949fcf, ee3dff0a).
    import laspy
    import numpy as np
    from shapely.geometry import box
    import lazfacts
    h = laspy.LasHeader(point_format=3, version="1.2")
    h.scales, h.offsets = np.array([0.01, 0.01, 0.01]), np.zeros(3)
    las = laspy.LasData(h)
    las.x, las.y, las.z = np.array([5.0, 10.0, 20.0]), np.array([5.0, 5.0, 5.0]), np.array([1.0, 2.0, 3.0])
    las.classification = np.array([2, 2, 2], dtype=np.uint8)
    las.write(tmp_path / "p.laz")
    _sources(monkeypatch, {"L": ("p.laz", tmp_path / "p.laz", "")})
    monkeypatch.setattr(lazfacts, "CACHE", tmp_path)
    z = lazfacts._in_zone("L", "zone", box(0, 0, 10, 10))   # x = 10 lies on the edge
    assert z["points"] == 2 and z["classes"] == {"2": 2}
    assert abs(z["zpct"]["2"][50] - 1.5) < 1e-9       # linear interpolation, the guide's percentile rule


def test_zone_comparison_uses_the_named_class_not_the_largest(tmp_path, monkeypatch):
    # 539eea94: "which selects more code-9 point records?" The 3B quoted Harbour-crossing's class-2 count (969,628) as its
    # class-9 count and named the smaller zone. Python now states the order of the named class's counts.
    import laspy
    import numpy as np
    from shapely.geometry import box
    import lazfacts
    import raster
    h = laspy.LasHeader(point_format=3, version="1.2")
    h.scales, h.offsets = np.array([0.01, 0.01, 0.01]), np.zeros(3)
    las = laspy.LasData(h)
    xa, xb = [1, 2, 3, 4, 5, 6], [21, 22, 23]                  # zone A: four class 2 and two class 9; zone B: three class 9
    las.x = np.array(xa + xb, dtype=float); las.y = np.full(9, 5.0); las.z = np.ones(9)
    las.classification = np.array([2, 2, 2, 2, 9, 9, 9, 9, 9], dtype=np.uint8)
    las.write(tmp_path / "p.laz")
    _sources(monkeypatch, {"L": ("p.laz", tmp_path / "p.laz", "")})
    monkeypatch.setattr(lazfacts, "CACHE", tmp_path)
    monkeypatch.setattr(raster, "_zones", lambda q, s, c: [("Zone A", box(0, 0, 10, 10), "L"), ("Zone B", box(20, 0, 30, 10), "L")])
    s = {"mins": [0, 0, 0], "maxs": [30, 10, 1], "crs": "x"}
    lines = [f[0] for f in lazfacts.zone_facts("Between Zone A and Zone B, which selects more code-9 point records?", ["L"], s, "L", "p.laz", 2)]
    assert "Comparison, p.laz classification 9 point records inside each zone: Zone B 3 > Zone A 2; highest: Zone B" in lines[0]
