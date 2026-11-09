"""Berlin tree layers (berlintrees.berlin_facts). Each test names the wrong answer it prevents. Skipped without the files."""
import sys
import types
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
try:                          # see test_celltables.py
    import llm  # noqa: F401
except Exception:
    sys.modules["llm"] = types.SimpleNamespace(chat=lambda *a, **k: "", Budget=object, MAX_CALLS=15, MAX_TOKENS=12000,
                                               CODE_TRIES=6, MODEL="x", CAN_THINK=False, THINK=False)
import catalog  # noqa: E402


def _facts(q):
    import berlintrees
    m = catalog.manifest()
    sids = [s for s, f in zip(m.index, m["File"]) if str(f).endswith(("anlagenbaeume.geojson", "strassenbaeume.geojson",
                                                                      "anlagenbaeume.gpkg", "strassenbaeume.gpkg"))]
    if len(sids) < 4:
        pytest.skip("Berlin files not in data/raw")
    return " | ".join(x[0] for x in berlintrees.berlin_facts(q, "", sids))


def test_pooled_and_layer_shares():
    # 4440035f: "the unweighted mean of the layer percentages (37.78%) is more accurate"
    t = _facts("A colleague averaged the park and street Tilia percentages. Is that the correct overall share?")
    assert "park layer 264 of 838 = 31.50%" in t and "street layer 174 of 395 = 44.05%" in t and "438 of 1233 = 35.52%" in t


def test_street_rule_with_cap():
    # 0193ab0c: "The street with the highest Tilia share is strassenbaeume"
    t = _facts("Consider streets with at least ten returned street-tree records and a Tilia share no higher than 50%. "
               "Which eligible street has the highest Tilia share?")
    assert "highest share: Am Zwirngraben (7/16 = 43.75%)" in t


def test_box_edge_crossing():
    # 4b3ce667: "The supplied data does not give the specific GISID that is outside"
    t = _facts("Check the returned points against the inclusive box 391000 ≤ easting ≤ 392000 and 5819500 ≤ northing ≤ 5820500.")
    assert "00008100_00150580" in t and "north edge by 0.38 m" in t and "total 1232, removed 1" in t


def test_circle_overlap_and_union():
    # d91eaaf6: union given as each circle "covering 570.88 m2"; the union is the one figure
    t = _facts("For park trees 00008100_0029b9f2 and 00008100_0029b9f6, use circular crowns. How much ground is covered by at least one circle?")
    assert "intersection) 189.39 m2" in t and "overlap counted once) 570.88 m2" in t


def test_nearest_pair_named():
    # c13d0d1b: "The distance between them is 6.72 m" with neither tree named
    t = _facts("Among records with a positive crown diameter, which park tree and street tree have the smallest planar distance?")
    assert "park tree 00008100_00229d31 and street tree 00008100_0015058f, 6.72 m" in t


def test_fid_join():
    # d649ef35: "In both files, 838 fid values occur"
    t = _facts("Someone joined the two GeoPackage layers on fid alone. How many fid values occur in both files?")
    assert "395 fid values occur in both files" in t and "0 of those pairs share a gisid" in t


def test_planting_window():
    # fe8da8d5: "Denominator: 395"
    t = _facts("Among records with a known planting year, what percentage were planted from 2020 through 2025 inclusive?")
    assert "57 of 1,200 records with a known pflanzjahr = 4.75%" in t
