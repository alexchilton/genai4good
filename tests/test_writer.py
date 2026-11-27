"""The answer writer's Python checks. Each test names the wrong answer it prevents."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
import agent
import verdict
import writer


def test_refusal_retry_does_not_replace_a_good_first_draft():
    # The retry after a refusal was accepted whatever it said: 50c85974 had the answer in draft 1 and lost it.
    facts = "F1. Total trees: 1,571.\nF2. Records with a blank end-date: 1,571."
    assert writer.pick_draft(["There are 1,571 tree records.", "The supplied data does not give the count."], facts, print) \
        == "There are 1,571 tree records."


def test_forced_no_does_not_carry_the_guides_refusal_as_its_reason():
    # On cannot_determine the guide's "The provided passages do not contain information about ..." became the Reason
    # fact, and the 3B copied it into the answer (104 of 232 such rows).
    q = "Can we label this dashboard 'all buildings in Lille' from this download?"
    v, reason, _, _ = verdict.first_verdict(q, {"verdict": "cannot_determine"}, {}, True,
                                            "The provided passages do not contain information about the dashboard label.")
    assert v == "No" and reason == ""
    v, reason, _, _ = verdict.first_verdict(q, {"verdict": "cannot_determine"}, {}, True, "A blank height is missing, not 0 m.")
    assert reason == "A blank height is missing, not 0 m."


def test_figure_free_answer_cites_the_passage_it_uses():
    # An answer without numbers kept the operation order, so its one evidence line was an unrelated quote.
    ev = ["SRC_a | report.pdf, page 2 | Bus stops were surveyed in 2023.",
          "SRC_a | report.pdf, page 9 | Braille and audio information are non-critical requirements."]
    ans = "No. The paper calls Braille and audio information non-critical, a classification, not a finding."
    assert agent.order_evidence(ev, ans)[0].endswith("non-critical requirements.")



def test_an_invented_number_drops_its_clause_not_the_facts_before_it():
    # v25 f66e1f41: the true raw maximum 415.25 went with an invented p95, and the retry refused the whole question
    facts = "F5. surface.tif minus terrain.tif inside Eastern blocks: mean 2.2530, min -0.3595, max 415.2468 (metres)."
    text = "The raw maximum difference is 415.25 m, and the p95 after filtering is 112.43 m."
    kept, _ = writer._prune(text, facts, "What is the raw maximum and the p95?", trim=True)
    assert "415.25" in kept and "112.43" not in kept


def test_answer_does_not_cite_the_verdict_label():
    # v25 0296d851: "but the verdict states they are not invalid" quotes our fact label to the officer
    assert "verdict" not in writer.clean_refs("No. 51.44% are blank, but the verdict states they are not invalid.")


def test_clause_cut_never_splits_inside_brackets():
    # v26 1253846b: the answer became "The pair [StudyArea1." and lost the second area
    facts = "F1. StudyArea1 cost 12 units; StudyArea2 cost 9 units."
    kept, _ = writer._prune("The pair [StudyArea1, StudyArea2] costs 21 units, covering 40 ha.", facts, "Which pair?", trim=True)
    assert "[StudyArea1." not in kept


def test_clause_cut_never_leaves_a_year_lead_in_as_the_answer():
    # v27 bacc0272: "For January 2024, GRDF gave 8011.0 GWh ..." became the answer "For January 2024."
    facts = "F1. GRDF January 2024: raw network consumption 8,011.00 GWh."
    kept, _ = writer._prune("For January 2024, GRDF gave a corrected 6424.0 GWh.", facts, "What did GRDF give for January 2024?", trim=True)
    assert kept == ""


def test_a_sampled_draft_with_an_invented_number_is_never_kept():
    # Lever 3: a temperature-0.6 draft carries more numbers, so pick_draft would prefer it; an invented one must not win
    import llm
    facts = "F1. Total trees: 1,571."
    row = {"Question": "How many trees are there?", "Context": ""}
    replies = iter(["There are 1,571 trees, 312 of them oaks.", "There are 1,571 trees."])
    writer.chat = lambda *a, **k: next(replies)
    try:
        got = writer.sampled_drafts([], row, facts, "", llm.Budget(), print)
    finally:
        writer.chat = llm.chat
    assert got == ["There are 1,571 trees."]


def test_a_sampled_draft_never_swaps_the_asked_figure_for_another_files():
    # Regression 68 dev06n: a sample quoting tpo-groups.csv's 20.48%, 146 and 713 beat the right 20.22% on number count
    facts = "F1. Zones of type Area: 20.22% (zones.geojson).\nF2. Records of type Area: 146 of 713, 20.48% (tpo-groups.csv)."
    row = {"Question": "What share of the zones are of type Area?", "Context": "", "Source_IDs": "[]"}
    replies = iter(["20.22% of the zones are of type Area.", "146 of 713 records, 20.48%, are of type Area.",
                    "146 of 713 records, 20.48%, are of type Area."])
    writer.chat = lambda *a, **k: next(replies)
    import llm
    name, writer.tools.name = writer.tools.name, lambda s: "zones.geojson"
    try:
        got = writer.write_answer(row, facts.split("\n"), "", llm.Budget(), "", print)
    finally:
        writer.chat, writer.tools.name = llm.chat, name
    assert "20.22" in got and "20.48" not in got


def test_comparison_that_contradicts_its_own_numbers_is_caught():
    # 289a8f13 (v16-v31): "a higher mean Act_height (8.72) compared to Ballinteer-Marley, ... a mean Act_height of 9.24";
    # 076e61fe: "Garissa has the lower share (35.35% vs 24.21%)". The judge caps a contradicted element at half.
    assert writer.wrong_order("Foxrock-Carrickmines has more records (2,483) and a higher mean Act_height (8.72) compared to "
                              "Ballinteer-Marley, which has 823 records and a mean Act_height of 9.24.")[1:] == ("higher", 8.72, 9.24)
    assert writer.wrong_order("For pragmatic one-hour access, Garissa has the lower share (35.35% vs 24.21%).")[1:] == ("lower", 35.35, 24.21)
    # 539eea94 (v32): "code-9" counted as a figure, so the sentence had 2 numbers for 1 comparative and was skipped.
    assert writer.wrong_order("Between Harbour-crossing and Northern pocket, code-9 point records are selected more in Northern "
                              "pocket with 282,068 records, compared to Harbour-crossing with 712,739 records.")[1:] == ("more", 282068.0, 712739.0)
    assert writer.pick_draft(["Garissa has the higher share (35.35% vs 24.21%).", "Garissa has the lower share (35.35% vs 24.21%)."],
                             "35.35% 24.21%", lambda *_: None).startswith("Garissa has the higher")


def test_differences_and_adjectives_are_not_read_as_wrong_comparisons():
    # Each of these was flagged by a first version of the check and would have cost a redraft of a correct answer.
    for ok in ("Among the 14,933 records with a height band, we can use the mean of the lower edges, which is 8.98 meters.",   # dddf2c7b
               "DCC.json: 22 ID values occur more than once, covering 160 records.",                                       # 70c29c7b
               "The detached-house group used 0 kWh more on average than purpose-built flats in the 2024 sample.",          # 1d6a4082
               "The electricity sample (23,484,625 dwellings) is 4,542,606 larger than the gas sample (18,942,019 dwellings).",
               "Wajir has lower total transport-asset ownership (10.7 vs 14.5)."):
        assert writer.wrong_order(ok) is None, ok


def test_a_contradicted_comparative_left_by_every_draft_is_flipped():
    # 076e61fe (v33): every candidate kept one reversed comparison and the answer named the wrong county as lower.
    s = ("Wajir has lower total transport-asset ownership (10.7%) compared to Garissa (14.5%). Garissa has the lower "
         "pragmatic one-hour access share (27.95%) compared to Wajir (15.12%).")
    assert writer.fix_order(s) == ("Wajir has lower total transport-asset ownership (10.7%) compared to Garissa (14.5%). Garissa "
                                   "has the higher pragmatic one-hour access share (27.95%) compared to Wajir (15.12%).")
    assert writer.wrong_order(writer.fix_order(s)) is None
    ok = "Foxrock-Carrickmines has 2,483 records, more than Ballinteer-Marley (823)."
    assert writer.fix_order(ok) == ok


def test_stray_yes_no_lead_dropped_only_without_a_yes_no_part():
    """v34 470ed480 went out as 'No. Mandera qualifies ...' to a question with no yes/no part; c7c8644a's '— is that the
    flight date?' and 35914c48's ': is that a valid match?' are yes/no and must keep their lead."""
    from verdict import drop_stray_lead
    assert drop_stray_lead("How many point records are in this tile?", "No. There are 6,373,072 point records.") == "There are 6,373,072 point records."
    assert drop_stray_lead("For the source line, when was this survey flown? The LAZ header says 22 November 2019 — is that the flight date?",
                           "No. The header date is the file's creation.").startswith("No. ")
    assert drop_stray_lead("Check objectid 1 in each: is that a valid match?", "No. objectid 1 names different trees.").startswith("No. ")
    assert drop_stray_lead("Is the record complete?", "No. 12 rows are blank.").startswith("No. ")
    assert drop_stray_lead("How many trees are listed?", "No, the inventory lists none.") == "No, the inventory lists none."


def test_arithmetic_rounds_half_up():
    # 1123.5 x 2.67 is 2999.745; f"{x:.2f}" printed 2999.74 (the float just below), the label is 2999.75 (125fe809, HALF_UP).
    text, _ = writer.repair_arithmetic("The energy is 1123.5 x 2.67 = 2999.74 kWh.", "F1. 1123.5 W", "for 2.67 MWh", log=lambda *a: None)
    assert "= 2999.75 kWh" in text


def test_guard_keeps_a_half_up_rounding_of_a_fact():
    # A fact 2999.745 written as 2999.75 is the fact rounded, not an invented number; round() alone said 2999.74 and dropped it.
    assert writer._numbers_ok("It uses 2999.75 kWh.", "F1. energy 2999.745 kWh", "") is None
