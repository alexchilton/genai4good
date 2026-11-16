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
