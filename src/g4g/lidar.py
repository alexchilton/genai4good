"""X19 point-cloud + height brief: for packs with a LAZ/LAS file (and optionally DSM/DTM rasters and study polygons)
code computes, before call 1: whole-file point statistics (classification codes, return-number sets incl. the
first-or-last union, Z range, density over the header extent), per named study polygon the selected point records
(boundary included, holes excluded) with class shares and Z percentiles, and the DSM-DTM height difference per
polygon (pixel centre on/inside, holes excluded, float64, identical grid, valid-mask intersection): raw and
admissible (range parsed from the guide) means / percentiles / support areas and the areas at or above the
question's thresholds. The model kept answering "the tools cannot read the point cloud". Generic per format;
the guide's conventions are followed where the code can parse them, and every figure says what it is."""
from __future__ import annotations

import hashlib
import json
import os
import re

from g4g import kit as _kit

_CACHE = os.environ.get("G4G_TYPED_CACHE", "cache/typed")


def _cached(key: str, fn):
    h = hashlib.md5(key.encode()).hexdigest()[:16]
    p = os.path.join(_CACHE, f"lidar_{h}.json")
    try:
        return json.load(open(p))
    except Exception:
        pass
    v = fn()
    try:
        os.makedirs(_CACHE, exist_ok=True)
        tmp = p + f".{os.getpid()}"
        json.dump(v, open(tmp, "w")); os.replace(tmp, p)
    except Exception:
        pass
    return v


def _sig(path):
    st = os.stat(path)
    return f"{os.path.abspath(path)}|{st.st_size}|{int(st.st_mtime)}"


def _read_las(path):
    import laspy
    import numpy as np
    las = laspy.read(path)
    return (np.asarray(las.x), np.asarray(las.y), np.asarray(las.z), np.asarray(las.classification),
            np.asarray(las.return_number), np.asarray(las.number_of_returns), las.header)


def _las_stats(path):
    import numpy as np
    x, y, z, c, rn, nr, h = _read_las(path)
    first, last, single = rn == 1, rn == nr, nr == 1
    cls, cnt = np.unique(c, return_counts=True)
    ext = (float(h.maxs[0] - h.mins[0]), float(h.maxs[1] - h.mins[1]))
    return {"n": int(len(x)), "header_count": int(h.point_count), "point_format": int(h.point_format.id),
            "scales": [float(s) for s in h.scales], "mins": [float(v) for v in h.mins], "maxs": [float(v) for v in h.maxs],
            "z_max": float(z.max()), "z_min": float(z.min()),
            "classes": {int(k): int(v) for k, v in zip(cls, cnt)},
            "first": int(first.sum()), "last": int(last.sum()), "single": int(single.sum()),
            "first_or_last": int((first | last).sum()), "extent_xy": ext,
            "z_by_class": {int(k): [float(np.percentile(z[c == k], q)) for q in (0, 50, 95, 100)] for k in cls[:12]}}


def _polys(srcs_vec, question):
    """named study polygons the question mentions (else all, if few): [(name, shapely geometry, crs)]"""
    import geopandas as gpd
    out = []
    for sid, n in srcs_vec:
        try:
            g = gpd.read_file(_kit._path(sid))
        except Exception:
            continue
        nc = next((c for c in g.columns if c.lower() in ("name", "study", "study_name", "label", "title")), None)
        nc = nc or next((c for c in g.columns if c != "geometry" and g[c].dtype == object), None)
        if nc is None:
            continue
        g = g[g.geometry.notna() & g.geom_type.isin(["Polygon", "MultiPolygon"])]
        names = [str(v) for v in g[nc]]
        hit = [i for i, v in enumerate(names) if v and v.lower() in question.lower()]
        if not hit and len(g) <= 8:
            hit = list(range(len(g)))
        for i in hit:
            out.append((names[i], g.geometry.iloc[i], g.crs))
    return out


def _pts_in(path, name, geom):
    import numpy as np
    import shapely
    x, y, z, c, rn, nr, _ = _read_las(path)
    b = geom.bounds
    m = (x >= b[0]) & (x <= b[2]) & (y >= b[1]) & (y <= b[3])
    idx = np.nonzero(m)[0]
    inside = shapely.intersects_xy(geom, x[idx], y[idx])          # boundary included, hole interiors excluded
    sel = idx[inside]
    zc, cc = z[sel], c[sel]
    cls, cnt = np.unique(cc, return_counts=True)
    zz2 = zc[cc == 2]
    return {"n": int(len(sel)), "classes": {int(k): int(v) for k, v in zip(cls, cnt)},
            "z_p95_all": float(np.percentile(zc, 95)) if len(zc) else None,
            "z_p95_class2": float(np.percentile(zz2, 95)) if len(zz2) else None,
            "z_mean_class2": float(zz2.mean()) if len(zz2) else None,
            "first": int((rn[sel] == 1).sum()), "last": int((rn[sel] == nr[sel]).sum())}


def _raster_pair(srcs_tif):
    dsm = next(((s, n) for s, n in srcs_tif if re.search(r"(?i)surface|dsm", n)), None)
    dtm = next(((s, n) for s, n in srcs_tif if re.search(r"(?i)terrain|dtm|ground", n)), None)
    return (dsm, dtm) if dsm and dtm and dsm != dtm else None


def _diff_stats(dsm_p, dtm_p, geom, lo, hi, thr):
    import numpy as np
    import rasterio
    import shapely
    from rasterio.windows import from_bounds
    with rasterio.open(dsm_p) as a, rasterio.open(dtm_p) as b:
        if a.shape != b.shape or a.transform != b.transform:
            return {"error": "DSM and DTM grids differ (no resampling done)"}
        if geom is None:
            w = None
        else:
            w = from_bounds(*geom.bounds, transform=a.transform).round_offsets().round_lengths()
        A = a.read(1, window=w, masked=True).astype("float64")
        B = b.read(1, window=w, masked=True).astype("float64")
        tr = a.window_transform(w) if w is not None else a.transform
        cell = abs(a.res[0] * a.res[1])
    valid = ~(np.ma.getmaskarray(A) | np.ma.getmaskarray(B))
    if geom is not None:
        rows, cols = np.indices(A.shape)
        xs = tr.c + (cols + 0.5) * tr.a
        ys = tr.f + (rows + 0.5) * tr.e
        inside = shapely.intersects_xy(geom, xs.ravel(), ys.ravel()).reshape(A.shape)
        valid &= inside
    d = (A.filled(np.nan) - B.filled(np.nan))[valid]
    if not len(d):
        return {"pixels": 0}
    ad = d[(d >= lo) & (d <= hi)] if lo is not None else None
    r = {"pixels": int(len(d)), "support_area": float(len(d) * cell), "cell_area": cell,
         "raw_mean": float(d.mean()), "raw_p95": float(np.percentile(d, 95)), "raw_min": float(d.min()),
         "raw_max": float(d.max()),
         "raw_ge": {str(t): [int((d >= t).sum()), float((d >= t).sum() * cell)] for t in thr}}
    if ad is not None and len(ad):
        r.update({"adm_pixels": int(len(ad)), "adm_mean": float(ad.mean()), "adm_p95": float(np.percentile(ad, 95)),
                  "adm_max": float(ad.max()),
                  "adm_ge": {str(t): [int((ad >= t).sum()), float((ad >= t).sum() * cell)] for t in thr}})
    return r


def _guide_range(text):
    m = re.search(r"(-?\d+(?:\.\d+)?)\s*(?:<=|≤)\s*DSM\s*[-−]\s*DTM\s*(?:<=|≤)\s*(-?\d+(?:\.\d+)?)", text)
    return (float(m.group(1)), float(m.group(2))) if m else (None, None)


def lidar_brief(question: str, context: str = "") -> str:
    items = [(sid, _kit.NAMES.get(sid, os.path.basename(p))) for sid, p in _kit.FILES.items()]
    laz = [(s, n) for s, n in items if n.lower().endswith((".laz", ".las"))]
    if not laz:
        return ""
    tif = [(s, n) for s, n in items if n.lower().endswith((".tif", ".tiff"))]
    vec = [(s, n) for s, n in items if n.lower().endswith((".geojson", ".gpkg", ".shp", ".json")) and
           re.search(r"(?i)study|area|zone|polygon|boundar", n)]
    guide = ""
    for s, n in items:
        if n.lower().endswith((".md", ".txt")):
            try:
                guide += open(_kit._path(s), encoding="utf-8", errors="replace").read()[:20000]
            except Exception:
                pass
    lo, hi = _guide_range(guide)
    thr = sorted({float(t) for t in re.findall(r"(?:>=|≥|at or above|above|over)\s*(\d+(?:\.\d+)?)\s*m\b", question)})
    out = ["POINT CLOUD / HEIGHT BRIEF (computed by code before call 1; point records = rows of the LAS file, all "
           "returns; Z is absolute elevation, not height above ground)"]
    for sid, n in laz:
        p = _kit._path(sid)
        s = _cached("stats|" + _sig(p), lambda: _las_stats(p))
        cl = ", ".join(f"code {k}: {v:,} ({v / s['n']:.4%})" for k, v in sorted(s["classes"].items()))
        ex = s["extent_xy"]
        out.append(f"{n} [{sid}]: {s['n']:,} point records (header count {s['header_count']:,}), point format "
                   f"{s['point_format']}, scales {s['scales']}; header XY extent {ex[0]:.2f} x {ex[1]:.2f} "
                   f"(= {ex[0] * ex[1]:,.1f} units^2 -> {s['n'] / max(1e-9, ex[0] * ex[1]):.4f} records per unit^2); "
                   f"Z min {s['z_min']} max {s['z_max']}")
        out.append(f"  classification: {cl}")
        out.append(f"  returns: first (return_number=1) {s['first']:,}; last (return_number=number_of_returns) "
                   f"{s['last']:,}; single (number_of_returns=1, both first and last) {s['single']:,}; first-or-last "
                   f"union {s['first_or_last']:,} (= first + last - single)")
        out.append("  Z percentiles by class [p0, p50, p95, p100]: " +
                   "; ".join(f"{k}: {[round(v, 3) for v in z]}" for k, z in s["z_by_class"].items()))
        for name, geom, crs in _polys(vec, question):
            r = _cached(f"pts|{_sig(p)}|{name}|{geom.wkb_hex[:64]}|{len(geom.wkb_hex)}", lambda: _pts_in(p, name, geom))
            tot = max(1, r["n"])
            out.append(f"  study '{name}': {r['n']:,} point records inside (boundary included, holes excluded); "
                       + ", ".join(f"code {k}: {v:,} ({v / tot:.4%})" for k, v in sorted(r["classes"].items()))
                       + (f"; class-2 Z p95 {r['z_p95_class2']:.4f} (linear), mean {r['z_mean_class2']:.4f}"
                          if r["z_p95_class2"] is not None else "") + f"; all-points Z p95 {r['z_p95_all']}")
    pair = _raster_pair(tif)
    if pair:
        (ds, dn), (ts, tn) = pair
        dp, tp = _kit._path(ds), _kit._path(ts)
        rng = f"admissible = {lo:g} <= DSM-DTM <= {hi:g} (from the guide)" if lo is not None else "no admissible range found in the guide"
        out.append(f"HEIGHT DIFFERENCE {dn} minus {tn} (float64, identical grid, valid in both; pixel centre on/inside "
                   f"the polygon, holes excluded; areas = pixel count x cell area; {rng}; thresholds inclusive; "
                   f"percentiles linear):")
        targets = [("whole raster", None)] + [(nm, g) for nm, g, _ in _polys(vec, question)]
        for nm, g in targets:
            key = f"diff|{_sig(dp)}|{_sig(tp)}|{nm}|{lo}|{hi}|{thr}|{'' if g is None else len(g.wkb_hex)}"
            r = _cached(key, lambda: _diff_stats(dp, tp, g, lo, hi, thr))
            if "error" in r or not r.get("pixels"):
                out.append(f"  {nm}: {r.get('error', 'no valid pixels')}")
                continue
            line = (f"  {nm}: {r['pixels']:,} pixels (support area {r['support_area']:.4f}); raw mean {r['raw_mean']:.6f}, "
                    f"p95 {r['raw_p95']:.4f}, min {r['raw_min']:.4f}, max {r['raw_max']:.4f}")
            for t, (c, a) in r["raw_ge"].items():
                line += f"; raw >= {t}: {c:,} px = {a:.4f}"
            if "adm_mean" in r:
                line += (f" | admissible {r['adm_pixels']:,} px, mean {r['adm_mean']:.6f}, p95 {r['adm_p95']:.4f}, "
                         f"max {r['adm_max']:.4f}")
                for t, (c, a) in r["adm_ge"].items():
                    line += f"; admissible >= {t}: {c:,} px = {a:.4f}"
            out.append(line)
    elif tif:
        import rasterio
        for s, n in tif:
            try:
                with rasterio.open(_kit._path(s)) as r:
                    a = r.read(1, masked=True)
                    out.append(f"raster {n}: {r.width}x{r.height}, res {r.res}, crs {str(r.crs.to_string() if r.crs else None)[:90]}, nodata {r.nodata}, valid "
                               f"{int(a.count()):,}, min {float(a.min()):.4f}, max {float(a.max()):.4f}, mean {float(a.mean()):.4f}")
            except Exception:
                continue
    return "\n".join(out)


def brief(question: str, context: str = "") -> None:
    s = lidar_brief(question, context)
    print(s[:7000] if s else "no point cloud in the pack")
