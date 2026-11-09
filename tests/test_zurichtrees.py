"""Zürich tree sources (zurichtrees.zurich_facts). Each test names the wrong answer it prevents. Skipped without the files."""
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

NAMES = ("register.geojson", "inventory.geojson", "crown-drawing-view.geojson", "position-symbol-view.geojson",
         "tree-parts-view.geojson", "tree-parts-count.xml", "register-metadata.json", "inventory-metadata.json")


def _facts(q):
    import zurichtrees
    m = catalog.manifest()
    sids = [s for s, f in zip(m.index, m["File"]) if str(f).endswith(NAMES) and "SRC_" in s]
    if len(sids) < 5:
        pytest.skip("Zürich files not in data/raw")
    return " | ".join(x[0] for x in zurichtrees.zurich_facts(q, "", sids))


def test_circle_around_a_named_tree():
    # 1d1103b2: "contains 81,142 records" (the whole register) for a 75 m circle
    t = _facts("Suppose we review every register location within 75 m of WD-10651, including the anchor. How many records?")
    assert "within 75 m of WD-10651" in t and ": 12;" in t


def test_nearest_register_entry():
    # dab8e25e: "No other register entry is nearest to WD-10651"
    t = _facts("Which other register entry is nearest to WD-10651, and how far away is it in our model?")
    assert "WD-10650" in t and "4.93 m" in t


def test_bk_key_audit():
    # 842e0d30: "No keys occur in both"
    t = _facts("Strip only the leading BK_ from inventory IDs and compare them with register baumnummer values. How many keys occur in both?")
    assert "70,908 keys occur in both" in t and "10,234 occur only in the register" in t and "6,321 occur only in the inventory" in t


def test_stamm_height_span():
    # 6a3f0926: "vertical extent of 0.00 metres, as the area is 0.25 square metres"
    t = _facts("For BK_WD-10651, what vertical extent does the supplied Stamm geometry have?")
    assert "height span max(Z) - min(Z) = 4.50 m" in t and "hoehe_baum_total attribute is 20.0 m" in t


def test_crown_difference_from_unrounded_areas():
    # ae2a9995: "The supplied data does not give the difference"
    t = _facts("How many square metres larger is WD-6294's supplied crown footprint than SE-5521's?")
    assert "WD-6294 minus SE-5521 = 98.19 m2" in t


def test_named_street_selection():
    # b3951964: "The denominator is 1,993.20 out of the total 1,993.20 records"
    t = _facts("Among register entries whose strasse is exactly Uni Irchel, Winterthurerstr. 190 and whose planting year is known, "
               "what share were planted in 2000 or later?")
    assert "2,032 with a known planting year, of which 629 planted in 2000 or later = 30.95%" in t
