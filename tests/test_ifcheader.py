"""IFC header, storeys and selections (ifctables.header_facts / selection_facts). Each test names the wrong answer it prevents.
Skipped when the IFC file is not in data/raw."""
import sys
import types
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
try:                          # see test_celltables.py: a stub only when the real llm cannot reach a server on import
    import llm  # noqa: F401
except Exception:
    sys.modules["llm"] = types.SimpleNamespace(chat=lambda *a, **k: "", Budget=object, MAX_CALLS=15, MAX_TOKENS=12000,
                                               CODE_TRIES=6, MODEL="x", CAN_THINK=False, THINK=False)
import catalog  # noqa: E402


def _facts(q):
    import ifctables
    m = catalog.manifest()
    hit = [s for s, f in zip(m.index, m["File"]) if str(f).endswith("1807_EP_AR_v18.ifc")]
    if not hit:
        pytest.skip("IFC not in data/raw")
    return " | ".join(x[0] for x in ifctables.ifc_facts(q, hit))


def test_schema_and_units_declared():
    # ff512123: "The IFC schema used is not specified, nor is the project length or area unit declared"
    t = _facts("Which IFC schema and project length and area units does it declare?")
    assert "IFC2X3" in t and "milli metre" in t and "area unit square metre" in t


def test_storey_height_in_metres():
    # b6131c7d: "the records establish the presence of different storeys but not their elevations"
    t = _facts("How far above 1.korrus is the declared 5.korrus level? Please give the difference in metres.")
    assert "13.40 m above 1.korrus" in t


def test_storeys_with_spaces_counted():
    # e825044e: answered "Seven out of seven storeys have IfcSpace children"
    t = _facts("The file contains seven storey entities. How many actually have IfcSpace children through aggregation?")
    assert "5 storeys have them" in t and "2 storeys have no IfcSpace children (Vundament, Katus)" in t and "Katus, which still contains" in t


def test_room_z_range():
    # dbfb57b5: answered min Z 0.00 m and max 46.74 m (its bounding-rectangle area)
    t = _facts("What are the minimum and maximum model-world Z coordinates of room 3-1's body, in metres?")
    assert "minimum Z 14.30 m, maximum Z 17.30 m, vertical span 3.00 m" in t


def test_flat_label_selection_and_valid_area_subtotal():
    # 85253c5b / 4b82882b: flat label 1 was given as "ELUTUBA+KÖÖK" only; corridor 105 is the entry a '1-' prefix misses
    t = _facts("For flat label 1, also require the standard category “Residential and Recreation”. What is the sum?")
    assert "spaces with 722_Eluruumi_number = 1: 4 spaces" in t and "105 (KORIDOR" in t
    assert "Category 'Residential and Recreation': 3 spaces" in t and "summing to 36.10 m2" in t


def test_storey_area_labels_valid_count():
    # 94fee40c: "There are 0 valid entries for 2.korrus"
    t = _facts("Can we produce a complete reported-area total for 2.korrus without repairing source values?")
    assert "59 valid decimal-comma values" in t and "'18-5'" in t
