"""Multi-column keys and blank-versus-zero counts. Each test names the wrong answer it prevents."""
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
import keyfacts


def test_composite_key_counts_tuples_not_one_column():
    # One column's distinct count (Arrond: 1) was given for 'distinct Arrond/Invent/No_empl combinations' (label 11,009).
    d = pd.DataFrame({"Arrond": ["11"] * 4, "Invent": ["R", "R", "R", "H"], "No_empl": ["1", "1", "2", "1"]})
    c = keyfacts.key_counts(d, ["Arrond", "Invent", "No_empl"])
    assert (c["distinct"], c["repeated_keys"], c["rows_in_repeated"]) == (3, 1, 2)


def test_key_compares_stripped_text():
    # 'R ' and 'R' are one inventory code in a padded export; counting them apart would invent extra keys.
    d = pd.DataFrame({"INV_TYPE": ["R ", "R"], "EMP_NO": ["5", "5"]})
    assert keyfacts.key_counts(d, ["INV_TYPE", "EMP_NO"])["distinct"] == 1


def test_blank_zero_negative_kept_apart():
    # 'blank DHP 2,320' alone hid the 150 zero diameters the question asked for (4997f6a7).
    v = keyfacts.sign_counts(pd.Series(["", " ", None, "0", "0,0", "-1", "12", "x"]))
    assert (v["blank"], v["zero"], v["negative"], v["positive"], v["non_numeric"]) == (3, 2, 1, 1, 1)


def test_named_columns_follow_the_question_order_and_need_whole_words():
    # 'Invent' inside 'Inventory' must not count as the Invent column.
    q = "How many distinct Arrond/Invent/No_empl combinations are in the Inventory?"
    assert keyfacts.named_columns(q, ["No_empl", "Invent", "Arrond", "Inventory_date"]) == ["Arrond", "Invent", "No_empl"]
    assert keyfacts.named_columns("the Inventory sheet", ["Invent"]) == []


def test_feed_union_needs_two_feeds_and_a_union_question():
    # One zip, or a question that never combines feeds, must not get an 'all feeds together' line it did not ask for.
    assert keyfacts.feed_union("How many stops does the feed have?", []) == []
    assert keyfacts.UNION_Q.search("My stop count is 2,389 after concatenating the files")
    assert not keyfacts.UNION_Q.search("Which route serves Mill Lane?")


def test_proxy_needs_the_methods_definition():
    # Without a note defining the proxy, area x intensity would be an invented quantity.
    import proxyfacts
    assert proxyfacts.proxy_facts("What is the annualised proxy?", "", []) == []


def test_guid_inside_a_netex_id_matches_the_bare_guid():
    # 11d58094: 'FR:39173:LMO:<guid>:LOC' against the CSV's bare Id_Gare GUID was written as '0 shared'.
    g = ["0d6aac4b-554d-41e1-ad08-06b510678ea8", "0258f2bb-139b-4108-9539-2a15fdae4ffb"]
    netex = pd.Series([f"FR:39173:LMO:{x}:LOC" for x in g]); bare = pd.Series([x.upper() for x in g])
    assert set(keyfacts._keys(netex)) == set(keyfacts._keys(bare))


def test_overlap_keys_on_an_id_not_a_species(monkeypatch):
    # d649ef35: two tree layers share 19 species names; species is no key, so the overlap must use the id column.
    import ops
    a = pd.DataFrame({"pitid": [f"a{i}" for i in range(10)], "art": ["Tilia", "Acer", "Quercus", "Pinus", "Betula"] * 2})
    b = pd.DataFrame({"pitid": [f"a{i}" for i in range(4, 14)], "art": ["Tilia", "Acer", "Quercus", "Pinus", "Betula"] * 2})
    tabs = [ops.Table("T1", "S1", "", a), ops.Table("T2", "S2", "", b)]
    monkeypatch.setattr(ops, "case_tables", lambda *x, **k: tabs)
    monkeypatch.setattr(keyfacts.tools, "name", lambda s: s + ".csv")
    line = keyfacts.key_overlap("How many trees are present in both files?", ["S1", "S2"])[0][0]
    assert "column pitid" in line and "shared 6; only in the first 4; only in the second 4" in line
