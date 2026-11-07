"""A property graph stored in SQLite (nodes with labels_json / properties_json, edges with relationship_type /
properties_json; 24 of 600 Test questions cite one) as ordinary tables, so the table operations count and filter it.

The raw tables are two JSON text columns per row, which no operation can filter. Here: one table per node label set
(its most specific label names it: "OsmRoad nodes"), with every scalar property as a column, the original id split
into its kind ("osm:way/141412691" -> _id_kind way), and one table per relationship type with the end nodes' labels.
"""
import json
import re
import sqlite3

import pandas as pd

import catalog
import tools

CACHE = catalog.ROOT / "data" / "cache" / "graph"


def is_graph(con):
    cols = {(t, c) for (t,) in con.execute("select name from sqlite_master where type='table'")
            for c in [r[1] for r in con.execute(f'pragma table_info("{t}")')]}
    return ("nodes", "labels_json") in cols and ("nodes", "properties_json") in cols


def _flat(props):
    out = {}
    for k, v in props.items():
        if isinstance(v, (dict, list)):
            out[k] = json.dumps(v, ensure_ascii=False)
        else:
            out[k] = v
    return out


def graph_tables(sid):
    """[(name, DataFrame)]: node tables per label set, edge tables per relationship type, the metadata table."""
    CACHE.mkdir(parents=True, exist_ok=True)
    c = CACHE / f"{sid}.pkl"
    if c.exists():
        return pd.read_pickle(c)
    con = sqlite3.connect(tools.path(sid))
    nodes = pd.read_sql("select * from nodes", con)
    labels = nodes.labels_json.map(json.loads)
    out = []
    lab_of = dict(zip(nodes.node_id, labels.map(lambda x: x[-1] if x else "")))
    for key, idx in nodes.groupby(labels.map(lambda x: tuple(x))).groups.items():
        part = nodes.loc[idx]
        props = pd.DataFrame([_flat(json.loads(p)) for p in part.properties_json], index=part.index)
        d = pd.concat([part[["node_id", "original_id"]], props], axis=1)
        d.insert(1, "labels", ", ".join(key))
        kind = d.original_id.astype(str).str.extract(r"^\w+:(\w+)/", expand=False)
        if kind.notna().any():
            d.insert(3, "_id_kind", kind)
        out.append((f"{key[-1] if key else 'unlabelled'} nodes" + (f" ({', '.join(key)})" if len(key) > 1 else ""), d.reset_index(drop=True)))
    if "edges" in {r[0] for r in con.execute("select name from sqlite_master where type='table'")}:
        edges = pd.read_sql("select * from edges", con)
        for rel, part in edges.groupby("relationship_type"):
            props = pd.DataFrame([_flat(json.loads(p)) for p in part.properties_json], index=part.index)
            d = pd.concat([part[["edge_id", "start_node_id", "end_node_id"]], props], axis=1)
            d.insert(3, "start_label", part.start_node_id.map(lab_of))
            d.insert(4, "end_label", part.end_node_id.map(lab_of))
            out.append((f"{rel} edges", d.reset_index(drop=True)))
    for (t,) in con.execute("select name from sqlite_master where type='table'"):
        if t not in ("nodes", "edges") and not t.startswith(("sqlite_", "rtree_")):
            out.append((t, pd.read_sql(f'select * from "{t}"', con)))
    pd.to_pickle(out, c)
    return out
