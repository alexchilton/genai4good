"""rangefacts on invented tables (no Test material): column names, period formats and month spellings it has not seen."""
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import ops
import rangefacts


def _t(df, monkeypatch, name="series.csv"):
    monkeypatch.setattr(rangefacts.tools, "name", lambda sid: name)
    return ops.Table("T1", "SRC_x", "", df)


def test_year_range_totals_and_running_total(monkeypatch):
    df = pd.DataFrame({"Year": [2015, 2016, 2017, 2018, 2019], "added": [10, 20, 30, 40, 50], "lost": [-1, -2, -3, -4, -5],
                       "stock": [10, 30, 60, 100, 150]})
    out = rangefacts._long_facts(_t(df, monkeypatch), "What were the totals from 2016 to 2018?", [(2016, 2018)], 2)
    text = " ".join(x[0] for x in out)
    assert "added 90" in text and "lost -9" in text and "stock 190" not in text   # the running total is not summed
    assert "stock is the running total of added" in text and "change 70" in text and "2017 30 + 2018 40" in text


def test_range_from_series_start_gives_last_entry(monkeypatch):
    df = pd.DataFrame({"Year": [2015, 2016, 2017], "added": [10, 20, 30], "stock": [10, 30, 60]})
    out = rangefacts._long_facts(_t(df, monkeypatch), "Total additions 2015-2017?", [(2015, 2017)], 2)
    text = " ".join(x[0] for x in out)
    assert "stock at 2017 60 = added summed from 2015 to 2017" in text and "change" not in text


def test_fiscal_labels_and_two_periods_left_to_ops(monkeypatch):
    df = pd.DataFrame({"period": ["2001/2002", "2002/2003", "2003/2004", "2004/2005"], "sales": [1.5, 2.5, 3.0, 4.0]})
    t = _t(df, monkeypatch)
    assert rangefacts._long_facts(t, "How did sales change from 2002/2003 to 2003/2004?", [(2002, 2003)], 2) == []
    out = rangefacts._long_facts(t, "Sales for 2001/2002 through 2003/2004?", [(2001, 2003)], 2)
    assert "sales 7" in out[0][0] and "(3 rows)" in out[0][0]


def test_wide_month_range(monkeypatch):
    df = pd.DataFrame({"m": ["Jan", "Febuary", "Mar", "Apr", "May"], "1999": [1, 2, 3, 4, 5], "2000": [2, 2, 2, 2, 2]})
    out = rangefacts._wide_facts(_t(df, monkeypatch), "Compare February to April in 1999 and 2000, relative to 1999.", 2)
    assert "1999 9; 2000 6" in out[0][0] and "-33.33%" in out[0][0]


def test_question_ranges():
    rx = rangefacts.RANGE
    got = lambda q: [tuple(rangefacts._start(x) for x in m.groups() if x) for m in rx.finditer(q)]
    assert got("between the 2023 and 2025 entries") == [(2023, 2025)]
    assert got("from 2014/2015 through 2018/2019") == [(2014, 2018)]
    assert got("in 2010 and 2011") == []                 # two named years are not a range
