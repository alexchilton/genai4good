"""Sandbox helper kit (preloaded for every model): short calls that replace the most error-prone boilerplate.
Generic per format; nothing here knows any particular pack. Every helper accepts a Source_ID, a file name or a path.

  find(value)                 where does a number / text occur in the pack? (premise tracer; cells, records, fields, pages)
  pdf_find(f, pattern)        physical pages (1-based) and snippets matching a regex;  pdf_page(f, n) -> text
  geo(f, layer=None)          GeoDataFrame with its declared CRS (incl. legacy GeoJSON 'crs' members)
  area_m2(gdf_or_geom, epsg)  areas in square metres in the given projected CRS
  zonal(raster, polygon, poly_crs=None)  stats of cells whose CENTRES fall inside the polygon (holes excluded, nodata out)
  las(f)                      dict of numpy arrays (x, y, z, classification, ...) + 'crs'
  ifc_spaces(f)               DataFrame of IfcSpace: name, long name, storey, elevation, every pset/qto value flattened
  sql(f, query)               DataFrame from a read-only SQLite query;  sql_tables(f) -> tables, columns, row counts
"""
from __future__ import annotations

import difflib
import json
import os
import re
from functools import lru_cache

FILES: dict = {}
NAMES: dict = {}


def _path(f) -> str:
    if isinstance(f, dict) and "path" in f:          # preloaded raster dicts (X6) carry their file
        return f["path"]
    if f in FILES:
        return FILES[f]
    for sid, n in NAMES.items():
        if n == f or n.lower() == str(f).lower():
            return FILES[sid]
    if isinstance(f, str) and os.path.exists(f):
        return f
    close = difflib.get_close_matches(str(f), list(NAMES.values()) + list(FILES), n=4, cutoff=0.3)
    raise FileNotFoundError(f"NOT FOUND: {f!r}. Closest files: {close}. Use a Source_ID or a name from NAMES.")


def _name(p) -> str:
    for sid, path in FILES.items():
        if path == p:
            return NAMES.get(sid, os.path.basename(p))
    return os.path.basename(p)


def _sid(p) -> str:
    for sid, path in FILES.items():
        if path == p:
            return sid
    return "?"


# ---------------------------------------------------------------- find (premise tracer)
@lru_cache(maxsize=1)
def _index():
    from g4g.tables import read_csv_table, read_workbook
    from g4g.valueindex import Hit, ValueIndex
    vi = ValueIndex()
    for sid, p in FILES.items():
        n = NAMES.get(sid, os.path.basename(p)); ext = n.rsplit(".", 1)[-1].lower()
        try:
            size = os.path.getsize(p)
            if ext in ("xlsx", "ods", "xlsm") and size < 40e6:
                vi.add_workbook(sid, n, read_workbook(p))
            elif ext == "csv" and size < 60e6:
                vi.add_frame(sid, n, read_csv_table(p), row_word="record")
            elif ext in ("geojson", "json") and size < 40e6:
                d = json.load(open(p, encoding="utf-8", errors="replace"))
                feats = d.get("features") if isinstance(d, dict) else None
                recs = feats if feats else (d if isinstance(d, list) else d.get("results") or d.get("records") or [])
                for i, r in enumerate(recs[:200000] if isinstance(recs, list) else []):
                    props = r.get("properties", r) if isinstance(r, dict) else {}
                    if not isinstance(props, dict):
                        continue
                    key = next((f"{k}={props[k]}" for k in ("reference", "id", "ID", "name", "code") if k in props), f"#{i}")
                    for k, v in props.items():
                        if isinstance(v, (str, int, float)) and not isinstance(v, bool):
                            vi.add_value(v, str(v), Hit(sid, f"{n}, feature {key}, properties.{k}", k, str(v), "exact"))
            elif ext in ("pdf",):
                import pymupdf
                for pi, page in enumerate(pymupdf.open(p)):
                    for line in page.get_text().splitlines():
                        for num in re.findall(r"-?\d[\d,]*\.?\d*", line):
                            vi.add_value(None, num, Hit(sid, f"{n}, page {pi + 1}", line.strip()[:120], num, "exact"))
            elif ext in ("txt", "md", "html", "htm", "xml") and size < 5e6:
                for li, line in enumerate(open(p, encoding="utf-8", errors="replace")):
                    for num in re.findall(r"-?\d[\d,]*\.?\d*", line):
                        vi.add_value(None, num, Hit(sid, f"{n}, line {li + 1}", line.strip()[:120], num, "exact"))
        except Exception:
            continue
    return vi


def find(value, limit: int = 15, question: str = ""):
    """Where does a quoted number or text occur in the pack? Prints 'how | locator | context' lines."""
    vi = _index()
    s = str(value)
    hits = vi.find_number(s, limit=limit, percent="%" in s, question=question) if re.search(r"\d", s) else []
    if not hits:
        hits = vi.find_text(s, limit=limit)
    if not hits:
        print(f"no occurrence of {s!r} in the pack")
        return []
    for h in hits:
        print(f"{h.how:8s} | {h.source_id} | {h.locator} | {h.context[:100]} | value {h.value}")
    return hits


# ---------------------------------------------------------------- PDF
@lru_cache(maxsize=16)
def _pdf_pages(p):
    import pymupdf
    return [pg.get_text() for pg in pymupdf.open(p)]


def pdf_page(f, n: int) -> str:
    pages = _pdf_pages(_path(f))
    if not 1 <= n <= len(pages):
        raise IndexError(f"page {n} out of range 1..{len(pages)}")
    return pages[n - 1]


def pdf_find(f, pattern: str, context: int = 160, limit: int = 20):
    """Physical page numbers (1-based) and snippets where the regex matches (case-insensitive)."""
    out = []
    for i, t in enumerate(_pdf_pages(_path(f))):
        for m in re.finditer(pattern, t, re.I):
            a, b = max(0, m.start() - context), min(len(t), m.end() + context)
            out.append((i + 1, " ".join(t[a:b].split())))
            if len(out) >= limit:
                break
    for pg, snip in out:
        print(f"page {pg}: ...{snip}...")
    if not out:
        print(f"no match for {pattern!r}")
    return out


# ---------------------------------------------------------------- vector
def geo(f, layer=None):
    import geopandas as gpd
    p = _path(f)
    gdf = gpd.read_file(p, layer=layer) if layer else gpd.read_file(p)
    if p.lower().endswith((".geojson", ".json")):
        try:
            d = json.load(open(p, encoding="utf-8"))
            legacy = (d.get("crs") or {}).get("properties", {}).get("name")
            if legacy:
                m = re.search(r"EPSG:*:?(\d+)", legacy)
                if m and (gdf.crs is None or gdf.crs.to_epsg() != int(m.group(1))):
                    print(f"note: file declares legacy crs {legacy}; reader CRS was {gdf.crs}")
                    gdf = gdf.set_crs(int(m.group(1)), allow_override=True)
        except Exception:
            pass
    print(f"{_name(p)}: {len(gdf)} features, CRS {gdf.crs}, columns {list(gdf.columns)[:20]}")
    return gdf


def area_m2(obj, epsg: int):
    """Area in m2 of a GeoDataFrame/GeoSeries (returned per row) or of a shapely geometry assumed in EPSG:4326."""
    import geopandas as gpd
    if isinstance(obj, (gpd.GeoDataFrame, gpd.GeoSeries)):
        if obj.crs is None:
            raise ValueError("no CRS on the layer; set it from the guide first (gdf.set_crs(...))")
        return obj.to_crs(epsg).area
    return gpd.GeoSeries([obj], crs=4326).to_crs(epsg).area.iloc[0]


# ---------------------------------------------------------------- raster
def zonal(raster, polygon, poly_crs=None, band: int = 1, minus=None):
    """Cells whose centres fall inside `polygon` (shapely geometry or 1-row GeoDataFrame); holes excluded; nodata
    removed. minus=<second raster on the same grid>: statistics of raster - minus (a cell with nodata in either one is
    excluded), e.g. object height = DSM minus DTM. Returns dict(count, nodata_cells, sum, mean, min, max, cell_area_m2,
    values)."""
    import numpy as np
    import rasterio
    import geopandas as gpd
    from rasterio.features import geometry_mask
    p = _path(raster)
    with rasterio.open(p) as r:
        if isinstance(polygon, (gpd.GeoDataFrame, gpd.GeoSeries)):
            g = polygon.to_crs(r.crs) if polygon.crs is not None else polygon
            geom = g.geometry.union_all() if hasattr(g.geometry, "union_all") else g.geometry.unary_union
        else:
            geom = polygon
            if poly_crs is not None:
                geom = gpd.GeoSeries([polygon], crs=poly_crs).to_crs(r.crs).iloc[0]
        inside = geometry_mask([geom], out_shape=(r.height, r.width), transform=r.transform, invert=True,
                               all_touched=False)       # centre-in-polygon rule
        a = r.read(band)
        nod = r.nodata
        valid = inside & (~np.isnan(a) if a.dtype.kind == "f" else True)
        if nod is not None:
            valid &= a != nod
        if minus is not None:
            with rasterio.open(_path(minus)) as r2:
                if (r2.height, r2.width) != (r.height, r.width) or r2.transform != r.transform:
                    raise ValueError(f"NOT VALID: {_name(_path(minus))} is not on the same grid as {_name(p)} "
                                     f"({r2.height}x{r2.width} vs {r.height}x{r.width}); resample it first")
                b = r2.read(band)
                if b.dtype.kind == "f":
                    valid &= ~np.isnan(b)
                if r2.nodata is not None:
                    valid &= b != r2.nodata
                a = a.astype("float64") - b.astype("float64")
        v = a[valid].astype("float64")
        res = {"count": int(v.size), "nodata_cells": int(inside.sum() - v.size), "sum": float(v.sum()) if v.size else None,
               "mean": float(v.mean()) if v.size else None, "min": float(v.min()) if v.size else None,
               "max": float(v.max()) if v.size else None, "cell_area_m2": abs(r.res[0] * r.res[1]), "crs": str(r.crs)}
    print({k: val for k, val in res.items()})
    res["values"] = v
    return res


# ---------------------------------------------------------------- point cloud
def las(f):
    import laspy
    import numpy as np
    p = _path(f)
    d = laspy.read(p)
    out = {k: np.asarray(getattr(d, k)) for k in ("x", "y", "z", "classification", "intensity", "return_number",
                                                  "number_of_returns") if hasattr(d, k)}
    crs = d.header.parse_crs()
    out["crs"] = crs.to_string() if crs else None
    vals, cnt = np.unique(out["classification"], return_counts=True)
    print(f"{_name(p)}: {len(out['x'])} points, CRS {out['crs']}, classes {dict(zip(vals.tolist(), cnt.tolist()))}")
    return out


# ---------------------------------------------------------------- IFC
def ifc_spaces(f):
    import ifcopenshell
    import ifcopenshell.util.element as ue
    import pandas as pd
    p = _path(f)
    m = ifcopenshell.open(p)
    rows = []
    for s in m.by_type("IfcSpace"):
        st = ue.get_container(s) or getattr(ue, "get_aggregate", lambda x: None)(s)
        r = {"GlobalId": s.GlobalId, "Name": s.Name, "LongName": getattr(s, "LongName", None),
             "storey": getattr(st, "Name", None), "storey_elev": getattr(st, "Elevation", None)}
        for pset, props in (ue.get_psets(s) or {}).items():
            for k, v in props.items():
                if k != "id":
                    r[f"{pset}.{k}"] = v
        rows.append(r)
    df = pd.DataFrame(rows)
    units = [(u.UnitType, getattr(u, "Prefix", None), getattr(u, "Name", None))
             for u in m.by_type("IfcSIUnit") if u.UnitType in ("LENGTHUNIT", "AREAUNIT", "VOLUMEUNIT")]
    print(f"{_name(p)}: {len(df)} spaces, schema {m.schema}, units {units}; columns: {list(df.columns)[:30]}")
    return df


# ---------------------------------------------------------------- SQLite
def sql(f, query: str):
    import sqlite3
    import pandas as pd
    c = sqlite3.connect(f"file:{_path(f)}?mode=ro", uri=True)
    return pd.read_sql_query(query, c)


def sql_tables(f):
    import sqlite3
    c = sqlite3.connect(f"file:{_path(f)}?mode=ro", uri=True)
    for (t,) in c.execute("select name from sqlite_master where type in ('table','view')"):
        cols = [r[1] for r in c.execute(f'pragma table_info("{t}")')]
        n = c.execute(f'select count(*) from "{t}"').fetchone()[0]
        print(f"{t}: {n} rows; columns {cols}")


# ---------------------------------------------------------------- X2 typed helpers (generic)
def ifc_storeys(f):
    """Storeys with elevation (file length unit) and the IfcSpace children reached through aggregation."""
    import ifcopenshell
    import pandas as pd
    m = ifcopenshell.open(_path(f))
    rows = []
    for st in m.by_type("IfcBuildingStorey"):
        sp = [o for r in (st.IsDecomposedBy or []) for o in r.RelatedObjects if o.is_a("IfcSpace")]
        rows.append({"storey": st.Name, "elevation": st.Elevation, "n_spaces": len(sp),
                     "spaces": [s.Name for s in sp][:12]})
    units = [f"{(u.Prefix or '')}{u.Name}" for u in m.by_type("IfcSIUnit") if u.UnitType == "LENGTHUNIT"]
    df = pd.DataFrame(rows)
    print(f"length unit: {units}; {len(df)} storeys"); print(df.drop(columns=["spaces"]).to_string())
    return df


def ifc_space_z(f, name):
    """Min / max model-world Z of an IfcSpace body (in the file's length unit) found by Name or LongName."""
    import ifcopenshell
    import ifcopenshell.geom
    import numpy as np
    m = ifcopenshell.open(_path(f))
    cand = [s for s in m.by_type("IfcSpace") if name in (s.Name, getattr(s, "LongName", None))]
    if not cand:
        names = [s.Name for s in m.by_type("IfcSpace")]
        raise KeyError(f"NOT FOUND: space {name!r}. Closest: {difflib.get_close_matches(str(name), names, n=5)}")
    st = ifcopenshell.geom.settings()
    st.set("use-world-coords", True)
    out = []
    for s in cand:
        try:
            v = np.array(ifcopenshell.geom.create_shape(st, s).geometry.verts).reshape(-1, 3)
            out.append({"Name": s.Name, "LongName": getattr(s, "LongName", None), "z_min": float(v[:, 2].min()),
                        "z_max": float(v[:, 2].max()), "span": float(v[:, 2].max() - v[:, 2].min()),
                        "source": "Body geometry, world coordinates"})
        except Exception as e:
            import ifcopenshell.util.placement as up
            z = float(up.get_local_placement(s.ObjectPlacement)[2, 3]) if s.ObjectPlacement else None
            out.append({"Name": s.Name, "LongName": getattr(s, "LongName", None), "placement_z": z,
                        "source": f"no usable Body geometry ({e}); placement origin Z in the file length unit"})
    print(out, "(geometry kernel returns metres for most builds; compare with the declared length unit)")
    return out


def sql_find(f, text, limit: int = 20):
    """Rows of any table whose text columns contain `text` (case-insensitive)."""
    import sqlite3
    c = sqlite3.connect(f"file:{_path(f)}?mode=ro", uri=True)
    hits = []
    for (t,) in c.execute("select name from sqlite_master where type='table'"):
        cols = [r[1] for r in c.execute(f'pragma table_info("{t}")')]
        cond = " or ".join(f'cast("{x}" as text) like ?' for x in cols)
        for r in c.execute(f'select * from "{t}" where {cond} limit {limit}', [f"%{text}%"] * len(cols)):
            hits.append((t, dict(zip(cols, [str(x)[:200] for x in r]))))
            if len(hits) >= limit:
                break
    for t, r in hits:
        print(t, r)
    if not hits:
        print(f"no row contains {text!r}")
    return hits


def _secs(t: str) -> int:
    parts = [int(x) for x in str(t).strip().split(":")]
    parts += [0] * (3 - len(parts))                 # accept HH:MM as well as HH:MM:SS
    h, m, s = parts[:3]
    return h * 3600 + m * 60 + s


def earliest_arrival(feed, from_stop, to_stop, depart: str, date: str, min_transfer: int = 0):
    """Earliest arrival on a GTFS feed (zip) by connection scan. from_stop / to_stop: stop_id or stop_name.
    Honours the service calendar for `date` (YYYYMMDD), pickup_type/drop_off_type == 1 (not allowed) and a minimum
    transfer time in seconds between trips. Returns dict(arrival, legs)."""
    import zipfile
    import pandas as pd
    date = re.sub(r"\D", "", str(date))[:8]          # accept 2026-03-04 as well as 20260304
    z = zipfile.ZipFile(_path(feed))
    rd = lambda n: pd.read_csv(z.open(next(x for x in z.namelist() if x.endswith(n))), dtype=str).fillna("")
    stops, trips, st = rd("stops.txt"), rd("trips.txt"), rd("stop_times.txt")
    ids = lambda s: set(stops.loc[(stops.stop_id == s) | (stops.stop_name == s), "stop_id"])
    src, dst = ids(from_stop), ids(to_stop)
    if not src or not dst:
        raise KeyError(f"NOT FOUND stop: {from_stop if not src else to_stop}. Closest: "
                       f"{difflib.get_close_matches(str(from_stop if not src else to_stop), list(stops.stop_name), n=5)}")
    active = set()
    names = z.namelist()
    wd = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"][
        pd.Timestamp(date).weekday()]
    if any(n.endswith("calendar.txt") for n in names):
        cal = rd("calendar.txt")
        active |= set(cal.loc[(cal[wd] == "1") & (cal.start_date <= date) & (cal.end_date >= date), "service_id"])
    if any(n.endswith("calendar_dates.txt") for n in names):
        cd = rd("calendar_dates.txt")
        active |= set(cd.loc[(cd.date == date) & (cd.exception_type == "1"), "service_id"])
        active -= set(cd.loc[(cd.date == date) & (cd.exception_type == "2"), "service_id"])
    run = set(trips.loc[trips.service_id.isin(active), "trip_id"])
    st = st[st.trip_id.isin(run)].copy()
    st["seq"] = st.stop_sequence.astype(int)
    st = st.sort_values(["trip_id", "seq"])
    conns = []
    for tid, g in st.groupby("trip_id"):
        g = g.to_dict("records")
        for a, b in zip(g, g[1:]):
            pick_ok = a.get("pickup_type", "") != "1"
            drop_ok = (b.get("drop_off_type", "") or b.get("dropoff_type", "")) != "1"
            conns.append((_secs(a["departure_time"]), _secs(b["arrival_time"]), a["stop_id"], b["stop_id"], tid,
                          pick_ok, drop_ok))
    conns.sort()
    best = {s: _secs(depart) for s in src}       # earliest time a passenger can stand at a stop
    trip_ok, via, onboard = {}, {}, {}
    for dep, arr, a, b, tid, pick_ok, drop_ok in conns:
        boarded = trip_ok.get(tid)
        if not boarded and pick_ok and a in best:
            need = 0 if (a in src or via.get(a, (None,))[0] in (None, tid)) else min_transfer
            if best[a] + need <= dep:
                trip_ok[tid] = True; boarded = True; onboard[tid] = (a, dep)
        if boarded and drop_ok and arr < best.get(b, 10 ** 9):   # riding through continues even if no drop-off here
            best[b] = arr; via[b] = (tid, onboard[tid][0], onboard[tid][1])
    tgt = min(dst, key=lambda s: best.get(s, 10 ** 9))
    if tgt not in best or tgt in src:
        print("no connection found"); return None
    legs, s = [], tgt
    while s in via and s not in src:
        tid, a, dep = via[s]; legs.append((tid, a, s, dep, best[s])); s = a
    hm = lambda x: f"{x // 3600:02d}:{x % 3600 // 60:02d}:{x % 60:02d}"
    res = {"arrival": hm(best[tgt]), "legs": [(t, a, b, hm(d), hm(r)) for t, a, b, d, r in reversed(legs)]}
    print(res)
    return res


# ---------------------------------------------------------------- CSV dialect (X7)
def csv_dialect(f, nbytes: int = 262144) -> dict:
    """Sniff a delimited text file: encoding (utf-8 / utf-8-sig with BOM / cp1252), separator (, ; tab |) and decimal
    separator ('.' or ','). Decimal comma is only declared when the separator is not ',' and most numeric-looking
    fields are of the form 123,45. Returns dict(sep, decimal, encoding, odd)."""
    import re as _re
    b = open(_path(f), "rb").read(nbytes)
    if b.startswith(b"\xef\xbb\xbf"):
        enc = "utf-8-sig"
    else:
        try:
            b.decode("utf-8")
            enc = "utf-8"
        except UnicodeDecodeError as e:
            enc = "utf-8" if e.start > len(b) - 4 else "cp1252"     # a cut multibyte char at the end is still utf-8
    t = b.decode(enc if enc != "utf-8-sig" else "utf-8-sig", errors="replace")
    lines = [l for l in t.splitlines()[:200] if l.strip()]
    if not lines:
        return {"sep": ",", "decimal": ".", "encoding": enc, "odd": enc != "utf-8"}
    cand = [",", ";", "\t", "|"]
    def score(s):
        n = [l.count(s) for l in lines[:50]]
        return (n[0] > 0) * (sum(1 for x in n if x == n[0]) / len(n)) * (1 + min(n[0], 50) / 100)
    sep = max(cand, key=score)
    dec = "."
    if sep != ",":
        fields = [x for l in lines[1:200] for x in l.split(sep)]
        comma = sum(1 for x in fields if _re.fullmatch(r"-?\d+,\d+", x.strip()))
        dot = sum(1 for x in fields if _re.fullmatch(r"-?\d+\.\d+", x.strip()))
        dec = "," if comma > dot else "."
    return {"sep": sep, "decimal": dec, "encoding": enc, "odd": sep != "," or dec != "." or enc != "utf-8"}


# ---------------------------------------------------------------- entity trace (X8)
_STOP = set("""about above after again against all also among and any are area areas based because been before being
below between both but can cannot could data does done each either every field file files first from given have
having here into just last later least less like many more most much must near next none only other over per same
should since some such than that their them then there these they this those through total under until used using
value values very were what when where which while will with within without would year years""".split())


@lru_cache(maxsize=1)
def _entity_index():
    """norm text value -> {field: [count, first locator, raw value]} over the pack's text-valued fields and the field
    names themselves. Light (distinct values only), so it can cover large CSV / GeoJSON files."""
    import pandas as pd
    from g4g.valueindex import norm_text
    idx: dict = {}

    def add(val, field, loc, count=1):
        if not isinstance(val, str):
            return
        v = val.strip()
        if not (3 <= len(v) <= 80) or not re.search(r"[A-Za-zÀ-ÿ]", v):
            return
        k = norm_text(v)
        e = idx.setdefault(k, {}).setdefault(field, [0, loc, v])
        e[0] += count

    for sid, p in FILES.items():
        n = NAMES.get(sid, os.path.basename(p)); ext = n.rsplit(".", 1)[-1].lower()
        try:
            size = os.path.getsize(p)
            if ext == "csv" and size < 150e6:
                d = csv_dialect(sid)
                df = pd.read_csv(p, sep=d["sep"], encoding=d["encoding"], dtype=str, keep_default_na=False,
                                 on_bad_lines="skip", engine="python" if size < 2e6 else "c")
                for col in df.columns:
                    add(str(col), f"{n} column name", f"{n}, header")
                    s = df[col]
                    if s.nunique() > 300_000:
                        continue
                    first = {}
                    for i, v in zip(s.index, s.values):
                        if v not in first:
                            first[v] = i
                    for v, c in s.value_counts().items():
                        add(v, f"{n} column {col}", f"{n}, record {first[v] + 2} (header = record 1)", int(c))
            elif ext in ("geojson", "json") and size < 150e6:
                dd = json.load(open(p, encoding="utf-8", errors="replace"))
                feats = dd.get("features") if isinstance(dd, dict) else None
                recs = feats if feats else (dd if isinstance(dd, list) else [])
                if not isinstance(recs, list):
                    continue
                for i, r in enumerate(recs):
                    props = r.get("properties", r) if isinstance(r, dict) else {}
                    if not isinstance(props, dict):
                        continue
                    for k, v in props.items():
                        if i == 0:
                            add(str(k), f"{n} property name", f"{n}, properties")
                        add(v if isinstance(v, str) else None, f"{n} properties.{k}", f"{n}, feature #{i} properties.{k}")
            elif ext in ("xlsx", "ods", "xlsm") and size < 40e6:
                from g4g.tables import read_workbook
                wb = read_workbook(p)
                for sh in wb.sheets:
                    g = wb.grid(sh)
                    for (r, c), cell in g.items():
                        if not isinstance(cell.display, str):
                            continue
                        row = " | ".join(str(g[(r, cc)].display)[:30] for cc in range(1, 8) if (r, cc) in g)
                        add(cell.display, f"{n} sheet {sh}", f"{n}, sheet {sh}, cell {cell.a1} (row {r}: {row[:160]})")
        except Exception:
            continue
    return idx


def trace_entities(question: str, limit: int = 8) -> list:
    """Pack text values (and field names) that occur verbatim in the question, longest first, with where they are
    stored and how often. Prints one line per match."""
    from g4g.valueindex import norm_text
    qn = " " + norm_text(question) + " "
    idx = _entity_index()
    found = []
    for k, fields in idx.items():
        if len(k) < 4 or k in _STOP:
            continue
        pos = qn.find(k)
        if pos < 0:
            continue
        # whole-token match only
        if qn[pos - 1].isalnum() or qn[pos + len(k)].isalnum():
            continue
        is_name = any("column name" in f or "property name" in f for f in fields)
        if " " not in k and not re.search(r"[\d_\-.]", k) and k.isalpha() and not is_name and len(k) < 10:
            continue
        found.append((pos, len(k), k, fields))
    found.sort(key=lambda x: -x[1])
    keep = []
    for f in found:                      # drop matches inside a longer kept match
        if any(f[0] >= g[0] and f[0] + f[1] <= g[0] + g[1] for g in keep):
            continue
        keep.append(f)
    out = []
    for pos, ln, k, fields in keep[:limit]:
        items = sorted(fields.items(), key=lambda kv: -kv[1][0])[:3]
        desc = "; ".join(f"{fld}: {c} record(s), e.g. {loc}" for fld, (c, loc, raw) in items)
        raw = items[0][1][2]
        print(f"{raw!r} -> {desc}")
        out.append((raw, items))
    if not out:
        print("no pack value occurs verbatim in the question")
    return out


# ---------------------------------------------------------------- passage retrieval (X9, non-generative BM25)
_WORD = re.compile(r"[A-Za-zÀ-ÿ]+|\d+(?:[.,]\d+)?")


def _passages(sid: str, win: int = 700, step: int = 450) -> list:
    """(locator, text) windows over a document's text: PDFs by physical page, other text by line ranges."""
    p = FILES[sid]
    return list(_passages_of(p, NAMES.get(sid, os.path.basename(p)), win, step))


@lru_cache(maxsize=64)
def _passages_of(p: str, n: str, win: int, step: int) -> tuple:
    ext = n.rsplit(".", 1)[-1].lower()
    out = []
    if ext == "pdf":
        for pi, t in enumerate(_pdf_pages(p)):
            t = re.sub(r"[ \t]+", " ", t)
            for i in range(0, max(1, len(t) - win // 3), step):
                out.append((f"{n}, page {pi + 1}", t[i:i + win]))
    else:
        raw = open(p, encoding="utf-8", errors="replace").read()
        if ext in ("html", "htm", "xml"):
            raw = re.sub(r"(?is)<(script|style).*?</\1>", " ", raw); raw = re.sub(r"(?s)<[^>]+>", " ", raw)
        lines = raw.splitlines(); buf, start = "", 1
        for li, l in enumerate(lines, 1):
            if not buf:
                start = li
            buf += l.strip() + " "
            if len(buf) >= win:
                out.append((f"{n}, lines {start}-{li}", buf)); buf = ""
        if buf.strip():
            out.append((f"{n}, lines {start}-{len(lines)}", buf))
    return tuple(out)


@lru_cache(maxsize=2)
def _cross_encoder(name: str):
    import contextlib
    import io
    from fastembed.rerank.cross_encoder import TextCrossEncoder
    cache = os.environ.get("G4G_FASTEMBED", "hf/fastembed")
    with contextlib.redirect_stderr(io.StringIO()):
        return TextCrossEncoder(name, cache_dir=cache, threads=int(os.environ.get("G4G_RERANK_THREADS", "2")))


def retrieve(question: str, k: int = 8, min_chars: int = 6000, exts=("pdf", "html", "htm", "txt", "md", "xml")):
    """Top-k BM25 passages for the question over the pack's long documents (shorter ones are already in the dossier
    in full). Prints 'locator | passage'. Purely lexical; no model involved."""
    import math
    from collections import Counter
    docs = []
    for sid, p in FILES.items():
        n = NAMES.get(sid, os.path.basename(p)); ext = n.rsplit(".", 1)[-1].lower()
        if ext not in exts:
            continue
        try:
            if ext != "pdf" and os.path.getsize(p) < min_chars:
                continue
            docs += [(sid, loc, t) for loc, t in _passages(sid)]
        except Exception:
            continue
    if not docs:
        print("no long documents in the pack"); return []
    toks = [[w.lower() for w in _WORD.findall(t)] for _, _, t in docs]
    df = Counter(w for ts in toks for w in set(ts)); N = len(docs); avg = sum(map(len, toks)) / N
    q = [w.lower() for w in _WORD.findall(question) if w.lower() not in _STOP and (len(w) > 2 or w[0].isdigit())]
    def bm25(ts):
        c = Counter(ts); L = len(ts)
        return sum(math.log(1 + (N - df[w] + 0.5) / (df[w] + 0.5)) * c[w] * 2.2 / (c[w] + 1.2 * (0.25 + 0.75 * L / avg))
                   for w in set(q) if w in c)
    ranked = sorted(range(N), key=lambda i: -bm25(toks[i]))
    rr = os.environ.get("G4G_RERANK", "")
    if rr:                               # A2: cross-encoder rerank of the BM25 top-60 (non-generative, CPU)
        try:
            pool = ranked[:60]
            ce = _cross_encoder(rr)
            sc = list(ce.rerank(question[:1000], [" ".join(docs[i][2].split())[:1200] for i in pool]))
            ranked = [pool[j] for j in sorted(range(len(pool)), key=lambda j: -sc[j])] + ranked[60:]
        except Exception as e:           # never let the reranker break retrieval
            print(f"(rerank unavailable: {type(e).__name__})")
    out, seen = [], set()
    for i in ranked:
        sid, loc, t = docs[i]
        if (loc, t[:80]) in seen:
            continue
        seen.add((loc, t[:80]))
        print(f"[{sid}] {loc} | {' '.join(t.split())[:650]}")
        out.append((sid, loc, t))
        if len(out) >= k:
            break
    return out
