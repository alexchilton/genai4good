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


SKIP_PROP = re.compile(r"^(?:node_id|labels|location|bbox_wkt|_gen_attrs_map)$|_xml$")
FAR_Q = re.compile(r"how far|distance|straight[- ]line|\bapart\b", re.I)
PIN_Q = re.compile(r"longitude|latitude|\blon\b|\blat\b|\bpin\b|WGS ?84|geographic", re.I)


def _named_records(text, tabs):
    """[(label, row)]: records the text names by their original_id or id ('BID_...', 'osm:relation/14189463'), as
    '<node|way|relation> <number>', or by the whole value of one short text property that at most 3 records hold
    ('the Lautatarhankatu 10 office' -> katuosoite)."""
    ids = set(re.findall(r"\b(?:BID|UUID|GML)_[0-9A-Za-z-]{8,}|\bosm:(?:node|way|relation)/\d+", text))
    ids |= {f"osm:{k.lower()}/{n}" for k, n in re.findall(r"\b(node|way|relation)s? (\d{3,})\b", text, re.I)}
    ids |= {f"osm:relation/{n}" for a, n in re.findall(r"\b(relations) \d{3,} and (\d{3,})\b", text, re.I)}
    hits, seen = [], set()
    low = text.lower()
    for nm, d in tabs:
        if " nodes" not in nm or "original_id" not in d.columns:
            continue
        label = nm.split(" nodes")[0]
        for _, r in d[d.original_id.astype(str).isin(ids) | d.get("id", d.original_id).astype(str).isin(ids)].iterrows():
            if r.node_id not in seen:
                seen.add(r.node_id); hits.append((label, r))
        for c in d.columns:
            if d[c].dtype.kind != "O" or c in ("original_id", "id", "labels", "node_id"):
                continue
            s = d[c].dropna().astype(str).str.strip()
            s = s[(s.str.len() >= 8) & (s.str.len() <= 60) & s.str.contains(" ") & s.str.contains(r"\d") & s.str.contains(r"[A-Za-z]")]
            for v in set(s) & {v for v in set(s) if v.lower() in low}:
                if not re.search(r"(?<![\w])" + re.escape(v.lower()) + r"(?![\w])", low):
                    continue
                rows = d.loc[s.index[s == v]]
                if len(rows) <= 3:
                    for _, r in rows.iterrows():
                        if r.node_id not in seen:
                            seen.add(r.node_id); hits.append((label, r))
    return hits


def _card(r):
    parts = []
    for k, v in r.items():
        if SKIP_PROP.search(str(k)) or v is None or (isinstance(v, float) and v != v):
            continue
        s = str(v)
        if s.startswith("{") and len(s) <= 600:
            try:
                parts += [f"{k}.{a} = {b}" for a, b in json.loads(s).items() if len(str(b)) <= 60]
                continue
            except Exception:
                pass
        if len(s) <= 80:
            parts.append(f"{k} = {s}")
    return "; ".join(parts)


WORD_NUM = {w: i for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve".split())}


def _numbers_held(question, r):
    """[(number, [fields])]: which stored properties hold each number the question names ('six-storey or seven-storey'
    -> 6 is kerroksia, 7 is osm_building_levels; '27.52 by the roof' -> highestroof). The card lists both, and the
    writer kept only one of two disagreeing sources (ded0a7ba answered 'seven')."""
    q = re.sub(r"\b(?:BID|UUID|GML)_[0-9A-Za-z-]+|\bosm:\w+/\d+|\b(?:node|way|relation)s? \d+(?: and \d+)?", " ", question, flags=re.I)
    for v in r.values:                           # the record's own text values name it: the 10 of 'Lautatarhankatu 10'
        s = str(v).strip()                       # is the address, not area_diff_filter = 10 (bf4885d2)
        if 3 <= len(s) <= 60 and re.search(r"[A-Za-z]", s) and s.lower() in q.lower():
            q = re.sub(re.escape(s), " ", q, flags=re.I)
    nums = [float(x.replace(",", "")) for x in re.findall(r"(?<![\w.])\d[\d,]*(?:\.\d+)?(?![\w])", q)]
    nums += [float(WORD_NUM[w]) for w in re.findall(r"\b(" + "|".join(WORD_NUM) + r")\b", q.lower())]
    out = []
    for n in dict.fromkeys(nums):
        ks = [str(k) for k, v in r.items() if not SKIP_PROP.search(str(k)) and not isinstance(v, bool)
              and re.fullmatch(r"-?\d+(?:\.\d+)?", str(v).strip()) and abs(float(v) - n) < 1e-9]
        if ks:
            out.append((n, ks))
    return out


def record_facts(question, context, sids, dec=2):
    """-> [(fact line, sid, locator, quote)]: every short property of each record the Question or Context names (at
    most 4), so a field the planner never looked up is in the facts (measured_height 24.13 beside highestroof 27.52,
    2a8b8787; valmistunut 2002-05-23 beside creation_date 2016-05-23, d04f0ac0). With a projected centre: its WGS84
    longitude/latitude when the Context names the EPSG code and the question asks for a pin (500b8f3b), and the
    straight-line distance between two named records' centres when it asks how far (539.3 m, 76114296)."""
    out = []
    text = question + " " + context
    for sid in sids:
        if not tools.name(sid).lower().endswith((".sqlite", ".db")):
            continue
        try:
            if not is_graph(sqlite3.connect(tools.path(sid))):
                continue
            tabs = graph_tables(sid)
        except Exception:
            continue
        hits = _named_records(text, tabs)
        if not 1 <= len(hits) <= 4:
            continue
        oid = {}
        for nm, d in tabs:
            if " nodes" in nm and "original_id" in d.columns:
                oid.update(zip(d.node_id, d.original_id.astype(str)))
        for label, r in hits:
            out.append((f"{label} record {r.original_id} (all stored properties): {_card(r)}.", sid,
                        f"{tools.name(sid)}, {label} {r.original_id}", f"{label} {r.original_id}"))
            held = _numbers_held(question, r)
            if held:
                out.append((f"The question's numbers on {label} {r.original_id}: " + "; ".join(
                    f"{n:g} is {', '.join(ks)}" for n, ks in held) + ".", sid, f"{tools.name(sid)}, {label} {r.original_id}",
                    "; ".join(f"{n:g} = {ks[0]}" for n, ks in held)))
            links = []          # its links, and how many records of its own label share each partner ('exclusive or shared', bf4885d2)
            for nm, e in tabs:
                if not nm.endswith(" edges") or not {"start_node_id", "end_node_id"} <= set(e.columns):
                    continue
                rel = nm[:-6]
                for mine, other in (("start_node_id", "end_node_id"), ("end_node_id", "start_node_id")):
                    part = e[e[mine] == r.node_id]
                    if not 1 <= len(part) <= 10:
                        continue
                    for p in part[other].unique():
                        share = e.loc[e[other] == p, mine].nunique()
                        if share > 50:          # a hub (the dataset every record is PART_OF), not a link worth reading
                            continue
                        links.append(f"{rel} {'->' if mine == 'start_node_id' else '<-'} {oid.get(p, p)} "
                                     f"({share} record{'s' if share != 1 else ''} link to it through {rel})")
            if links:
                out.append((f"{label} {r.original_id} links: " + "; ".join(links[:12]) + ".", sid,
                            f"{tools.name(sid)}, edges of {r.original_id}", f"{len(links)} links"))
        cen = [(lab, r, float(r.center_x), float(r.center_y)) for lab, r in hits
               if pd.notna(r.get("center_x")) and pd.notna(r.get("center_y"))]
        epsg = re.search(r"EPSG:?\s*(\d{4,5})", text)
        if epsg and cen and PIN_Q.search(question):
            from pyproj import Transformer
            t = Transformer.from_crs(f"EPSG:{epsg.group(1)}", "EPSG:4326", always_xy=True)
            for lab, r, x, y in cen:
                lon, lat = t.transform(x, y)
                out.append((f"{lab} {r.original_id}: stored centre ({x:.3f}, {y:.3f}) in EPSG:{epsg.group(1)} = WGS84 longitude {lon:.6f}, "
                            f"latitude {lat:.6f}.", sid, f"{tools.name(sid)}, {r.original_id} center_x/center_y", f"lon {lon:.6f} lat {lat:.6f}"))
        if len(cen) >= 2 and FAR_Q.search(question):
            import itertools, math
            for (la, a, xa, ya), (lb, b, xb, yb) in itertools.combinations(cen, 2):
                dist = math.hypot(xa - xb, ya - yb)
                out.append((f"Straight-line distance between the stored centres of {la} {a.original_id} ({xa:.3f}, {ya:.3f}) and {lb} "
                            f"{b.original_id} ({xb:.3f}, {yb:.3f}): {dist:,.3f} m in the projected coordinates (not a walking distance).",
                            sid, f"{tools.name(sid)}, {a.original_id} and {b.original_id} centres", f"{dist:.3f} m"))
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
