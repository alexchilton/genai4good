"""Cards of graph records the Question or Context names. Each test names the wrong answer it prevents."""
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
import graphtables


def _tabs():
    b = pd.DataFrame({"node_id": ["n1", "n2"], "labels": ["Entity, Building"] * 2, "original_id": ["BID_aaaaaaaa-1111", "BID_bbbbbbbb-2222"],
                      "katuosoite": ["Mill Lane 10", "Mill Lane 100"], "highestroof": [27.5, 9.0], "measured_height": [24.1, 6.0],
                      "center_x": [25498468.9, 25498000.0], "center_y": [6675083.2, 6675000.0], "address_xml": ["<x/>" * 50] * 2})
    p = pd.DataFrame({"node_id": ["p1"], "labels": ["Entity, OsmPOI"], "original_id": ["osm:relation/777"],
                      "other_tags": ['{"fee": "no", "covered": "no", "capacity": "20"}'], "center_x": [25498657.8], "center_y": [6674578.1]})
    hub = pd.DataFrame({"node_id": ["d1"], "labels": ["Dataset"], "original_id": ["ds"]})
    e = pd.DataFrame({"edge_id": range(62), "start_node_id": ["n1", "n2"] + [f"x{i}" for i in range(60)], "end_node_id": ["d1"] * 62})
    en = pd.DataFrame({"edge_id": [0, 1], "start_node_id": ["n1", "n2"], "end_node_id": ["p1", "p1"]})
    return [("Building nodes (Entity, Building)", b), ("OsmPOI nodes (Entity, OsmPOI)", p), ("Dataset nodes", hub),
            ("PART_OF edges", e), ("ENRICHED_BY edges", en)]


def test_named_by_kind_and_number_and_by_a_whole_address_value():
    # 'relation 777' is osm:relation/777; 'Mill Lane 10' must not also pick the 'Mill Lane 100' building (a wrong height).
    hits = graphtables._named_records("How far is relation 777 from the Mill Lane 10 office?", _tabs())
    assert sorted(r.original_id for _, r in hits) == ["BID_aaaaaaaa-1111", "osm:relation/777"]


def test_card_lists_every_short_field_and_expands_tags():
    # The planner looked up highestroof only and called 27.5 the height; measured_height and the fee tag must be on the card.
    t = dict(_tabs())
    c = graphtables._card(t["Building nodes (Entity, Building)"].iloc[0]) + graphtables._card(t["OsmPOI nodes (Entity, OsmPOI)"].iloc[0])
    assert "measured_height = 24.1" in c and "other_tags.fee = no" in c and "address_xml" not in c


def test_distance_pin_and_hub_links(monkeypatch):
    # Straight-line distance between the two named centres (not a walking route); the dataset hub every record is
    # PART_OF is not reported as a link; the OSM object two buildings share says 2 records.
    monkeypatch.setattr(graphtables, "graph_tables", lambda sid: _tabs())
    monkeypatch.setattr(graphtables, "is_graph", lambda con: True)
    monkeypatch.setattr(graphtables.tools, "name", lambda sid: "g.sqlite")
    monkeypatch.setattr(graphtables.tools, "path", lambda sid: ":memory:")
    out = [x[0] for x in graphtables.record_facts("How far is relation 777 from BID_aaaaaaaa-1111 in a straight line?",
                                                  "Projected coordinates use EPSG:3879.", ["S"])]
    d = next(x for x in out if x.startswith("Straight-line"))
    assert "539.267 m" in d and "not a walking distance" in d
    links = next(x for x in out if " links: " in x and "BID_aaaaaaaa" in x)
    assert "osm:relation/777 (2 records" in links and "PART_OF" not in links
    pin = graphtables.record_facts("Give me a longitude/latitude pin for BID_aaaaaaaa-1111.", "EPSG:3879 metres.", ["S"])
    assert any("longitude 24.97" in x[0] and "latitude 60.18" in x[0] for x in pin)


def test_question_numbers_named_by_the_field_that_holds_them():
    # 'six-storey or seven-storey?': the card held kerroksia 6 and osm_building_levels 7 and the writer kept only 7
    # (ded0a7ba). Each number the question names gets its field; the 10 of the address 'Mill Lane 10' is not a value.
    r = dict(_tabs())["Building nodes (Entity, Building)"].iloc[0].copy()
    r["kerroksia"], r["osm_building_levels"], r["area_diff_filter"] = 6.0, "7", 10
    held = graphtables._numbers_held("Is the Mill Lane 10 office six-storey or seven-storey, and is 27.5 its height?", r)
    assert held == [(27.5, ["highestroof"]), (6.0, ["kerroksia"]), (7.0, ["osm_building_levels"])]
