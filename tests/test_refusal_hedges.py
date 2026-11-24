"""Refusals that contradict a fact or the same answer's own figure (run h8, task refusal). Invented places, files and
values only."""
import sys, types
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
sys.modules.setdefault("llm", types.SimpleNamespace(chat=None, CAN_THINK=False))

import writer


FACTS = """F1. Verdict on the yes/no part: No.
F2. The first of 40 records where site is Northgate: site Northgate; fleet 7; inspection_weekday 0; kept 2 (file depots.csv).
F3. Of the 40 matching records where site is Northgate, the total of bays is 186 (file depots.csv)."""


def test_a_refusal_beside_the_number_it_denies_goes():
    t = ("No. The register does not provide a clear share of Northgate bays. There are 186 bays at the site, "
         "which is 14.29% of the 1,302 bays recorded.")
    facts = FACTS + "\nF4. All sites: 1,302 bays; Northgate 186 (14.29% of all bays)."
    out = writer.tidy_answer(t, "No", print, "What share of all bays are at Northgate?", facts)
    assert "does not provide" not in out
    assert out.startswith("No.")                      # the verdict lead survives the drop
    assert "186" in out and "14.29%" in out


def test_what_is_missing_for_a_part_no_number_answers_stays():
    t = ("No. The workbook gives a repair budget of 4.2 million for the year, but not the length of the closed road, "
         "so the cost per kilometre cannot be derived.")
    facts = "F1. Verdict on the yes/no part: No.\nF2. Repair budget: 4.2 million."
    out = writer.tidy_answer(t, "No", print, "What did each kilometre of closed road cost?", facts)
    assert out == t                                   # the refusal names something no other sentence supplies


def test_a_derived_figure_the_facts_lack_stays_refused():
    t = ("No. The register does not give the percentage change in visits from last year to this year. "
         "It reports 819 visits this year and 12,400 hours.")
    facts = "F1. Visits this year: 819.\nF2. Hours this year: 12,400."
    out = writer.tidy_answer(t, "No", print, "What was the percentage change in visits?", facts)
    assert "does not give the percentage change" in out


def test_a_per_record_detail_the_data_lacks_stays_refused():
    t = ("No. The export gives 41 records for the site. However, specific details about each record's inspection note "
         "are not provided.")
    facts = "F1. Verdict on the yes/no part: No.\nF2. Records where site is Eastmoor: 41."
    out = writer.tidy_answer(t, "No", print, "Which Eastmoor records carry an inspection note?", facts)
    assert "specific details" in out


def test_a_hedge_clause_goes_and_the_figure_it_follows_stays():
    t = ("The file holds 1 row of readings for 2015. The year label 2015 can mislead, which means the table does not "
         "provide a full year of readings.")
    facts = "F1. Rows where year is 2015: 1.\nF2. Last label 2015-01-01 00:00:00."
    out = writer.tidy_answer(t, "No", print, "Does the 2015 label give a full year of readings?", facts)
    assert "which means" not in out and "year label 2015 can mislead" in out


def test_a_small_count_spelled_out_in_the_facts_is_grounded():
    facts = "F1. A survey of Sixty-seven stalls found 4 with a ramp (5.97%)."
    keep, dropped = writer._prune("67 stalls were surveyed, and 4 had a ramp.", facts, "How many stalls had a ramp?")
    assert "67 stalls" in keep and dropped == 0
    keep, dropped = writer._prune("73 stalls were surveyed, and 4 had a ramp.", facts, "How many stalls had a ramp?")
    assert "73" not in keep and dropped == 1          # a count with no word and no figure in the facts still goes


def test_relevant_fact_uses_what_the_draft_says_is_missing():
    facts = ("F1. Verdict on the yes/no part: No.\n"
             "F2. The first of 9 records where day is the holiday: open_flag 0; day 2024-12-25; hours 8.\n"
             "F3. The first of 12 records where bay is East: bays 3.")
    drafted = "The table does not provide information about whether the site was open on the holiday or not."
    hit = writer.relevant_fact(facts, "Was the market open on 25 December?", drafted)
    assert hit and "open_flag 0" in hit
    # a single shared topic word does not pick a line
    assert writer.relevant_fact(facts, "Was the market open?", "The data does not give the bay colours.") is None


def test_refusal_pattern_covers_the_passive_forms_but_pick_draft_still_wants_the_answer():
    assert writer.ABSENT.search("The floor area is missing from the export.")
    assert not writer.REFUSE.search("The last two years are not provided.")   # reverted: a right retry says it (3ce08d55)
    assert writer.pick_draft(["The hall holds 240 seats.", "The export does not provide the capacity."], "Seats: 240", print) \
        == "The hall holds 240 seats."
