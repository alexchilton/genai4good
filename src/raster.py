"""Zonal statistics on the GeoTIFFs a question cites, without the model (66 of 600 Test questions cite a .tif).

For each zone (a polygon the question names, else the raster's whole extent): valid cells, cell area in square metres,
mean / min / max for a continuous raster, cells at or above every threshold the question gives in metres or feet, and
area per class for a categorical raster (class names from a 'NN Name, NN Name' legend in the cited text sources).
Two float rasters on one grid that the question calls a difference (DSM - DTM, surface - terrain) become one raster.
Every result is a fact line with its own evidence line.
"""
import json
import math
import re

import numpy as np

import tools

GENERIC = {"study", "area", "areas", "zone", "zones", "the", "and", "of", "site", "block", "blocks"}
FT = 0.3048006096012192                           # US survey foot in metres
DIFF_Q = re.compile(r"difference|dsm\s*[-−–]\s*dtm|minus|surface\s*[-−–]\s*terrain|height above", re.I)
THRESH = re.compile(r"(?:≥|>=|at or above|at least|above|over|exceed\w*|more than)\s*(-?\d+(?:\.\d+)?)\s*(m|metres?|meters?|ft|feet)\b"
                    r"|(-?\d+(?:\.\d+)?)\s*(m|metres?|meters?|ft|feet)\s*(?:or (?:more|higher|above)|and above)", re.I)


def _is_tif(sid):
    return tools.name(sid).lower().endswith((".tif", ".tiff"))


def legend(sids):
    """{code: name} from 'NN Name, NN Name and NN Name' runs in the cited text sources (ESA WorldCover notes)."""
    out = {}
    for s in sids:
        if not tools.name(s).lower().endswith((".txt", ".md", ".json", ".csv", ".xml", ".qml")):
            continue
        try:
            txt = " ".join(tools.text(s).split())
        except Exception:
            continue
        for run in re.finditer(r"(?:\b\d{1,3} [A-Z][\w/ -]{2,40}?(?:,| and| or|\.|;)\s*){3,}", txt):
            for code, nm in re.findall(r"\b(\d{1,3}) ([A-Z][\w/ -]{2,40}?)(?=,| and| or|\.|;|$)", run.group(0)):
                out.setdefault(int(code), nm.strip())
    return out


def _unit(crs):
    w = crs.to_wkt().lower() if crs else ""
    return "ft" if "foot" in w or "feet" in w else "m"


def _cell_area(ds, rows):
    """Square metres of each cell, per raster row (geographic grids shrink with latitude)."""
    a, b = abs(ds.transform.a), abs(ds.transform.e)
    if ds.crs and ds.crs.is_geographic:
        lat_top = ds.transform.f + ds.transform.e * rows
        lat_bot = lat_top + ds.transform.e
        r = 6371008.8
        return (math.pi / 180) * r * r * a * np.abs(np.sin(np.radians(lat_top)) - np.sin(np.radians(lat_bot)))
    f = FT if _unit(ds.crs) == "ft" else 1.0
    return np.full(len(rows), a * b * f * f)


def _zones(question, sids, crs):
    """[(label, geometry in the raster CRS, source sid)] for polygons whose name the question contains."""
    import geopandas as gpd
    q = question.lower()
    qw = set(re.findall(r"[a-zà-ÿ0-9']+", q))
    out = []
    for s in sids:
        if not tools.name(s).lower().endswith((".geojson", ".gpkg", ".gml", ".shp", ".json", ".kml")):
            continue
        try:
            for layer in (tools.layers(s) or [None]):
                g = gpd.read_file(tools.path(s), layer=layer) if layer else gpd.read_file(tools.path(s))
                if g.empty or not g.geom_type.isin(["Polygon", "MultiPolygon"]).any():
                    continue
                g = g[g.geom_type.isin(["Polygon", "MultiPolygon"])]
                if crs is not None and g.crs is not None:
                    g = g.to_crs(crs)
                for _, row in g.iterrows():
                    for c, v in row.items():
                        if c == "geometry" or not isinstance(v, str) or len(v) < 3:
                            continue
                        words = set(re.findall(r"[a-zà-ÿ0-9']+", v.lower())) - GENERIC
                        if words and (v.lower() in q or words <= qw):
                            out.append((v, row.geometry, s))
                            break
        except Exception:
            continue
    return out[:6]


def _cover(geom, crs, valid_m2):
    """' (p% of the zone's z ha)': how much of the polygon the raster's valid cells cover. "What percentage of the
    eThekwini boundary does the northern tile cover" was answered with a 50% share of 2 records (Test 02b49f14)."""
    if geom is None:
        return ""
    import geopandas as gpd
    try:
        z = float(gpd.GeoSeries([geom], crs=crs).to_crs(6933).area.iloc[0]) if crs and crs.is_geographic else float(geom.area) * (
            FT * FT if _unit(crs) == "ft" else 1.0)
    except Exception:
        return ""
    p = 100 * valid_m2 / z if z > 0 else 100
    return f" ({p:.2f}% of the zone's {_fmt(z / 1e4)} ha)" if p < 99.5 else ""   # full cover says nothing (01711f46)


def _thresholds(question):
    out = []
    for m in THRESH.finditer(question):
        v, u = (m.group(1), m.group(2)) if m.group(1) else (m.group(3), m.group(4))
        out.append((float(v), "ft" if u.lower().startswith(("ft", "feet")) else "m"))
    return list(dict.fromkeys(out))


def _fmt(x, d=2):
    return f"{x:,.{d}f}"


def raster_facts(question, sids):
    """-> [(fact line, sid, locator, quote)] for every cited GeoTIFF, per named zone."""
    tifs = [s for s in sids if _is_tif(s)]
    if not tifs:
        return []
    import rasterio
    from rasterio.mask import mask as rmask
    dss = {s: rasterio.open(tools.path(s)) for s in tifs}
    try:
        floats = [s for s in tifs if dss[s].dtypes[0].startswith("float")]
        grids = {}
        for s in floats:
            grids.setdefault((dss[s].shape, tuple(dss[s].transform)), []).append(s)
        layers = []                                # (label, sids, kind)
        pair = next((v for v in grids.values() if len(v) == 2), None)
        if pair and DIFF_Q.search(question):
            hi = sorted(pair, key=lambda s: not re.search(r"surface|dsm|max|top", tools.name(s), re.I))
            layers.append((f"{tools.name(hi[0])} minus {tools.name(hi[1])}", hi, "diff"))
        used = {x for _, ss, _ in layers for x in ss}   # a difference replaces its two inputs: their own '>= 6 m' shares
        layers += [(tools.name(s), [s], "float" if s in floats else "class") for s in tifs if s not in used]   # mislead
        names = legend(sids)
        lines = []
        for label, ss, kind in layers:
            ds = dss[ss[0]]
            zones = _zones(question, sids, ds.crs) or [("the whole raster", None, None)]
            unit = _unit(ds.crs)
            for zlab, geom, zsid in zones:
                try:
                    if geom is not None:
                        arrs = [rmask(dss[s], [geom.__geo_interface__], crop=True, filled=False)[0][0] for s in ss]
                        win = rasterio.windows.from_bounds(*geom.bounds, transform=ds.transform).round_offsets()
                        row0 = max(int(win.row_off), 0)
                    else:
                        arrs = [dss[s].read(1, masked=True) for s in ss]
                        row0 = 0
                except Exception:
                    continue
                a = arrs[0] - arrs[1] if kind == "diff" else arrs[0]
                a = np.ma.masked_invalid(a)
                rows = np.arange(row0, row0 + a.shape[0])
                area_row = _cell_area(ds, rows)
                valid = ~np.ma.getmaskarray(a)
                n = int(valid.sum())
                if not n:
                    lines.append((f"{label} inside {zlab}: no valid cells.", ss[0], f"zonal statistics inside {zlab}", ""))
                    continue
                cell_m2 = valid * area_row[:, None]
                tot = float(cell_m2.sum())
                where = f"{label} inside {zlab}" + (f" ({tools.name(zsid)})" if zsid else "")
                if kind in ("float", "diff"):
                    v = a.compressed().astype(float)
                    s = (f"{where}: {n:,} valid cells, {_fmt(tot)} m2{_cover(geom, ds.crs, tot)}; mean {v.mean():.4f}, min {v.min():.4f}, max {v.max():.4f}"
                         f" ({'feet' if unit == 'ft' else 'metres'}).")
                    for thr, u in _thresholds(question):
                        t = thr / FT if (u == "m" and unit == "ft") else thr * FT if (u == "ft" and unit == "m") else thr
                        hit = valid & (a.filled(-np.inf) >= t)
                        hm2 = float((hit * area_row[:, None]).sum())
                        s += (f" Cells at or above {thr:g} {u}: {int(hit.sum()):,} ({_fmt(hm2)} m2, "
                              f"{100 * hm2 / tot:.2f}% of the valid area).")
                    lines.append((s, ss[0], f"zonal statistics inside {zlab}", s[:120]))
                else:
                    codes, inv = np.unique(a.compressed(), return_inverse=True)
                    w = np.bincount(inv, weights=cell_m2[valid])
                    order = np.argsort(-w)
                    q = question.lower()
                    keep = [i for i in order[:8]] + [i for i in range(len(codes))
                                                     if names.get(int(codes[i]), "").lower() in q and i not in order[:8]]
                    parts = [f"{names.get(int(codes[i]), f'class {int(codes[i])}')} (code {int(codes[i])}) {_fmt(w[i] / 1e4)} ha "
                             f"({100 * w[i] / tot:.2f}%)" for i in keep]
                    absent = [nm for c, nm in names.items() if nm.lower() in q and c not in set(int(x) for x in codes)]
                    s = f"{where}: {_fmt(tot / 1e4)} ha of valid cells{_cover(geom, ds.crs, tot)}; " + "; ".join(parts) + "."
                    if absent:
                        s += " No cells of " + ", ".join(absent) + "."
                    lines.append((s, ss[0], f"class areas inside {zlab}", s[:120]))
        return lines
    finally:
        for d in dss.values():
            d.close()
