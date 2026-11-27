"""Evidence ordering: the one line that is submitted must print the answer's values, not a figure that merely rounds to
one, and must not stop inside a word or a numeral. Invented places and values only."""
import os
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
os.environ.setdefault("G4G_RERANK", "0")

import agent


def test_a_decimal_figure_does_not_stand_for_an_integer_answer():
    # a coordinate that happens to round to the answer's count must not anchor the re-cut window
    fact = ("Site ZX-1: centre longitude 3.0718, latitude 50.6100; "
            "addresses: 8 (source A 5, source B 3)")
    line = "SRC_p | site.json, record ZX-1 | Site ZX-1: centre longitude 3.0718, latitude 50.6100"
    out = agent.order_evidence([line], "Site ZX-1 has 3 links from source B.", {line: fact})
    claim = out[0].split(" | ", 2)[-1]
    assert "source B 3" in claim and "addresses: 8" in claim


def test_recut_window_prints_the_most_answer_values():
    fact = ("Block summary: recorded 949; other tally 37; adjusted total 905.89; change -43.11")
    line = "SRC_r | block.csv, summary | Block summary: recorded 949; other tally 37"
    out = agent.order_evidence([line], "The adjusted total is 905.89 and the change is -43.11.",
                               {line: fact})
    claim = out[0].split(" | ", 2)[-1]
    assert "905.89" in claim and "-43.11" in claim


def test_a_claim_cut_inside_a_word_is_completed_not_shortened():
    fact = "The inventory adds a secondary namespace of records for every mapped stem."
    line = "SRC_q | inventory.csv, namespaces | The inventory adds a secondary namesp"
    out = agent.finish(line, fact)
    assert out.split(" | ", 2)[-1].endswith("namespace")


def test_a_claim_cut_inside_a_number_is_completed_not_rounded():
    fact = "Quoted from report.pdf, page 4: the recorded mean rose to 12.45 metres after the repair."
    line = "SRC_w | report.pdf, page 4 | the recorded mean rose to 12.4"
    out = agent.finish(line, fact)
    assert out.split(" | ", 2)[-1].endswith("12.45")


def test_a_claim_cut_inside_a_word_is_re_cut_around_the_answer_value():
    fact = ("Long preamble about the site and its surrounds. Later the table gives 72,900 records "
            "in the namespace, which is the value the question asks for.")
    line = "SRC_e | inventory.json, prefix | " + fact[:60]
    out = agent.order_evidence([line], "There are 72,900 records.", {line: fact})
    assert "72,900 records" in out[0].split(" | ", 2)[-1]


def test_fact_evidence_cites_the_file_the_fact_names():
    lines = ["F1. Verdict on the yes/no part: No.",
             "F2. Records: 100 (file survey.csv).",
             "F3. Guide: \"Use the frozen files.\""]
    out = agent.fact_evidence(lines, "There are 100 records.", {"SRC_s": "survey.csv", "SRC_t": "notes.csv"})
    assert len(out) == 1
    sid, loc, claim = out[0].split(" | ", 2)
    assert sid == "SRC_s" and "survey.csv" in loc and "100" in claim


def test_fact_evidence_cites_a_file_named_inline_in_a_record_fact():
    lines = ["F1. Verdict on the yes/no part: No.",
             "F2. Site ZX-9 in details.json: addresses 8 (source A 5, source B 3); plots 4."]
    out = agent.fact_evidence(lines, "Site ZX-9 has 3 links from source B.",
                              {"SRC_d": "details.json", "SRC_e": "data.csv"})
    assert len(out) == 1 and out[0].startswith("SRC_d | ") and "details.json" in out[0].split(" | ", 2)[1]


def test_fact_evidence_never_guesses_a_source():
    lines = ["F2. Records: 100 (file survey.csv)."]
    assert agent.fact_evidence(lines, "There are 100 records.", {"SRC_s": "other.csv"}) == []


def test_url_parts_are_not_answer_figures():
    assert agent.answer_wants("see https://example.org/items?limit=1") == []
    assert agent.answer_wants("the value is 7") == [(7.0, 0)]


def test_an_integer_printed_with_a_zero_fraction_still_matches():
    # 594067.0 is the same value as 594,067; only a fractional figure is refused for an integer answer
    assert agent.match_number(594067.0, 594067.0, 0)
    assert not agent.match_number(3.5, 4.0, 0)
    assert agent.match_number(13.593475, 13.59, 2)
