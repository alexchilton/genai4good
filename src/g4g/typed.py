"""X14 typed ops for formats the model cannot read reliably (IFC building models, SQLite databases incl. property
graphs stored as nodes/edges tables with JSON columns). Code loads each file into ready DataFrames before call 1 and
prints a compact profile (counts, property coverage, low-cardinality values, units), so the model filters tables
instead of fighting the file format. Generic per format; nothing here knows a particular pack (specificity gate).

Sandbox API (also usable directly):
  ifc_table(f)   -> DataFrame, one row per IfcSpace: Name, LongName, storey, storey_elev_m, every property-set value
                    flattened as '<pset>.<prop>', plus geometry in metres from the body in model-world coordinates:
                    z_min_m, z_max_m, height_m, footprint_m2 (XY projection of the body, union, holes kept),
                    bbox_xy_m2 (model-world axis-aligned rectangle), plus 'geom_note' when the body is unusable.
  ifc_elements(f, ifc_type=None) -> DataFrame of building elements (type, Name, storey, property sets flattened).
  ifc_profile(f) / graph_profile(f) / db_profile(f) print the profiles shown in the PRELOADED block.
  graph(f)       -> (nodes, edges, meta): nodes = node_id, original_id, labels (tuple), labelset ('A|B|C'),
                    kind (most specific label), props (dict); edges = edge_id, start, end, type, start_kind,
                    end_kind, props (dict); meta = dict from a metadata table if present.
  props(df, *keys) -> df with the given property keys expanded into columns (None where absent).
"""
from __future__ import annotations

import json
import os
import re
from collections import Counter
from functools import lru_cache

from g4g import kit as _kit


def _p(f) -> str:
    return _kit._path(f)


def _short(v, n=40):
    s = str(v)
    return s if len(s) <= n else s[: n - 1] + "~"


# ---------------------------------------------------------------- IFC
def _unit_scale(m) -> tuple[float, str]:
    for u in m.by_type("IfcSIUnit"):
        if u.UnitType == "LENGTHUNIT":
            pre = {"MILLI": 1e-3, "CENTI": 1e-2, "DECI": 1e-1, None: 1.0, "KILO": 1e3}.get(u.Prefix, 1.0)
            return pre, f"{(u.Prefix or '').lower()}{u.Name.lower()}"
    for u in m.by_type("IfcConversionBasedUnit"):
        if u.UnitType == "LENGTHUNIT":
            try:
                return float(u.ConversionFactor.ValueComponent.wrappedValue) * 1.0, u.Name
            except Exception:
                pass
    return 1.0, "metre (assumed)"


def _storey_of(el):
    import ifcopenshell.util.element as ue
    st = ue.get_container(el)
    if st is None:
        agg = getattr(ue, "get_aggregate", lambda x: None)(el)
        st = agg if agg is not None and agg.is_a("IfcBuildingStorey") else None
    return st


@lru_cache(maxsize=4)
def _ifc_space_rows(p: str):
    import numpy as np
    import ifcopenshell
    import ifcopenshell.geom
    import ifcopenshell.util.element as ue
    m = ifcopenshell.open(p)
    scale, uname = _unit_scale(m)
    st = ifcopenshell.geom.settings()
    st.set("use-world-coords", True)
    try:
        from shapely.geometry import Polygon
        from shapely.ops import unary_union
    except Exception:
        Polygon = None
    rows = []
    for s in m.by_type("IfcSpace"):
        sto = _storey_of(s)
        el = getattr(sto, "Elevation", None)
        r = {"GlobalId": s.GlobalId, "Name": s.Name, "LongName": getattr(s, "LongName", None),
             "storey": getattr(sto, "Name", None),
             "storey_elev_m": round(float(el) * scale, 4) if el is not None else None}
        for pset, pr in (ue.get_psets(s) or {}).items():
            for k, v in pr.items():
                if k != "id":
                    r[f"{pset}.{k}"] = v
        try:
            sh = ifcopenshell.geom.create_shape(st, s)
            v = np.array(sh.geometry.verts, dtype=float).reshape(-1, 3)
            fc = np.array(sh.geometry.faces, dtype=int).reshape(-1, 3)
            r["z_min_m"], r["z_max_m"] = round(float(v[:, 2].min()), 4), round(float(v[:, 2].max()), 4)
            r["height_m"] = round(r["z_max_m"] - r["z_min_m"], 4)
            r["bbox_xy_m2"] = round(float((v[:, 0].max() - v[:, 0].min()) * (v[:, 1].max() - v[:, 1].min())), 4)
            if Polygon is not None:
                tris = [Polygon(v[t, :2]) for t in fc]
                tris = [t for t in tris if t.is_valid and t.area > 1e-9]
                r["footprint_m2"] = round(float(unary_union(tris).area), 4) if tris else None
        except Exception as e:
            r["geom_note"] = f"no usable body geometry ({type(e).__name__})"
        rows.append(r)
    return rows, scale, uname, m.schema


def ifc_table(f):
    import pandas as pd
    rows, scale, uname, schema = _ifc_space_rows(_p(f))
    df = pd.DataFrame(rows)
    df.attrs.update({"length_unit": uname, "unit_to_m": scale, "schema": schema})
    return df


def ifc_elements(f, ifc_type=None):
    import ifcopenshell
    import ifcopenshell.util.element as ue
    import pandas as pd
    m = ifcopenshell.open(_p(f))
    els = m.by_type(ifc_type) if ifc_type else [e for e in m.by_type("IfcElement")]
    rows = []
    for e in els:
        sto = _storey_of(e)
        r = {"type": e.is_a(), "GlobalId": e.GlobalId, "Name": e.Name, "storey": getattr(sto, "Name", None)}
        for pset, pr in (ue.get_psets(e) or {}).items():
            for k, v in pr.items():
                if k != "id":
                    r[f"{pset}.{k}"] = v
        rows.append(r)
    return pd.DataFrame(rows)


def _col_profile(df, cols, max_vals=6, width=32):
    out = []
    for c in cols:
        s = df[c]
        nn = s.notna() & (s.astype(str).str.strip() != "")
        vc = s[nn].astype(str).value_counts()
        dec_comma = sum(1 for x in vc.index[:200] if re.fullmatch(r"-?\d+,\d+", x.strip()))
        top = ", ".join(f"{_short(k, width)!r}x{v}" for k, v in vc.head(max_vals).items())
        note = " [decimal-comma text: convert with float(x.replace(',', '.'))]" if dec_comma else ""
        out.append(f"    {c}: {int(nn.sum())} non-blank, {len(vc)} distinct; top {top}{note}")
    return out


def ifc_profile(f, var="spaces"):
    import ifcopenshell
    p = _p(f)
    df = ifc_table(p)
    m = ifcopenshell.open(p)
    n = _kit._name(p)
    types = Counter(e.is_a() for e in m.by_type("IfcProduct"))
    lines = [f"{var}  [already loaded; = ifc_table({n!r})]: DataFrame, {len(df)} IfcSpace rows; schema {df.attrs['schema']}; "
             f"file length unit {df.attrs['length_unit']} (x{df.attrs['unit_to_m']:g} -> metres; *_m columns are "
             f"already metres)",
             "  entity counts: " + ", ".join(f"{k} {v}" for k, v in types.most_common(14))]
    sto = [(s.Name, s.Elevation) for s in m.by_type("IfcBuildingStorey")]
    if sto:
        lines.append("  storeys (name: declared elevation in file units -> m): " + "; ".join(
            f"{a}: {b} -> {round(float(b) * df.attrs['unit_to_m'], 3) if b is not None else None}" for a, b in sto))
    geo = [c for c in ("z_min_m", "z_max_m", "height_m", "footprint_m2", "bbox_xy_m2") if c in df]
    if geo:
        lines.append(f"  geometry columns {geo} (body in model-world coordinates; footprint = XY projection union; "
                     f"bbox = world axis-aligned rectangle); {int(df.get('geom_note', []).notna().sum()) if 'geom_note' in df else 0} spaces without usable body")
    pcols = [c for c in df.columns if "." in c]
    lines.append(f"  property columns ({len(pcols)}): spaces['<pset>.<prop>']")
    lines += _col_profile(df, ["storey"] + pcols)
    lines.append("  e.g. spaces[spaces['<pset>.<prop>'] == value]; spaces.groupby('storey').size(); "
                 "ifc_elements(f, 'IfcDoor') for other element types")
    return "\n".join(lines)


# ---------------------------------------------------------------- SQLite (generic + property graph)
def _con(p):
    import sqlite3
    return sqlite3.connect(f"file:{p}?mode=ro", uri=True)


def _graph_layout(p):
    """Detect a property graph: a table with a JSON-array labels column and a table with start/end/type columns."""
    c = _con(p)
    tabs = {t: [r[1] for r in c.execute(f'pragma table_info("{t}")')]
            for (t,) in c.execute("select name from sqlite_master where type='table'")}
    nt = et = None
    for t, cols in tabs.items():
        lc = next((x for x in cols if "label" in x.lower()), None)
        if lc and nt is None:
            v = c.execute(f'select "{lc}" from "{t}" limit 1').fetchone()
            if v and isinstance(v[0], str) and v[0].strip().startswith("["):
                nt = (t, cols, lc)
        s = next((x for x in cols if re.search(r"start|source|from|src", x, re.I)), None)
        e = next((x for x in cols if re.search(r"end|target|to_|dst", x, re.I)), None)
        ty = next((x for x in cols if re.search(r"type|label|rel", x, re.I)), None)
        if s and e and ty and et is None and t != (nt[0] if nt else None):
            et = (t, cols, s, e, ty)
    meta = next((t for t, cols in tabs.items() if "meta" in t.lower()), None)
    return tabs, nt, et, meta


@lru_cache(maxsize=2)
def _graph(p):
    import pandas as pd
    tabs, nt, et, meta = _graph_layout(p)
    if not nt:
        raise ValueError("NOT VALID: not a property graph (no JSON labels column); use sql_tables(f) / sql(f, query)")
    c = _con(p)
    t, cols, lc = nt
    idc = next((x for x in cols if x.lower() in ("node_id", "id")), cols[0])
    pc = next((x for x in cols if "prop" in x.lower()), None)
    oc = next((x for x in cols if "original" in x.lower()), None)
    q = f'select "{idc}", "{lc}"' + (f', "{pc}"' if pc else "") + (f', "{oc}"' if oc else "") + f' from "{t}"'
    rows = []
    for r in c.execute(q):
        labels = tuple(json.loads(r[1])) if r[1] else ()
        props = json.loads(r[2]) if pc and r[2] else {}
        d = {idc: r[0]}
        if oc:
            d[oc] = r[3]
        d[lc] = r[1]
        if pc:
            d[pc] = r[2]
        d.update({"labels": labels, "labelset": "|".join(labels), "kind": labels[-1] if labels else None, "props": props})
        rows.append(d)
    nodes = pd.DataFrame(rows)
    if idc != "node_id":
        nodes["node_id"] = nodes[idc]
    edges = pd.DataFrame()
    if et:
        t2, cols2, s, e, ty = et
        pc2 = next((x for x in cols2 if "prop" in x.lower()), None)
        ic2 = next((x for x in cols2 if x.lower() in ("edge_id", "id")), None)
        q2 = f'select {("%s, " % ic2) if ic2 else ""}"{s}", "{e}", "{ty}"' + (f', "{pc2}"' if pc2 else "") + f' from "{t2}"'
        er = []
        for r in c.execute(q2):
            r = list(r)
            eid = r.pop(0) if ic2 else None
            d = {(ic2 or "edge_id"): eid, s: r[0], e: r[1], ty: r[2]}
            if pc2:
                d[pc2] = r[3]
            d["props"] = json.loads(r[3]) if pc2 and r[3] else {}
            er.append(d)
        edges = pd.DataFrame(er)
        edges["start"], edges["end"], edges["type"] = edges[s], edges[e], edges[ty]     # short aliases
        kind = dict(zip(nodes.node_id, nodes.kind))
        edges["start_kind"] = edges["start"].map(kind)
        edges["end_kind"] = edges["end"].map(kind)
    md = {}
    if meta:
        try:
            for k, v in c.execute(f'select * from "{meta}"'):
                try:
                    md[k] = json.loads(v)
                except Exception:
                    md[k] = v
        except Exception:
            pass
    return nodes, edges, md


def graph(f):
    n, e, m = _graph(_p(f))
    return n.copy(), e.copy(), dict(m)


def props(df, *keys):
    out = df.copy()
    for k in keys:
        out[k] = out["props"].map(lambda d: d.get(k) if isinstance(d, dict) else None)
    return out


def graph_profile(f, var=("nodes", "edges", "meta")):
    p = _p(f)
    nodes, edges, md = _graph(p)
    n = _kit._name(p)
    L = [f"{var[0]}, {var[1]}, {var[2]}  [already loaded; = graph({n!r})]: property graph stored in SQLite. "
         f"{var[0]}: {len(nodes)} rows, columns {[c for c in nodes.columns]} (labels = tuple parsed from the JSON array, "
         f"kind = most specific label, props = dict parsed from the properties JSON); {var[1]}: {len(edges)} rows, "
         f"columns {[c for c in edges.columns]}; {var[2]}: metadata dict. The labels column of the file is a JSON ARRAY "
         f"such as [\"Entity\", \"Building\"]: json_extract(labels_json, '$.x') is always NULL. Use nodes.kind == 'X' / "
         f"nodes.labels.map(lambda l: 'X' in l), or in SQL: EXISTS (SELECT 1 FROM json_each(labels_json) WHERE value = 'X').",
         "  node label sets (exact): " + ", ".join(f"{k} {v}" for k, v in nodes.labelset.value_counts().head(20).items())]
    for kind, g in nodes.groupby("kind"):
        if len(g) < 2 and len(nodes) > 50:
            continue
        cnt = Counter(k for d in g.props for k in (d or {}) if not k.startswith("_"))
        if not cnt:
            continue
        info = []
        for k, c in cnt.items():
            vals = Counter(_short(d.get(k), 24) for d in g.props
                           if isinstance(d, dict) and k in d and not isinstance(d.get(k), (list, dict)))
            low = 0 < len(vals) <= 6 and len(vals) < len(g)
            # partial coverage first (missing values matter), then low-cardinality fields, then the rest
            info.append((0 if c < len(g) else (1 if low else 2), -c, k, c, dict(vals.most_common(4)) if low else None))
        info.sort()
        pick = [x for x in info if x[0] == 0][:8] + [x for x in info if x[0] == 1][:5]
        pick += [x for x in info if x not in pick][: max(0, 12 - len(pick))]
        items = [f"{k} {c}/{len(g)}" + (f" {v}" if v else "") for _, _, k, c, v in pick]
        rest = len(info) - len(pick)
        L.append(f"  [{kind}] {len(g)} nodes; props (present/total): " + "; ".join(items)
                 + (f"; +{rest} more keys at full coverage" if rest > 0 else ""))
    if len(edges):
        tri = edges.groupby(["type", "start_kind", "end_kind"]).size().sort_values(ascending=False).head(18)
        L.append("  edges by (type, start kind -> end kind): " + "; ".join(f"{a} {b}->{c} {v}" for (a, b, c), v in tri.items()))
        ek = Counter(k for d in edges.props for k in (d or {}))
        if ek:
            L.append("  edge props: " + ", ".join(f"{k} {v}" for k, v in ek.most_common(10)))
    if md:
        L.append(("  meta (full dict in the variable): " + "; ".join(
            f"{k}={_short(json.dumps(v, ensure_ascii=False), 110)}" for k, v in md.items()))[:1600])
    L.append("  e.g. b = props(nodes[nodes.kind == 'Building'], 'measured_height'); b.measured_height.notna().sum(); "
             "edges[edges.type == 'T'].start.nunique(); count DISTINCT ids when the question says distinct.")
    return "\n".join(L)


def db_profile(f):
    """Plain relational SQLite: tables, columns, row counts, low-cardinality values."""
    import pandas as pd
    p = _p(f)
    c = _con(p)
    L = []
    for (t,) in c.execute("select name from sqlite_master where type in ('table','view')"):
        cols = [r[1] for r in c.execute(f'pragma table_info("{t}")')]
        n = c.execute(f'select count(*) from "{t}"').fetchone()[0]
        L.append(f"  {t}: {n} rows; columns {cols[:25]}")
        if n and n < 2_000_000:
            df = pd.read_sql_query(f'select * from "{t}" limit 50000', c)
            for col in df.columns[:25]:
                vc = df[col].astype(str).value_counts()
                if 1 < len(vc) <= 8:
                    L.append(f"    {col}: {dict(vc.head(8))}")
    return "\n".join(L)


def typed_preload_code(srcs) -> str:
    """Sandbox code run before call 1 (X14): loads IFC / SQLite files into named variables and prints profiles."""
    lines = ["import g4g.typed as _ty", "from g4g.typed import ifc_table, ifc_elements, graph, props", "_tout = []"]
    used = set()
    for s in srcs:
        ext = s.name.rsplit(".", 1)[-1].lower() if "." in s.name else ""
        stem = re.sub(r"\W+", "_", s.name.rsplit(".", 1)[0].lower()).strip("_")[:20] or "f"
        if ext == "ifc":
            v = "spaces" if "spaces" not in used else f"spaces_{stem}"
            used.add(v)
            lines.append(f"try:\n    {v} = ifc_table({s.id!r}); _tout.append(_ty.ifc_profile({s.id!r}, {v!r}))\n"
                         f"except Exception as _e:\n    _tout.append(f'{s.name}: IFC preload failed ({{type(_e).__name__}}: {{str(_e)[:120]}})')")
        elif ext in ("sqlite", "db", "sqlite3") and os.environ.get("G4G_TYPED_SQLITE", "1") == "1":
            sfx = "" if "nodes" not in used else f"_{stem}"
            used.add("nodes")
            lines.append(f"try:\n    nodes{sfx}, edges{sfx}, meta{sfx} = graph({s.id!r}); "
                         f"_tout.append(_ty.graph_profile({s.id!r}, ('nodes{sfx}', 'edges{sfx}', 'meta{sfx}')))\n"
                         f"except ValueError:\n    _tout.append({(s.name + ' (SQLite, relational): use sql(' + repr(s.id) + ', query)')!r} + chr(10) + _ty.db_profile({s.id!r}))\n"
                         f"except Exception as _e:\n    _tout.append(f'{s.name}: SQLite preload failed ({{type(_e).__name__}}: {{str(_e)[:120]}})')")
    if any(s.name.lower().endswith((".tif", ".tiff")) for s in srcs):
        items = [(s.id, s.name) for s in srcs]
        lines.append("try:\n    from collections import namedtuple as _nt\n    from g4g.rasters import raster_classes, "
                     "raster_profile as _rprof\n    _S = _nt('_S', 'id name')\n"
                     f"    _rp = _rprof([_S(*x) for x in {items!r}])\n    _rp and _tout.append(_rp)\n"
                     "except Exception as _e:\n    _tout.append(f'raster class summary failed ({type(_e).__name__})')")
    if "nodes" in used:
        lines.append(GRAPH_GUARD)
    lines.append("print('\\n'.join(_tout)[:9000])")
    return "\n".join(lines)


# SQL guard (x14t2 lesson: blocking sqlite3 outright made the model fight the guard): sqlite3 works as usual, but a
# json_extract('$.x') over a JSON-array labels column (always NULL -> silent 0 counts) fails with the correct SQL.
GRAPH_GUARD = r'''
import sqlite3 as _sq3, re as _re3
_LBL = _re3.compile(r"json_extract\s*\(\s*[\w.\"']*label\w*[\"']?\s*,\s*['\"]\$\.", _re3.I)
_LBLMSG = ("NOT VALID: the labels column holds a JSON ARRAY such as [\"Entity\", \"Building\"], so json_extract(labels_json, "
           "'$.x') is always NULL and every count comes out 0. Use EXISTS (SELECT 1 FROM json_each(labels_json) WHERE "
           "value = 'Building') in SQL, or the loaded DataFrame: nodes[nodes.kind == 'Building'] / "
           "nodes[nodes.labels.map(lambda l: 'OsmRoad' in l)]")
class _GCur(_sq3.Cursor):
    def execute(self, sql, *a, **k):
        if _LBL.search(str(sql)):
            raise ValueError(_LBLMSG)
        return super().execute(sql, *a, **k)
class _GConn(_sq3.Connection):
    def cursor(self, *a, **k):
        return super().cursor(_GCur)
    def execute(self, sql, *a, **k):
        if _LBL.search(str(sql)):
            raise ValueError(_LBLMSG)
        return super().execute(sql, *a, **k)
_connect0 = _sq3.connect
def _connect_guard(db, *a, **k):
    k.setdefault("factory", _GConn)
    return _connect0(db, *a, **k)
_sq3.connect = _connect_guard
'''
