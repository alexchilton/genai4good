"""Python's draft checks threw away right sentences in run h6 (dev/check_replay.py): the year/label bound and the
number guard. The guards they were built for still fire."""
import os
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
os.environ.setdefault("G4G_RERANK", "0")

import writer

MONTHS = "F2. historic-monthly.csv, 2009: highest October 594,067\nF3. historic-monthly.csv, 2010: highest July 532,181"


def test_year_after_a_clause_break_is_the_next_clauses():
    t = "In 2009, the highest value was in October with 594,067 records, while in 2010, the highest value was in July with 532,181 records."
    assert writer.bound_numbers(t, MONTHS) == t
    t2 = "The highest monthly entry changed from October 2009 (594,067 records) to July 2010 (532,181 records)."
    assert writer.bound_numbers(t2, MONTHS) == t2


def test_number_under_the_wrong_year_still_dropped():
    f = "F3. cape_town_2021.tif inside City of Cape Town: Built-up (code 50) 52,632.15 ha = 526.32 km² (21.52%)"
    assert writer.bound_numbers("The built-up area was 526.32 km² in 2020.", f) == ""
    assert writer.bound_numbers("The built-up area was 526.32 km² in 2021.", f) != ""
    assert writer.bound_numbers("In 2010 the peak was 594,067 records.", MONTHS) == ""


def test_respectively_names_both_years():
    f = "F2. 2023: simple mean 165.42, weighted 193.30\nF3. 2025: simple mean 182.91, weighted 191.81"
    t = "The simple building average for 2023 and 2025 is 165.42 kWh/m²/yr and 182.91 kWh/m²/yr, respectively."
    assert writer.bound_numbers(t, f) == t


def test_a_fact_without_a_year_puts_no_number_under_a_wrong_one():
    f = "F3. Metropolitan Police: 1,361 bus/coach vehicle records in 1,343 distinct collisions"
    t = "For the Metropolitan Police area, 1,343 collisions involved a bus or coach in 2025."
    assert writer.bound_numbers(t, f) == t


def test_include_exclude_checked_only_when_the_question_asks_both():
    f = "F2. Tree cover share including water: 13.19%; excluding water (code 80): 13.42%"
    q = "I need two versions of the tree-cover percentage: one including mapped water in the total, and one excluding it."
    assert writer.bound_numbers("Excluding water, the share is 13.19%.", f, "", q) == ""
    fp = "F8. Footprints (shape polygons, holes excluded): 98 of 100 records have a polygon (98.00%; 2 left out)"
    t = "We can include 98.00% of the supplied buildings in a polygon-footprint total, leaving out 2 records."
    assert writer.bound_numbers(t, fp, "", "What percentage of the buildings can we include in a footprint total?") == t


def test_affirm_word_must_be_lower_case():
    f = "F2. Records where Species is Suitable Planting Location: 61"
    t = "Only 2 of 61 records where Species is Suitable Planting Location have a Fair condition."
    assert writer.bound_numbers(t, f, "No") == t
    assert writer.bound_numbers("'Measured canopy area' is an okay label.", f, "No") == ""


def test_derived_difference_sum_and_percent_pass():
    f = "F3. linked to the vehicle: 286; all casualties in collisions involving a bus/coach: 1,648"
    assert writer._numbers_ok("286 are linked to the vehicle and 1,648 are in the collisions. The difference is 1,362 casualties.", f, "") is None
    g = "F2. mean Y1 at X5 = 3.5: 13.34 (384 records); at X5 = 7: 31.28 (384 records)"
    assert writer._numbers_ok("The mean is 13.34 against 31.28. The difference is +17.94, a +134.48% increase.", g, "") is None


def test_wrong_derived_number_still_fails():
    f = "F2. code 2: 9,270,522 records; code 9: 5,169,935 records"
    assert writer._numbers_ok("There are 9,270,522 code 2 and 5,169,935 code 9 records, totaling 14,430,457.", f, "") == "14430457"
    assert writer._numbers_ok("There are 9,270,522 code 2 and 5,169,935 code 9 records, totaling 14,440,457.", f, "") is None
    h = "F4. 1,000,000 of 16,000,000 valid cells are negative"
    assert writer._numbers_ok("1,000,000 of 16,000,000 cells are negative, 62.50% of the pairs.", h, "") == "62.50"
    assert writer._numbers_ok("1,000,000 of 16,000,000 cells are negative, 6.25% of the pairs.", h, "") is None


def test_derived_needs_an_operation_word():
    f = "F2. North 120; South 45"
    assert writer._numbers_ok("North has 120 and South has 45; the depot holds 75.", f, "") == "75"


def test_derived_operands_must_share_a_unit():
    f = "F2. North quay polygon 81,307.12 m²; selected pixels 1,300,914 cells"
    t = "The polygon area is 81,307.12 m², while the selected-pixel area is 1,300,914 cells. Their difference is 1,219,606.88 m²."
    assert writer._prune(t, f, "")[1] == 1
    g = "F2. Civic Offices proxy: 2022 = 12,406,111.82 kWh/yr, 2025 = 11,628,099.34 kWh/yr"
    t2 = "It fell from 12,406,111.82 kWh/yr in 2022 to 11,628,099.34 kWh/yr in 2025, a change of -778,012.48 kWh/yr."
    assert writer._numbers_ok(t2, g, "") is None


def test_operand_after_the_percentage():
    t = "The 2025 entry stands at 114,201 trees, which is 114.20% of the benchmark of 100,000 trees. There are 14,201 trees above the benchmark."
    assert writer._prune(t, "F1. annee 2025: solde_net_cumule 114,201", "Using 100,000 net additional trees as our benchmark?")[1] == 0


def test_contradiction_still_catches_a_denied_count():
    f = "F2. hydrants.csv HAS duplicate reference values: 1"
    assert writer.contradiction("Neither file contains duplicate reference values.", f)


def test_contradiction_zero_count_and_group_names_and_scope():
    assert writer.contradiction("No rows have a Simple_Building_Energy_Rating that disagrees with the first letter of Building_Energy_Rating.",
                                "F3. Rows where Simple_Building_Energy_Rating differs from the first letter of Building_Energy_Rating: 0 of 812,636.") is None
    assert writer.contradiction("The mean EUI for Renewable_Energy_Usage=Yes is 186.68, and for Renewable_Energy_Usage=No is 266.23.",
                                "F2. The record where Weather_File is Historical and Renewable_Energy_Usage is Yes: Energy_Use_Intensity 169.65") is None
    assert writer.contradiction("Neither number should be added to the 2025 collision total as newly reported collisions, since the "
                                "revisions data is historical and not new reports.",
                                'F7. Quoted from Publisher.html, paragraph 28: "Historical revisions data (CSV, 70.2 KB)"') is None


def test_correction_framing_goes():
    t = 'No, the correct statement is: "The total support budget would be 15 credits. There were 2 recorded rental events."'
    assert writer.clean_refs(t) == "No. The total support budget would be 15 credits. There were 2 recorded rental events."
    t2 = "The correct statement should be: 'Green areas cover 142,981.39 ha (58.46%) of Cape Town.'"
    assert writer.clean_refs(t2) == "Green areas cover 142,981.39 ha (58.46%) of Cape Town."
    assert writer.clean_refs("No. The share is 12%.") == "No. The share is 12%."


def test_lookup_of_many_matches_says_so():
    import facts
    row = {"Condition": "Dead", "ID": "07R3"}
    r = {"op": "lookup", "field": "Condition", "cond": "Condition = 'Dead'", "file": "DCC.json",
         "value": {"rows": [row], "matching_rows": 185}}
    assert facts.result_line(r, 2).startswith("The first of 185 records where Condition is Dead: ")
    r1 = dict(r, value={"rows": [row], "matching_rows": 1})
    assert facts.result_line(r1, 2).startswith("The record where Condition is Dead: ")


def test_copied_shot_sentence_with_an_identifier_is_still_off_topic():
    f = "F1. Storey A at 0.00 m; storey E at 13.40 m"
    t = "Storey E is 13.40 metres above storey A. No calendar days elapsed between the made and confirmed dates of order PO12."
    out, dropped = writer._prune(t, f, "How far above storey A is storey E?")
    assert "PO12" not in out and "13.40" in out


def test_pick_draft_prefers_the_draft_answering_every_ask():
    f = "F2. Northvale use per point: 2022 = 1,200.0, 2023 = 1,150.0 (percent change -4.17%)\nF3. Northvale total use: 2022 = 50,000, 2023 = 47,000 (percent change -6.00%)"
    q = "Did use per point change at the same rate as total use? Give both percentage changes."
    one = "Use per point fell from 1,200.0 to 1,150.0, a -4.17% change."
    both = "No. Use per point changed by -4.17% while total use changed by -6.00%."
    assert writer.pick_draft([both, one], f, lambda *_: None, q) == both


def test_pick_draft_prefers_a_lead_on_a_yes_no_question():
    f = "F2. Codes in the register: 13, 27 absent from the received file"
    q = "Are their codes present in the received file?"
    assert writer.pick_draft(["No. Codes 13 and 27 are absent.", "Codes 13 and 27 are absent."], f, lambda *_: None, q).startswith("No.")


def test_pick_draft_keeps_the_figures_and_borrows_an_agreed_lead():
    f = "F2. Codes 13 and 27 are absent from the received file"
    q = "Are their codes present in the received file?"
    out = writer.pick_draft(["No. They are absent.", "Codes 13 and 27 are absent from the received file."], f, lambda *_: None, q)
    assert out == "No. Codes 13 and 27 are absent from the received file."
    split = writer.pick_draft(["No. They are absent.", "Yes. They are present.", "Codes 13 and 27 are absent."], f, lambda *_: None, q)
    assert split == "Codes 13 and 27 are absent."


def test_repair_units_converts_a_mislabelled_fact_value():
    f = "F3. Northvale raster: Built-up (code 50) 392.13 km² = 39,212.91 ha (11.70%)"
    assert writer.repair_units("Built-up covers 39,212.91 km², 11.70% of the area.", f, lambda *_: None) == \
        "Built-up covers 392.13 km², 11.70% of the area."
    g = "F2. Westvale raster: Tree cover 32,000.03 ha (13.08%)"
    assert writer.repair_units("Tree cover is 32,000.03 km².", g, lambda *_: None) == "Tree cover is 32,000.03 ha."
    assert writer.repair_units("Tree cover is 32,000.03 ha.", g, lambda *_: None) == "Tree cover is 32,000.03 ha."
    assert writer.repair_units("The tile has 40 cells and 12 km of road.", g, lambda *_: None) == "The tile has 40 cells and 12 km of road."

