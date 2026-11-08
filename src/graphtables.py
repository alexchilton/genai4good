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
from common import words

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
    return words(_split(x), chars="a-z", min_len=4, stem=5)   # "has" named every HAS_* edge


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


def _ring(pos):
    import numpy as np
    v = np.array([float(x) for x in str(pos).split()], dtype=float)
    return v.reshape(-1, 3) if len(v) % 3 == 0 and len(v) >= 9 else None


def _area3d(p):
    """Planar polygon area and unit normal by Newell's method (closed or open ring)."""
    import numpy as np
    n = np.zeros(3)
    for a, b in zip(p, np.roll(p, -1, axis=0)):
        n += np.cross(a - p[0], b - p[0])
    a = np.linalg.norm(n) / 2
    return a, (n / (2 * a) if a else n)


def surface_facts(question, context, sids, dec=2):
    """-> [(fact line, sid, locator, quote)]: a CityGML building the Context or question names (BID_...), its boundary
    surfaces of the type asked (RoofSurface ...) from their 3D rings: surface area (holes excluded), plan area, tilt
    above horizontal, beside the stored area / roofpitch fields (84a433c1, 9a369e5e, a106b266, 6644b254)."""
    import math
    out = []
    text = question + " " + context
    kinds = [k for k in ("Roof", "Wall", "Ground") if re.search(k, text, re.I)]
    if not kinds or not re.search(r"surface|tilt|pitch|area|plane|panel|face", question, re.I):
        return []
    for sid in sids:
        if not tools.name(sid).lower().endswith((".sqlite", ".db")):
            continue
        try:
            if not is_graph(sqlite3.connect(tools.path(sid))):
                continue
            tabs = dict((k.split(" (")[0], v) for k, v in graph_tables(sid))
        except Exception:
            continue
        need = ("Building nodes", "HAS_BOUNDARY edges", "BoundarySurface nodes", "HAS_POLYGON edges", "HAS_EXTERIOR_RING edges", "GeometryRing nodes")
        if not all(k in tabs for k in need):
            continue
        b = tabs["Building nodes"]
        ids = set(re.findall(r"BID_[0-9a-f-]{36}", text))
        hit = b[b.original_id.astype(str).isin(ids)]
        bs, hb, hp = tabs["BoundarySurface nodes"], tabs["HAS_BOUNDARY edges"], tabs["HAS_POLYGON edges"]
        ext, inn = tabs["HAS_EXTERIOR_RING edges"], tabs.get("HAS_INTERIOR_RING edges")
        ring = dict(zip(tabs["GeometryRing nodes"].node_id, tabs["GeometryRing nodes"].pos_list))
        for _, br in hit.iterrows():
            surf = bs[bs.node_id.isin(hb[hb.start_node_id == br.node_id].end_node_id)]
            for kind in kinds:
                rows = surf[surf.surface_type.astype(str).str.lower() == kind.lower() + "surface"]
                if rows.empty:
                    continue
                parts, tot_s, tot_p = [], 0.0, 0.0
                for _, s in rows.iterrows():
                    a3 = ap = 0.0
                    nz = None
                    for poly in hp[hp.start_node_id == s.node_id].end_node_id:
                        for sign, edges in ((1, ext), (-1, inn)):
                            if edges is None:
                                continue
                            for rid in edges[edges.start_node_id == poly].end_node_id:
                                p = _ring(ring.get(rid))
                                if p is None:
                                    continue
                                a, n = _area3d(p)
                                a3 += sign * a; ap += sign * a * abs(n[2])
                                if sign == 1 and nz is None:
                                    nz = abs(n[2])
                    tilt = math.degrees(math.acos(min(1.0, nz))) if nz is not None else float("nan")
                    tot_s += a3; tot_p += ap
                    parts.append(f"{s.original_id.split('_')[-2][:8] if '_' in str(s.original_id) else s.node_id}: surface {a3:,.{dec}f} m2, "
                                 f"plan {ap:,.{dec}f} m2, tilt {tilt:.{dec}f} deg (stored area {s.get('area')}, roofpitch {s.get('roofpitch')})")
                line = (f"Building {br.original_id}: {len(rows)} {kind}Surface plane{'s' if len(rows) > 1 else ''} from the 3D rings (holes excluded): "
                        + "; ".join(parts) + f". Total surface {tot_s:,.{dec}f} m2, total plan (from above) {tot_p:,.{dec}f} m2; "
                        f"plan understates the surface by {100 * (tot_s - tot_p) / tot_s:,.{dec}f}%." if tot_s else "")
                if not line:
                    continue
                out.append((line, sid, f"{tools.name(sid)}, {br.original_id} {kind}Surface", f"surface {tot_s:.2f} m2"))
                use = re.search(r"(\d+(?:\.\d+)?)\s*%", question)
                wp = re.search(r"(\d+(?:\.\d+)?)\s*W[p]?\s*per\s*(?:square metre|m2|m²)", question, re.I)
                if use and wp:
                    kwp = tot_s * float(use.group(1)) / 100 * float(wp.group(1)) / 1000
                    out.append((f"Panel screen: {use.group(1)}% of {tot_s:,.{dec}f} m2 = {tot_s * float(use.group(1)) / 100:,.{dec}f} m2 at "
                                f"{wp.group(1)} Wp/m2 = {kwp:,.{dec}f} kWp.", sid, f"{tools.name(sid)}, panel screen", f"{kwp:.2f} kWp"))
    return out


def bbox_facts(question, sids, dec=2):
    """-> [(fact line, sid, locator, quote)]: the stored bounding rectangle of each record the question names by an
    OSM id ("relations 64489 and 76186"), its area in m2 and hectares (efd50e33)."""
    out = []
    ids = set(re.findall(r"\b\d{4,}\b", question))
    if not ids or not re.search(r"bounding|bbox|rectangle|extent", question, re.I):
        return []
    for sid in sids:
        if not tools.name(sid).lower().endswith((".sqlite", ".db")):
            continue
        try:
            if not is_graph(sqlite3.connect(tools.path(sid))):
                continue
            tabs = graph_tables(sid)
        except Exception:
            continue
        for nm, d in tabs:
            if "bbox" not in d.columns or "osm_id" not in d.columns:
                continue
            for _, r in d[d.osm_id.astype(str).isin(ids)].iterrows():
                try:
                    x0, y0, x1, y1 = json.loads(r.bbox) if isinstance(r.bbox, str) else list(r.bbox)
                except Exception:
                    continue
                a = (x1 - x0) * (y1 - y0)
                out.append((f"{nm.split(' (')[0]} {r.original_id}: stored bounding rectangle {x1 - x0:,.{dec}f} m by {y1 - y0:,.{dec}f} m = "
                            f"{a:,.{dec}f} m2 = {a / 1e4:,.{dec}f} ha (a rectangle around the feature, not its own area).",
                            sid, f"{tools.name(sid)}, {r.original_id} bbox", f"{a / 1e4:.2f} ha"))
    return out
