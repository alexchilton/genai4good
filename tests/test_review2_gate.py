"""Regression gate for the merged worker fixes (run h9): a fact value relabelled in another unit, an absence that is a
premise on the sentence's own count/recommendation, and a lead that outranked the question's key values. Invented
places, files and values only."""
import sys, types
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
sys.modules.setdefault("llm", types.SimpleNamespace(chat=None, CAN_THINK=False))

import writer


def test_a_fact_value_relabelled_in_another_unit_is_rejected():
    facts = "F1. The cleared plot covers 4,232.00 ha = 42.32 km² of the valley."
    keep, dropped = writer._prune("The cleared plot covers 4,232.00 km² of the valley.", facts, "How large is the plot?")
    assert "4,232.00 km²" not in keep and dropped == 1     # hectares value written in km²
    keep, _ = writer._prune("The cleared plot covers 42.32 km² (4,232.00 ha) of the valley.", facts, "How large is the plot?")
    assert "42.32 km²" in keep and "4,232.00 ha" in keep


def test_a_unit_synonym_is_not_a_conflict():
    facts = "F1. The mast is 13.40 m tall and the hall is 8.00 m high."
    keep, dropped = writer._prune("The mast is 13.40 metres tall and the hall is 8.00 metres high.", facts, "How tall is the mast?")
    assert "13.40 metres" in keep and dropped == 0


def test_a_missing_field_that_defines_the_counted_set_is_not_a_refusal():
    t = ("The list covers 12 sites with a label. For sites that have a label but are missing a contact, "
         "7 need review.")
    facts = "F1. The list covers 12 sites with a label.\nF2. Sites with a label and a blank contact: 7."
    out = writer.tidy_answer(t, "No", print, "How many sites with a label have no contact?", facts)
    assert "7 need review" in out and "missing a contact" in out


def test_a_missing_premise_before_a_recommendation_is_not_a_refusal():
    t = "The roof height is 88.24 m². Since the ridge height is missing, we should record the roof height as zero."
    facts = "F1. Roof height: 88.24 m²."
    out = writer.tidy_answer(t, "No", print, "Should we record the roof height as zero or drop the roof?", facts)
    assert "we should record the roof height as zero" in out


def test_a_refusal_of_the_asked_measure_beside_its_number_still_goes():
    t = "The register does not provide a clear share of the bays. There are 186 bays, 14.29% of all bays."
    facts = "F1. Bays: 186 (14.29% of all bays)."
    out = writer.tidy_answer(t, "No", print, "What share of all bays are these?", facts)
    assert "does not provide" not in out and "14.29%" in out


def test_a_lead_does_not_outrank_the_question_s_key_values():
    facts = "F1. Codes in the register: 13 and 27 are absent from the received file."
    q = "Are their codes present in the received file?"
    assert writer.pick_draft(["No. The codes are absent.",
                              "The codes are absent; 13 and 27 are missing from the received file."],
                             facts, print, q) == "No. The codes are absent; 13 and 27 are missing from the received file."   # figures kept, agreed lead borrowed
    # at equal fact numbers the lead still wins
    assert writer.pick_draft(["No. Codes 13 and 27 are absent.", "Codes 13 and 27 are absent."],
                             facts, print, q).startswith("No.")
