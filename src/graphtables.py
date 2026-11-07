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


def _split(x):
    return re.sub(r"(?<=[a-z])(?=[A-Z])|_", " ", x)


def _words(x):
    return {w[:5] for w in re.findall(r"[a-z]{4,}", _split(x).lower())}   # "has" named every HAS_* edge


def graph_facts(question, sids, dec=2):
    """-> [(fact line, sid, locator, quote)]: for the edge types the question names, links vs distinct start and end
    nodes (a link count is not a building count, 48fc0042 / 509b3d77); for the labels it names, counts of each value
    of a short column whose values the question lists ("OSM nodes, ways and relations", 459ba5de)."""
    out = []
    qw = _words(question)
    for sid in sids:
        if not tools.name(sid).lower().endswith((".sqlite", ".db")):
            continue
        try:
            con = sqlite3.connect(tools.path(sid))
            if not is_graph(con):
                continue
            tabs = graph_tables(sid)
        except Exception:
            continue
        size = {}
        for nm, d in tabs:
            if nm.endswith(" nodes") or " nodes (" in nm:
                size[nm.split(" nodes")[0]] = len(d)
        for nm, d in tabs:
            base = nm.split(" (")[0]
            if base.endswith(" edges") and _words(base[:-6]) & qw and {"start_node_id", "end_node_id"} <= set(d.columns):
                ls = d.start_label.mode().iat[0] if len(d) else ""
                le = d.end_label.mode().iat[0] if len(d) else ""
                ns, ne = d.start_node_id.nunique(), d.end_node_id.nunique()
                out.append((f"{base[:-6]} links: {len(d):,} edges; distinct start nodes {ns:,} ({ls}"
                             + (f", {100 * ns / size[ls]:.{dec}f}% of the {size[ls]:,} {ls} records" if size.get(ls) else "") + f"); "
                             f"distinct end nodes {ne:,} ({le}" + (f", of {size[le]:,} {le} records" if size.get(le) else "") + ").",
                             sid, f"{tools.name(sid)}, edges {base[:-6]}", f"{len(d)} edges, {ns} start, {ne} end"))
        for nm, d in tabs:
            label = nm.split(" nodes")[0]
            if not (" nodes" in nm and _words(label) & qw and len(_words(label) & qw) == len(_words(label))):
                continue
            seen = []
            for c in d.columns:
                if c in ("labels",) or d[c].dtype.kind not in "OSU":
                    continue
                vals = d[c].dropna().astype(str)
                if not 2 <= vals.nunique() <= 20:
                    continue
                named = [v for v in vals.unique() if re.search(r"(?<![\w])" + re.escape(v.lower()) + r"s?(?![\w])", question.lower())]
                if len(named) >= 2:
                    vc = vals.value_counts()
                    if any(sorted(vc.values) == sorted(x) for x in seen):
                        continue                  # osm_type repeats _id_kind
                    seen.append(list(vc.values))
                    out.append((f"{label} records by {c}: " + "; ".join(f"{k} {n:,}" for k, n in vc.items()) +
                                f" ({len(d):,} in all" + (f", {len(d) - len(vals):,} blank" if len(vals) < len(d) else "") + ").",
                                sid, f"{tools.name(sid)}, {label} by {c}", "; ".join(f"{k} {n}" for k, n in vc.items())[:100]))
    return out
