"""The general verdict rule (verdict.PREDICATES): a fact's predicate state answers any phrasing of its yes/no question and
stays silent on questions about something else. Paraphrases and near-misses from dev/trigger_generalisation.py (written
without reading other Test rows), plus a few negated forms."""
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
import verdict  # noqa: E402

CASES = [   # (token, expected answer to every paraphrase, paraphrases, near-misses that must stay silent)
    ("~active:1@trip|service", "Yes", [
        "Is this trip active on Saturday 7 November?",
        "Does trip 1234 run on Saturday?",
        "Is trip T42 in service on 7 November?",
        "Will this trip operate on the 7th?",
        "Is the trip scheduled to run that Saturday?",
        "Does that trip actually run on 7 November 2026?"], [
        "Which route does this trip belong to?",
        "Is this stop served on Saturday?"]),
    ("~next_day:1@arriv|trip|journey", "Yes", [
        "Does the arrival fall on the next calendar date?",
        "Does the trip arrive after midnight, on the next day?",
        "Is the arrival time past 24:00?",
        "Does this trip end on the following day?",
        "Is the arrival on the next service day?",
        "Does it arrive the day after it departs?"], [
        "What time does the next trip arrive?"]),
    ("~exists:1@Site_name", "Yes", [
        "Can a trim-aware check find missing Site_name text even though SQL reports no nulls?",
        "Are there blank Site_name values that only show up after trimming spaces?",
        "If I strip whitespace, do I find empty Site_name values that IS NULL misses?",
        "Can a whitespace-aware check find Site_name blanks that are not nulls?",
        "Does Site_name have empty strings even though there are no nulls?"], [
        "How many Site_name values are null?",
        "Can a trim-aware check find duplicate IDs?"]),
    ("~same:0@Height|Act_height", "Yes", [
        "Do Height > 0 and Act_height > 0 retain different numbers of trees?",
        "Would Height > 0 and Act_height > 0 leave different numbers of records?",
        "Do the Height and Act_height filters give different row counts?"], [
        "How many trees does Height > 0 keep?",
        "Which filter retains more species?"]),
    ("~same:0@Height|Act_height", "No", [
        "Is the number kept by Height > 0 the same as by Act_height > 0?",
        "Do Height > 0 and Act_height > 0 keep the same number of rows?"], []),
    ("~same:1@rnb_id|building|record", "Yes", [
        "Are 281 and 281 BIS linked to the same RNB building?",
        "Do both addresses belong to one building, the same record?",
        "Do 281 and 281 BIS point to the same building ID?",
        "Is 281 BIS the same building as 281?",
        "Do the two addresses share a building record?",
        "Are both addresses in the same RNB record?"], [
        "How many buildings are linked to 281?"]),
    ("~exists:1@gattung|genus", "Yes", [
        "Can we still identify its Latin genus?",
        "Is the Latin genus recorded for this tree?",
        "Do we know the genus even though the German name is blank?",
        "Is the gattung field filled for this tree?",
        "Can the tree's genus be determined from the record?",
        "Does the record still say which genus it is?"], [
        "Can we identify its planting year?"]),
    ("~complete:1@X6|group", "Yes", [
        "Does every group include all four recorded orientations?",
        "Is each group complete with all four orientations?",
        "Do all groups contain every orientation value?",
        "Does each matched group have all four X6 values?",
        "Is every orientation present in every group?",
        "Are all four orientations represented in each group?"], [
        "How many groups are there?"]),
    ("~match:1@Energy_Use_Intensity|EUI|reported|it", "Yes", [
        "Does it match the reported Energy_Use_Intensity to two decimals?",
        "Does the computed value equal the reported Energy_Use_Intensity?",
        "Does the formula reproduce the stored EUI?",
        "Is the reported value the same as the calculation, to two decimals?",
        "Do the calculated and reported Energy_Use_Intensity agree?",
        "Does my calculation match line 2's Energy_Use_Intensity?"], [
        "What is the Energy_Use_Intensity on line 2?"]),
    ("~exists:1@Coord_X|Coord_Y|projected|planar", "Yes", [
        "Are projected coordinates still available?",
        "Do the Coord_X and Coord_Y columns have values?",
        "Are the planar coordinates filled even though latitude is empty?",
        "Are positions available in the projected columns?"], [
        "Are the coordinates in WGS84?"]),
    ("~exists:1@Outremont", "No", [
        "Should I tell my colleague that there is no Outremont file in this package?",
        "Is the Outremont file absent from the package?"], []),
    ("~exists:1@leap day|February|29|date", "No", [
        "Did the hourly export drop leap day altogether?",
        "Was 29 February removed from the hourly file?"], []),
]


@pytest.mark.parametrize("token,want,para,near", CASES)
def test_paraphrases_follow_the_fact(token, want, para, near):
    for s in para:
        assert verdict.predicate_verdict(s, token) == want, s
    for s in near:   # silent: not a yes/no question, or about another subject
        assert not verdict.has_yes_no(s) or verdict.predicate_verdict(s, token) == "", s


# Phrasings written after the vocabulary was set (a second and a third round), checked for 'never the wrong answer':
# a phrasing the vocabulary does not know leaves the verdict to the guide, as before the rule.
LATER = [
    ("~active:0@trip|service", "No", "Is trip 88 running on Christmas Day?"),
    ("~active:0@trip|service", "No", "Can I take this trip on Boxing Day, or is it not operating?"),
    ("~active:1@trip|service", "Yes", "Does the 06:10 service operate on the holiday?"),
    ("~next_day:0@arriv|trip|journey", "No", "Does the final arrival spill over into the following day?"),
    ("~next_day:1@arriv|trip|journey", "Yes", "Does the trip finish after midnight?"),
    ("~exists:0@DHP", "No", "Are there any DHP values below zero?"),
    ("~exists:1@DHP", "Yes", "Does the history contain zero DHP readings?"),
    ("~exists:0@NetFloorArea|quantity", "No", "Is a NetFloorArea quantity attached to the spaces?"),
    ("~exists:0@NetFloorArea|quantity", "No", "Does the model carry typed NetFloorArea values?"),
    ("~exists:1@Coord_X|Coord_Y|projected|planar", "Yes", "Can I still map the trees using the projected Coord_X/Coord_Y fields?"),
    ("~same:1@rnb_id|building|record", "Yes", "Do the two street numbers resolve to a single building record?"),
    ("~same:0@rnb_id|building|record", "No", "Is it one and the same building for both addresses?"),
    ("~same:0@Height|Act_height", "No", "Are the Height > 0 and Act_height > 0 counts equal?"),
    ("~same:0@Height|Act_height", "Yes", "Do Height and Act_height disagree on how many rows are positive?"),
    ("~complete:0@hour|date", "No", "Does each date carry all 24 hourly records?"),
    ("~complete:0@hour|date", "No", "Is the hourly file complete for every day?"),
    ("~complete:1@X6|group", "Yes", "Within each matched group, are all four X6 orientations present?"),
    ("~match:0@Energy_Use_Intensity|EUI|reported|it", "No", "Is my recomputed EUI consistent with the reported one?"),
    ("~match:1@Energy_Use_Intensity|EUI|reported|it", "Yes", "Does the stored Energy_Use_Intensity check out against the formula?"),
    ("~match:0@cnt", "No", "Is cnt always equal to casual plus registered?"),
    ("~match:1@cnt", "Yes", "Does cnt add up to casual + registered on every row?"),
    ("~changed:1@reference|climate", "Yes", "Was the climate reference period revised in 2024?"),
    ("~changed:1@reference|climate", "No", "Did the reference climate stay the same throughout?"),
    ("~reachable:1@KLIA2", "Yes", "Is it still possible to get to KLIA2 before 08:45?"),
    ("~reachable:0@KLIA2", "No", "Will I make it to KLIA2 in time?"),
    ("~equivalent:0@household", "No", "Is energy per account the same thing as household consumption?"),
    ("~equivalent:0@household", "No", "Can I report this figure as average household use?"),
    ("~joinable:0@instant", "No", "Is instant a safe key to link the daily file with the hourly file?"),
    ("~exists:1@gattung|genus", "Yes", "Is the genus still stated in the native record?"),
    ("~unique:1@INV_TYPE|EMP_NO", "Yes", "Is the INV_TYPE + EMP_NO combination unique in the snapshot?"),
]
LATER += [
    ("~active:1@trip|service", "Yes", "On 25 December, is the 07:15 trip still on the timetable?"),
    ("~active:0@trip|service", "No", "Will service T3 be running on that public holiday?"),
    ("~next_day:1@arriv|trip|journey", "Yes", "Is the trip's last arrival dated the day after its service day?"),
    ("~exists:0@DHP", "No", "Do any trees in this file have a DHP of zero or less?"),
    ("~exists:1@Site_name", "Yes", "Would a check that trims spaces catch blank Site_name entries?"),
    ("~exists:0@NetFloorArea|quantity", "No", "Can a validator read NetFloorArea directly from the IFC quantities?"),
    ("~exists:1@gattung|genus", "Yes", "Even with the German name missing, is the genus on record?"),
    ("~same:1@rnb_id|building|record", "Yes", "Are both addresses tied to one RNB ID?"),
    ("~same:0@rnb_id|building|record", "No", "Do 12 and 12 BIS share their building record?"),
    ("~same:0@Height|Act_height", "Yes", "Do the counts under Height > 0 and Act_height > 0 differ?"),
    ("~complete:1@X6|group", "Yes", "Is the orientation set full in every group of X6?"),
    ("~complete:0@hour|date", "No", "Are all 24 hours recorded on each date?"),
    ("~match:1@Energy_Use_Intensity|EUI|reported|it", "Yes", "Does my EUI calculation agree with the file's value?"),
    ("~match:0@cnt", "No", "Is cnt identical to casual + registered everywhere?"),
    ("~changed:1@reference|climate", "Yes", "Has GRDF moved to a new climate reference?"),
    ("~changed:0@reference|climate", "No", "Did the climate reference change between 2022 and 2024?"),
    ("~reachable:1@KLIA2", "Yes", "Can I still get to KLIA2 by 08:45?"),
    ("~reachable:0@KLIA2", "No", "Is reaching KLIA2 by 08:45 still feasible?"),
    ("~equivalent:0@household", "No", "Does that per-account figure represent household use?"),
    ("~joinable:0@instant", "No", "Can instant be used to join day.csv and hour.csv?"),
    ("~unique:1@INV_TYPE|EMP_NO", "Yes", "Does INV_TYPE with EMP_NO identify each row uniquely?"),
    ("~unique:0@INV_TYPE|EMP_NO", "No", "Are there no duplicate INV_TYPE/EMP_NO pairs?"),
    ("~exists:1@Coord_X|Coord_Y|projected|planar", "Yes", "Are Coord_X and Coord_Y populated?"),
    ("~exists:1@Outremont", "Yes", "Is an Outremont file included in the package?"),
]

@pytest.mark.parametrize("token,want,s", LATER)
def test_later_phrasings_are_right_or_silent(token, want, s):
    assert verdict.predicate_verdict(s, token) in (want, "")


# --- a 'No.' answer must not restate the claim it denies (2026-11-13) ---

def test_restated_claim_after_a_no_lead_is_dropped():
    # 'No. The latest end date is 20311231. This means every line in the feed runs on every date up to 20311231.': the
    # verdict is denied by the answer's own last sentence (twin of aa6b4cf0 and 30fe1345).
    q = "What is the latest end date in the calendar? Does that mean every line in the feed runs on every date up to then?"
    a = "No. The latest end date in the calendar is 20311231. This means every line in the feed runs on every date up to and including 20311231."
    assert verdict.drop_restated_claim(q, a) == "No. The latest end date in the calendar is 20311231."


def test_a_denial_or_another_fact_is_kept():
    q = "What is the latest end date in the calendar? Does that mean every line in the feed runs on every date up to then?"
    a = "No. The latest end date is 20311231. That does not mean every line in the feed runs on every date up to then."
    assert verdict.drop_restated_claim(q, a) == a                      # the sentence denies the claim: it stays
    b = "Yes. This means every line in the feed runs on every date up to then."
    assert verdict.drop_restated_claim(q, b) == b                      # a 'Yes' lead agrees with the sentence
    c = "No. The count is 4."
    assert verdict.drop_restated_claim("How many trips run? Does that mean the table is small?", c) == c


def test_is_that_a_or_b_names_its_answers_and_gets_no_yes_no_lead():
    # 'Is that everyone in a crash involving a tram, or everyone linked to the tram itself? Give both counts.' was led
    # 'No.' before two right counts (twin of 2b40448a); a second clause that asks again still wants Yes or No.
    assert not verdict.has_yes_no("Our slide says 41 casualties. Is that everyone in a crash involving a tram, or everyone linked to the tram itself? Give both counts.")
    assert verdict.has_yes_no("Can I put 41 in the summary, or would that be misleading?")
    assert verdict.has_yes_no("Is 41 the count for the ward, or is that the wrong date?")
    assert verdict.has_yes_no("Is the count for the ward right, or not?")
    assert verdict.has_yes_no("Was it built then, or what construction year should we use?")   # the second clause asks on (fe1de9b3)
