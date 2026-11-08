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
