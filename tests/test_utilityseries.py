"""eThekwini utility workbooks (utilityseries.utility_facts). Each test names the wrong answer it prevents."""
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
    import utilityseries
    m = catalog.manifest()
    sids = [s for s, f in zip(m.index, m["File"]) if str(f).endswith(("electricity-use-ethekwini.xlsx", "annual-free-basic-electricity-claims.xlsx"))]
    if len(sids) < 2:
        pytest.skip("workbooks not in data/raw")
    return " | ".join(x[0] for x in utilityseries.utility_facts(q, "", sids))


def test_largest_fbe_from_its_own_workbook():
    # 34e9567c: "1978/1979 with a value of 125,304 claims" (a utility-series period with the FBE value)
    assert "125,304.00 in '15/16'" in _facts("Which supplied period has the largest reported average FBE claims figure?")


def test_largest_peak_kva():
    # f6c07c4f: "the 2017/2018 year, with a value of 1,681,752 kVA"
    assert "highest Maximum kVA is 1,897,005 in 2008/2009" in _facts("When was the largest recorded maximum kVA, and how large was it?")


def test_pooled_loss_vs_average():
    # c667a09c: "7.93%. This is the same as the simple average ... 7.92%"
    t = _facts("For 2014/2015 through 2018/2019 combined, what loss percentage follows from total purchases minus total sales?")
    assert "= 7.93%" in t and "= 7.92%" in t and "not the same" in t


def test_base_period_follows_relative_to():
    # ab945b47: growth of 2018/2019 relative to 2017/2018 must use 2017/2018 as the base
    t = _facts("How much did energy sold grow in 2018/2019 relative to 2017/2018?")
    assert "2017/2018 -> 2018/2019 (2017/2018 as the base)" in t and "+0.76% of 2017/2018" in t


def test_screen_rule():
    # 2fa84d08: the answer listed the right labels with 'a percent loss of 0.08 and 0.07'
    t = _facts("Keep periods with reported loss strictly above 7% and at least 700,000 customer accounts. Which period labels qualify?")
    assert "2014/2015 (loss 7.70%" in t and "2017/2018 (loss 7.12%" in t and "2013/2014" not in t


def test_zero_growth_is_not_unchanged():
    # deb66739: gave 1997/1998 and 1998/1999 instead of the preceding 1996/1997
    t = _facts("The dashboard says zero peak growth for 1997/1998. Was maximum kVA exactly unchanged?")
    assert "1996/1997 1,585,122 -> 1997/1998 1,585,060: change -62 kVA" in t
