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
