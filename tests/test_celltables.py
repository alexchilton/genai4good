"""Cell tables read from PDFs (tools.pdf_tables + textfacts.cell_table_facts). Each test names the wrong answer it prevents.
Skipped when the cited source files are not in data/raw."""
import json
import sys
import types
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
try:                          # the real llm asks Ollama for its capabilities on import; without a server, a stub keeps
    import llm  # noqa: F401   # these Python-only tests runnable (and never replaces a working llm for other tests)
except Exception:
    sys.modules["llm"] = types.SimpleNamespace(chat=lambda *a, **k: "", Budget=object, MAX_CALLS=15, MAX_TOKENS=12000,
                                               CODE_TRIES=6, MODEL="x", CAN_THINK=False, THINK=False)
import catalog  # noqa: E402



def _sid(name):
    m = catalog.manifest()
    hit = [s for s, f in zip(m.index, m["File"]) if str(f).endswith(name)]
    return hit[0] if hit else None


def _need(sid):
    if not sid:
        pytest.skip("source not in data/raw")
    return sid


def test_year_ranges_counted_from_table_cells():
    # c14dc2ce: Table 2's '2005-2020' and '2005-2023' came out flattened ('Parameter PVGIS 5.2 1 5.3 2024') and the answer
    # said the old range was "1 calendar year"
    import textfacts
    s = _need(_sid("PVGIS_Status_Report_2024.pdf"))
    f = textfacts.cell_table_facts("For the SARAH and ERA5 solar-radiation data in Table 2, how many calendar years are included "
                                   "in the old and new ranges, counting both end years?", [s])
    text = " ".join(x[0] for x in f)
    assert "2005-2020 (16 calendar years counting both ends)" in text and "2005-2023 (19 calendar years counting both ends)" in text


def test_outside_share_is_the_complement_with_its_range():
    # 748e2730: "share outside the one-hour zone" was answered with the share within (24.21[21.47-27.23])
    import textfacts
    s = _need(_sid("kenya.pdf"))
    f = textfacts.cell_table_facts("For Wajir in scenario 7, what share is outside the one-hour zone? Please carry through the "
                                   "table's uncertainty range as well.", [s])
    text = " ".join(x[0] for x in f)
    assert "Wajir" in text and "outside share 75.79 [72.77–78.53]" in text


def test_ranking_and_upper_end_threshold():
    # 63004a12: right shares in the wrong order; 470ed480: Mandera's 40.72 [35.72-45.67] called 'below 30%'
    import textfacts
    s = _need(_sid("kenya.pdf"))
    f = textfacts.cell_table_facts("Prioritise Garissa, Wajir and Mandera by the largest share outside one hour under scenario 7.", [s])
    text = " ".join(x[0] for x in f)
    assert "Wajir 75.79 > Garissa 64.65 > Mandera 59.28" in text
    f = textfacts.cell_table_facts("A fund accepts a North Eastern county only when its scenario-7 one-hour access share is below 30% even at "
                                   "the upper end of the published range. Among Garissa, Wajir and Mandera, who qualifies?", [s])
    text = " ".join(x[0] for x in f)
    assert "upper end 27.23 is below" in text and "upper end 45.67 is not below" in text


def test_county_rows_found_beyond_the_first_cell():
    # 63004a12: rows were ranked by their first cell ('Coast', 'North Eastern'), so Mombasa's row was given for Wajir/Mandera
    import textfacts
    s = _need(_sid("kenya.pdf"))
    f = textfacts.cell_table_facts("Prioritise Garissa, Wajir and Mandera by the largest share outside one hour under scenario 7.", [s])
    text = " ".join(x[0] for x in f)
    assert all(c in text for c in ("Garissa", "Wajir", "Mandera")) and "Mombasa" not in text


def test_bibliography_and_dictionary_tables_stay_out():
    # 241eb132 / 0281d61c: a reference list row ('Abbey X.K.; Adebiyi A.A.') and a data-dictionary row were offered as facts
    import textfacts
    s = _need(_sid("PVGIS_Status_Report_2024.pdf"))
    f = textfacts.cell_table_facts("For a regional-outreach note, the European share goes from 69% to 54%. Could you express that "
                                   "both in percentage points and as a relative percentage change?", [s])
    assert not any("Abbey" in x[0] for x in f)
