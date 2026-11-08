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

