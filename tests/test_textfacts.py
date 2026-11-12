"""Report text (PDF / HTML papers). Each test names the wrong answer it prevents."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
import textfacts

ACCRA = ["Predictors of urban green space use\nA. Kofi AmegahID\n1*, Kelvin Yeboah\nPLOS ONE 2023",
         "Table 4. Benefits of green spaces to users (n = 57).\nImprovement in physical health from use of green spaces\nYes 3 (5.3)\nNo 54 (94.7)\n"
         "Frequency of green space use (n = 57)\nDaily 8 (14.0)\n1x/Week 14 (24.6)\n2-3x/Week 13 (22.8)"]
KENYA = ["Mapping geographical inequalities in access\nPeter M. Macharia et al. 2021", "Wajir 15.12 19.13"]


def fake(monkeypatch):
    docs = {"a": ("accra.pdf", ACCRA), "k": ("kenya.pdf", KENYA)}
    monkeypatch.setattr(textfacts.tools, "name", lambda s: docs[s][0])
    monkeypatch.setattr(textfacts, "pages", lambda s: [(f"{docs[s][0]}, page {i + 1}", t) for i, t in enumerate(docs[s][1])])


def test_context_paper_keeps_only_that_paper(monkeypatch):
    # Every paper of the packet was searched, so Accra questions were answered with Kenya sentences (0f0bc4fc).
    fake(monkeypatch)
    assert textfacts.scope(["a", "k"], "Amegah et al. (2023), supplied paper.") == ["a"]
    assert textfacts.scope(["a", "k"], "No paper named.") == ["a", "k"]


def test_survey_block_rows_reach_the_facts(monkeypatch):
    # 'Yes 3 / No 54' under a heading the question describes never matched (the label is just 'Yes'), so the 3B said
    # "5% and 47%" when asked how many users reported better physical health (11a6a660).
    fake(monkeypatch)
    f = textfacts.section_facts("How many green-space users said their physical health had improved?", ["a"])
    assert f and "Yes 3" in f[0][0] and "No 54" in f[0][0]
    g = textfacts.section_facts("Among the green-space users, how many said they went at least once a week, by frequency of use?", ["a"])
    assert g and "1x/Week 14" in g[0][0] and "2-3x/Week 13" in g[0][0]   # labels that start with a digit


def test_metadata_json_without_metadata_in_its_name_is_read(tmp_path, monkeypatch):
    # Only files named '*metadata*' were read, so Collection.json ('acquisition deliberately stopped before completing
    # the city') never reached the facts and 'all buildings in Lille' could not be refuted from it.
    import json
    f = tmp_path / "Collection.json"
    f.write_text(json.dumps({"publisher": "RNB", "selection_method": "acquisition deliberately stopped before completing the city"}))
    g = tmp_path / "Records.json"
    g.write_text(json.dumps([{"id": 1}, {"id": 2}]))
    files = {"c": f, "r": g}
    monkeypatch.setattr(textfacts.tools, "name", lambda s: files[s].name)
    monkeypatch.setattr(textfacts.tools, "path", lambda s: files[s])
    assert textfacts.meta_json("c") and not textfacts.meta_json("r")
    out = textfacts.xml_facts("What does the collection record say about the selection method of the city?", ["c", "r"])
    assert any("deliberately stopped" in x[0] for x in out)


def test_scanned_pdf_and_map_image_are_read_by_ocr(monkeypatch):
    # The image-only PDF (61 characters over 8 pages) and the two Tombstone map JPGs gave the 3B nothing: it answered
    # "The supplied data does not give the date of the Tombstone map" for a map dated July 1886.
    # A .tif is a GeoTIFF raster and must never be sent to OCR.
    names = {"p": "scan.pdf", "j": "map.jpg", "t": "dem.tif"}
    monkeypatch.setattr(textfacts.tools, "name", lambda s: names[s])
    monkeypatch.setattr(textfacts.tools, "pdf_pages", lambda s: ["", " 3 "])
    monkeypatch.setattr(textfacts.tools, "ocr_pages", lambda s: ["Streets not paved. Board Sidewalks."] if s != "t" else 1 / 0)
    monkeypatch.setattr(textfacts.tools, "text", lambda s: "")
    assert textfacts.pages("p")[0][1].startswith("Streets not paved")
    assert textfacts.pages("j")[0][1].startswith("Streets not paved")
    assert textfacts.pages("t") == [("dem.tif", "")]


def test_this_percentage_sentence_keeps_its_subject(monkeypatch):
    # The fact list quoted "This percentage increases to 73.33% ..." without the sentence that says what the percentage
    # is, and the 3B answered "the report does not provide ... any critical-access percentage" (39bbd4e0).
    page = ("Critical requirements are shown in Fig 2. 68.91% of the bus stops meet all critical requirements for access "
            "to the bus stop. This percentage increases to 73.33% when excluding bus stops that were not analysed.")
    monkeypatch.setattr(textfacts.tools, "name", lambda s: "burgos.pdf")
    monkeypatch.setattr(textfacts, "pages", lambda s: [("burgos.pdf, page 9", page)])
    f = textfacts.text_facts("Can we say almost 69% of bus stops were fully accessible, from the critical-access percentage?", ["b"], 2, "")
    assert any("68.91%" in x[0] and "73.33%" in x[0] for x in f)


# --- sentence retrieval on reports: synthetic twins of four Test misses (2026-11-13) ---

def fake_doc(monkeypatch, name, texts):
    monkeypatch.setattr(textfacts.tools, "name", lambda s: name)
    monkeypatch.setattr(textfacts, "pages", lambda s: [(f"{name}, page {i + 1}", t) for i, t in enumerate(texts)])


def test_plural_of_a_short_word_matches_its_singular(monkeypatch):
    # Words were compared by their first 6 letters, so 'theft' never met 'thefts': the one sentence with the counts
    # shared a single word with the question and was dropped; the answer was a refusal (twin of 29606bcf, crash/crashes).
    fake_doc(monkeypatch, "harbour.pdf", ["The port authority opened a new office in 2030. Staff numbers rose to 48 that year.\n"
                                           "Of the 52,000 harbour posts, 4,100 were reports of thefts at the quay."])
    f = textfacts.sentence_facts("Roughly what share of the posts were theft reports?", ["h"])
    assert any("4,100 were reports of thefts" in x[0] for x in f)
    assert textfacts._key("crashes") == textfacts._key("crash") and textfacts._key("houses") == textfacts._key("house")
    assert textfacts._key("glass") != textfacts._key("gas")


def test_running_header_and_page_number_leave_the_page_text():
    # Every page of a journal PDF opened with 'Journal | doi | March 3, 2031 4 / 6', so each page's first sentence held
    # '2031' and outranked the real answer when the question quoted that year (twin of a7e846be).
    pg = [f"Harbour Review | https://doi.org/10.99/hr.77 March 3, 2031 {i} / 6\nBody of page {i} stays here.\n{i}" for i in range(1, 7)]
    out = textfacts._strip_running(pg)
    assert all("2031" not in t and "Harbour Review" not in t for t in out)
    assert out[2] == "Body of page 3 stays here."
    plain = ["Annual audit of quays\nIt covers 12 quays.", "Method\nEach quay was walked twice.", "Results\nNine quays passed."]
    assert textfacts._strip_running(plain) == plain          # first lines that differ are headings, not a running line


def test_sentence_cut_by_a_page_break_is_one_sentence(monkeypatch):
    # Sentences were built page by page: '... 52,000 harbour posts, of which' ended page 1 and '4,100 were theft reports'
    # began page 2, so no sentence held both counts and the share could not be given (twin of 29606bcf).
    fake_doc(monkeypatch, "harbour.pdf", ["The office opened in 2030. The crew logged 52,000 harbour posts, of which",
                                           "4,100 were theft reports, covering 2,900 separate thefts. The crew then mapped each quay."])
    f = textfacts.sentence_facts("How many harbour posts were theft reports?", ["h"])
    hit = [x for x in f if "52,000" in x[0] and "4,100" in x[0]]
    assert hit and hit[0][2] == "harbour.pdf, page 1 to page 2"
    assert not any(x[0].endswith('of which"') for x in f)    # the half sentence is not offered on its own


def test_when_question_finds_the_stated_period(monkeypatch):
    # 'What period was the fieldwork carried out in?' shares no word with 'Measured between March and August 2028', so
    # only the 2031 citation reached the writer and it gave the publication year as the fieldwork year (twin of a7e846be).
    fake_doc(monkeypatch, "veldt.html", ["Citation: Brandt K (2031) Kerb heights at tram halts in Veldt. Journal of Kerbs 4(2).",
                                          "Measured between March and August 2028, the audit covered every platform edge.",
                                          "Veldt has 212 tram halts on four lines.", "The halts in Veldt were surveyed by two teams of 3 people."])
    f = textfacts.sentence_facts("Is this a 2031 survey of the Veldt halts? What period was the fieldwork actually carried out in?", ["v"])
    assert any("between March and August 2028" in x[0] for x in f)
    g = textfacts.sentence_facts("How many people were in each survey team in Veldt?", ["v"])
    assert not any("between March and August 2028" in x[0] for x in g)   # a period sentence enters only for a 'when' question


def test_when_as_a_conjunction_is_not_a_date_question():
    # 'Which counties join the list when the paper moves to its pragmatic scenario?' was read as a date question, so
    # dated sentences pushed the sentence naming the counties out of the four the writer sees (d05d2011).
    assert not textfacts.WHEN_Q.search("Which wards join the list when the review moves to its second scenario?")
    assert not textfacts.WHEN_Q.search("What period labels qualify under the screen?")
    assert textfacts.WHEN_Q.search("I am dating a briefing. When did release 5.3 come out?")
    assert textfacts.WHEN_Q.search("What period was the fieldwork actually carried out in?")


def test_sentence_naming_the_questions_places_beats_shared_common_words(monkeypatch):
    # With plurals matching, 'ownership of transport assets across the wards' outranked the sentences about the two
    # wards the question compares, and the 3B then reversed a comparison its table facts stated (twin of 076e61fe).
    fake_doc(monkeypatch, "wards.html", ["Transport modes are likely influenced by ownership of transport assets across all 14 wards.",
                                          "The pragmatic scenario combines walking and transport assets for 3 modes.",
                                          "In the pragmatic scenario only Brenholt and Tarne had over 50% of residents outside the threshold.",
                                          "Asset ownership surveys covered 900 households in 2030."])
    f = textfacts.sentence_facts("Between Brenholt and Tarne, which has lower transport-asset ownership, and which the lower pragmatic access share?", ["w"], limit=1)
    assert "Brenholt and Tarne" in f[0][0]


# --- arithmetic on a quoted sentence's figures: the 3B cannot divide (2026-11-13) ---

def test_share_and_ratio_come_from_the_sentences_own_counts():
    # The facts held '52,000 harbour posts, of which 4,100 were reports of thefts, which cover 2,900 separate thefts';
    # the 3B's drafts for the share read 30%, 50% and 3.5%, and Python then dropped the sentence (twin of 29606bcf).
    sents = [('Quoted from harbour.pdf, page 1 to page 2: "The crew logged 52,000 harbour-related posts, of which 4,100 were reports of thefts, which cover 2,900 separate thefts."',
              "h", "harbour.pdf, page 1 to page 2", "")]
    f = textfacts.figure_arithmetic("Roughly what percentage of the harbour posts were theft reports? And how many reports did that amount to per separate theft?", sents)
    text = " ".join(x[0] for x in f)
    assert "7.88%" in text and "1.41 reports per theft" in text and f[0][2] == "harbour.pdf, page 1 to page 2"


def test_no_arithmetic_when_two_figures_fit_the_noun_equally():
    # A wrong pairing would be a confident wrong fact: with two counts of 'posts' in one sentence Python must not guess.
    sents = [('Quoted from a.pdf, page 1: "The crew logged 52,000 posts in 2030 and 61,000 posts a year later, with 4,100 reports."', "h", "a.pdf, page 1", "")]
    assert textfacts.figure_arithmetic("What percentage of the posts were reports?", sents) == []


def test_part_of_a_whole_in_the_question_gets_its_percentage_and_remainder():
    # 'calls 125 of its 255 firms half': the 3B wrote 47.62%, 46% and 29.10% for 49.02% (twin of c68a97aa).
    f = textfacts.question_arithmetic("The audit calls 212 of its 431 depots 'half'. What percentage is that to two decimals, and how many depots were outside that group?")
    assert "49.19%" in f[0][0] and "leaves 219" in f[0][0]
    assert textfacts.question_arithmetic("Table 3 lists 12 of the 47 wards.") == []          # no percentage asked: no fact


def test_two_percentages_in_the_question_get_their_gap_in_points():
    # '46% in one place and 45.7% in another: how far apart?' was answered without the 0.3 (twin of 39ebdbbd).
    f = textfacts.question_arithmetic("I see 38% in one table and 37.4% in another for the ward share. How far apart are those figures in percentage points?")
    assert "0.60 percentage points" in f[0][0]


def test_report_share_is_applied_to_the_questions_hypothetical_counts():
    # 'imagine 1,000 deaths and 2,000 injuries; if the report's shares applied, how many of each?' got the two shares
    # repeated and no product (twin of 10005598).
    sents = [('Quoted from p.pdf, page 3: "The 40 worst junctions account for 35 percent of collisions and 28 percent of closures."', "p", "p.pdf, page 3", "")]
    f = textfacts.figure_arithmetic("For a hypothetical exercise, imagine the town had 2,000 collisions and 500 closures. If the report's shares applied, how many of each would fall at those junctions?", sents)
    text = " ".join(x[0] for x in f)
    assert "is 700 collisions" in text and "is 140 closures" in text
