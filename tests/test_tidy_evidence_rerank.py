"""Writer tidy pass, evidence re-cut and the citation filter / rank fusion (batch 2026-11-23, run h1 patterns)."""
import os
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
os.environ.setdefault("G4G_RERANK", "0")

import writer, textfacts, agent


def test_tidy_same_polarity_token_dropped():
    t = "No. The new net total would be 125,851. No, it would not pass a 125,000 benchmark."
    assert writer.tidy_answer(t, "No") == "No. The new net total would be 125,851. It would not pass a 125,000 benchmark."


def test_tidy_opposite_polarity_dropped_only_with_python_verdict():
    t = "No. For Tree_code 607 the Age is 0. Yes, an Age of 0 does establish that the tree was newly planted."
    assert "Yes, an Age" not in writer.tidy_answer(t, "No")
    assert writer.tidy_answer(t, "") == t          # the model's own lead: left alone


def test_tidy_restated_sentence_dropped():
    t = ("No. The mapped part contains 40.68 ha of Mangroves (code 95), so it is not possible to put zero in that column. "
         "The mapped part contains 40.68 ha of Mangroves-class cells, so it is not possible to report a zero for this column.")
    out = writer.tidy_answer(t, "No")
    assert out.count("40.68") == 1


def test_tidy_keeps_new_information():
    t = "Yes. The estimated charge for corridor 119 is EUR 766.09. An EUR 800 budget is sufficient at EUR 12 per m2."
    assert writer.tidy_answer(t, "Yes") == t


def test_tidy_keeps_a_reason_sharing_words():
    t = "No. The blank class-2 cell does not mean its ground elevation is zero. Class 2 elevations range from 1.81 to 9.63 metres."
    assert writer.tidy_answer(t, "No") == t


def test_recut_finds_the_answer_number():
    fact = ("ethekwini_north_2021.tif inside eThekwini (municipalities.geojson): 204,420.86 ha of valid cells (geodesic cell areas); "
            "by class: Dense forest (code 1) 12,345.67 ha; Grassland (code 30) 9,876.54 ha; Mangroves (code 95) 40.68 ha (0.02%)")
    line = "SRC_a | ethekwini_north_2021.tif, class areas inside eThekwini | " + fact[:120]
    ans = "No. The mapped part contains 40.68 ha of Mangroves."
    out = agent.order_evidence([line], ans, {line: fact})
    assert "40.68" in out[0].split(" | ", 2)[-1]
    assert len(out[0].split(" | ", 2)[-1]) <= 124


def test_recut_leaves_a_claim_that_has_the_number():
    line = "SRC_b | gattung, both layers | Tilia 438"
    assert agent.order_evidence([line], "Tilia appears 438 times.", {line: "Tilia 438 of 1,233"}) == [line]


def test_clean_refs_keeps_the_sentence():
    t = ("No. We should not simply use the whole trip table's count because F3 states that only 4 out of 2,746 active trips "
         "prohibited bicycles.")
    out = writer.clean_refs(t)
    assert "4 out of 2,746" in out and "F3" not in out and "the records state that" in out


def test_clean_refs_prepositions():
    assert writer.clean_refs("This comes from F2, which gives the mean of 2,972 records.") == \
        "This comes from the records, which gives the mean of 2,972 records."
    assert "F4" not in writer.clean_refs("The share is 12% according to F4 and F5.")


def test_bare_lead_pattern():
    assert writer.BARE_LEAD.fullmatch("No.") and writer.BARE_LEAD.fullmatch(" Yes ")
    assert not writer.BARE_LEAD.fullmatch("No. There are 22 features.")


def test_citation_lines():
    assert textfacts.CITATION.search("Heal Place 2014;29:95–103. pmid:25024120 View Article PubMed/NCBI Google Scholar")
    assert textfacts.CITATION.search("Transp Policy. 2006;13(3):177–90.")
    assert textfacts.CITATION.search("Citation: Elorduy JL, Pino Y, Gento ÁM (2025) Assessing public transport accessibility")
    assert not textfacts.CITATION.search("Conducted between January and June 2022, the survey assessed 431 bus stops in Burgos.")
    assert not textfacts.CITATION.search("Over 3.2 million people were considered marginalised in the pragmatic scenario.")


def test_fuse_without_reranker_keeps_word_order_minus_citations():
    cands = [(9, "p1", "Transp Policy. 2006;13(3):177–90.", "s"), (5, "p2", "68.91% of the bus stops meet the width.", "s")]
    out = textfacts._fuse("What share of stops meet the width?", [], cands)
    assert [c[2] for c in out] == ["68.91% of the bus stops meet the width."]


def test_tidy_keeps_second_ask_answer():
    q = "Is the 2025 file the newest snapshot? Is the certificate year an expiry date?"
    t = "Yes. No, the certificate year itself is not an expiry date; it starts the validity period."
    assert "not an expiry date" in writer.tidy_answer(t, "Yes", question=q)


def test_tidy_never_leaves_only_the_lead():
    q = "Does room 3-1 starting at Z=14.30 m show a unit error?"
    out = writer.tidy_answer("No. Yes, the body of room 3-1 starts at model-world Z=14.30 m.", "No", question=q)
    assert out.startswith("No. ") and "14.30" in out
