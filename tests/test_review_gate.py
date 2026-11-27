"""The regression gate's two fixes: the derived-number exemption must not read a clock's parts as operands, and the
off-topic filter must not take a digit inside a code for a grounded number. Invented data only."""
import sys
import types
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.modules.setdefault("llm", types.SimpleNamespace(chat=None, CAN_THINK=False))
import writer


def test_clock_parts_are_not_operands():
    facts = "F1. The first of 3 records where Shop is Harbour Row: Opens 09:15; Closes 17:45; Days Monday to Friday."
    # 17 - 9 = 8: the hours of two clock times are no difference
    assert writer._numbers_ok("It opens at 09:15 and closes at 17:45, so the difference is 8 hours.", facts, "") == "8"
    assert writer._numbers_ok("It opens at 09:15 and closes at 17:45.", facts, "") is None


def test_a_difference_of_two_quantities_still_passes():
    facts = "F1. North depot: 286 vans. South depot: 1,648 vans."
    text = "North has 286 vans and South has 1,648 vans. The difference is 1,362 vans."
    assert writer._prune(text, facts, "")[1] == 0


def test_a_derived_ratio_still_passes():
    facts = "F1. Bikes allowed 2 (not allowed): 4 of the 2,746 active trips; 134 of all 36,042 trip records."
    assert writer._numbers_ok("Only 134 of the 36,042 records (or 0.37%) are affected.", facts, "") is None


def test_a_copied_sentence_with_only_a_code_digit_is_dropped():
    facts = "F1. The ledger holds 120 records."
    text = "The ledger holds 120 records. No calendar days elapsed between the made and confirmed dates of order XY120."
    kept, dropped = writer._prune(text, facts, "", "")
    assert kept == "The ledger holds 120 records." and dropped == 1
