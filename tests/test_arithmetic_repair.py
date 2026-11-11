"""writer.repair_arithmetic on invented sentences: Python evaluates a sum the model wrote from grounded numbers."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import writer

Q = "Undo the division by 67 for the last row."
F = "F1. Last row: windspeed 0.1343 (stored), documented as divided by 67."


def fix(text, facts=F, q=Q):
    return writer.repair_arithmetic(text, facts, q, log=lambda *_: None)


def test_wrong_product_is_rewritten_and_grounded():
    t, g = fix("The value before division is 0.1343 x 67 = 8.60.")
    assert "0.1343 x 67 = 9.00" in t and g == ["0.1343 x 67 = 9.00"]
    assert writer._numbers_ok(t, F + "\nPython: " + g[0], Q) is None


def test_right_result_kept_and_grounded():
    t, g = fix("That is 391.34 / 96 = 4.08 per interval.", "F1. Total 391.34 kWh over 96 intervals.", "Per interval?")
    assert "391.34 / 96 = 4.08" in t and g


def test_add_and_subtract_with_thousands():
    t, g = fix("The new total is 114,201 + 12,000 - 350 = 123,851.", "F1. Last entry 114,201.", "Add 12,000 plantings and 350 removals.")
    assert "= 125,851" in t


def test_mixed_precedence_and_ungrounded_left_alone():
    s = "The share is 0.18 / 0.42 + 0.18 = 0.24."
    assert fix(s, "F1. 0.18 and 0.42.", "share?") == (s, [])
    s2 = "That gives 5 x 7 = 35."
    assert fix(s2) == (s2, [])                   # 5 and 7 are not in the facts or the question


def test_list_dash_keeps_minus():
    assert writer.LIST_DASH.sub(" ", "Totals - 2010 was 5 - 3 = 2") == "Totals 2010 was 5 - 3 = 2"
