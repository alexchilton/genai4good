"""X14r categorical rasters (land-cover style): per-class cells, areas and shares inside each boundary polygon
(cell CENTRE inside the polygon, holes excluded, nodata excluded), WGS84 geodesic cell areas for geographic rasters,
plus a change table between two editions on the same grid. The model kept giving up on these ("the sandbox cannot
iterate over cells") or misusing zonal(); code computes the tables before call 1. Generic per format."""
from __future__ import annotations

import hashlib
import json
import os

from g4g import kit as _kit


def _p(f) -> str:
    return _kit._path(f)


def _row_areas(r):
    """Area of one cell in each row: WGS84 geodesic m2 for a geographic CRS, else planar |res_x * res_y|."""
    import numpy as np
    if r.crs is not None and r.crs.is_geographic:
        from pyproj import Geod
        g = Geod(ellps="WGS84")
        t = r.transform
        out = np.empty(r.height)
        for i in range(r.height):
            y0 = t.f + i * t.e
            lons = [t.c, t.c + t.a, t.c + t.a, t.c]
            lats = [y0, y0, y0 + t.e, y0 + t.e]
            out[i] = abs(g.polygon_area_perimeter(lons, lats)[0])
        return out, 1e-6, "km2 (sum of WGS84 geodesic cell areas)"
    unit = (r.crs.linear_units if r.crs is not None else "unit") or "unit"
    k = 1e-6 if unit.lower().startswith("met") else 1.0
    return np.full(r.height, abs(r.res[0] * r.res[1])), k, ("km2 (planar cell size)" if k != 1.0 else f"{unit}^2")


def _cache(key: str) -> str:
    d = os.environ.get("G4G_TYPED_CACHE", "cache/typed")
    os.makedirs(d, exist_ok=True)
    return os.path.join(d, "ras_" + hashlib.md5(key.encode()).hexdigest() + ".json")


def raster_classes(raster, boundary=None, other=None, max_classes: int = 64):
    """Categorical raster summary. boundary: GeoDataFrame / GeoSeries / shapely geometry (cells whose centre is
    inside) or None (whole extent). other: a second categorical raster on the same grid -> change summary.
    Returns dict(table=DataFrame[code, cells, area, share_pct], valid_cells, valid_area, nodata_cells, area_unit,
    change)."""
    import numpy as np
    import pandas as pd
    import rasterio
    from rasterio.features import geometry_mask
    p = _p(raster)
    geom = None
    with rasterio.open(p) as r0:
        crs0 = r0.crs
    if boundary is not None:
        import geopandas as gpd
        if isinstance(boundary, (gpd.GeoDataFrame, gpd.GeoSeries)):
            b = boundary.to_crs(crs0) if boundary.crs is not None else boundary
            geom = b.geometry.union_all() if hasattr(b.geometry, "union_all") else b.geometry.unary_union
        else:
            geom = boundary
    key = json.dumps([p, os.path.getsize(p), geom.wkb_hex[:40000] if geom is not None else None,
                      _p(other) if other is not None else None])
    cp = _cache(key)
    if os.path.exists(cp):
        try:
            d = json.load(open(cp))
            d["table"] = pd.DataFrame(d["table"])
            return d
        except Exception:
            pass
    with rasterio.open(p) as r:
        a = r.read(1)
        nod = r.nodata
        sample = a[:: max(1, a.shape[0] // 400), :: max(1, a.shape[1] // 400)]
        if a.dtype.kind not in "iu" or len(np.unique(sample)) > max_classes:
            raise ValueError("NOT VALID: not a categorical raster (float or many distinct values); use zonal()")
        inside = (geometry_mask([geom], out_shape=a.shape, transform=r.transform, invert=True, all_touched=False)
                  if geom is not None else np.ones(a.shape, bool))
        valid = inside & (a != nod) if nod is not None else inside
        rowA, k, unit = _row_areas(r)
        rr, cc = np.nonzero(valid)
        vals = a[rr, cc]
        codes, inv = np.unique(vals, return_inverse=True)
        cells = np.bincount(inv, minlength=len(codes))
        area = np.bincount(inv, weights=rowA[rr], minlength=len(codes)) * k
        tot = float(area.sum())
        tab = pd.DataFrame({"code": codes.astype(int), "cells": cells.astype(int), "area": area,
                            "share_pct": (area / tot * 100) if tot else area * 0})
        res = {"valid_cells": int(cells.sum()), "valid_area": tot, "nodata_cells": int(inside.sum() - cells.sum()),
               "area_unit": unit, "change": None}
        if other is not None:
            with rasterio.open(_p(other)) as r2:
                if (r2.height, r2.width) != a.shape or r2.transform != r.transform:
                    res["change"] = {"note": "NOT VALID: the two rasters are not on the same grid"}
                else:
                    b = r2.read(1)
                    jv = valid & (b != r2.nodata) if r2.nodata is not None else valid
                    ch = jv & (a != b)
                    jr, _ = np.nonzero(jv)
                    cr, ccc = np.nonzero(ch)
                    pairs = pd.Series(list(zip(a[cr, ccc].tolist(), b[cr, ccc].tolist()))).value_counts().head(8)
                    res["change"] = {"jointly_valid_cells": int(jv.sum()), "changed_cells": int(ch.sum()),
                                     "changed_share_pct": float(ch.sum() / max(1, jv.sum()) * 100),
                                     "jointly_valid_area": float(rowA[jr].sum() * k),
                                     "changed_area": float(rowA[cr].sum() * k),
                                     "top_transitions": {f"{x}->{y}": int(n) for (x, y), n in pairs.items()}}
    try:
        json.dump(dict(res, table=tab.to_dict("list")), open(cp, "w"))
    except Exception:
        pass
    res["table"] = tab
    return res


def _fmt(res, label) -> str:
    t = res["table"]
    u = res["area_unit"].split()[0]
    rows = "; ".join(f"{c}: {n:,} cells {a:.2f} {u} {s:.2f}%" for c, n, a, s in zip(t.code, t.cells, t.area, t.share_pct))
    s = (f"    {label}: valid {res['valid_cells']:,} cells = {res['valid_area']:.2f} {u} (nodata cells excluded: "
         f"{res['nodata_cells']:,}); class code -> {rows}")
    c = res.get("change")
    if c:
        s += "\n      vs the other edition on the same grid: " + (c.get("note") or (
            f"jointly valid {c['jointly_valid_cells']:,} cells ({c['jointly_valid_area']:.2f} {u}); different label "
            f"{c['changed_cells']:,} cells = {c['changed_share_pct']:.2f}% ({c['changed_area']:.2f} {u}); top "
            f"transitions old->new {c['top_transitions']}"))
    return s


def raster_profile(srcs) -> str:
    import geopandas as gpd
    import rasterio
    from shapely.geometry import box
    ras = [s for s in srcs if s.name.lower().endswith((".tif", ".tiff"))]
    polys = []
    for v in srcs:
        if not v.name.lower().endswith((".geojson", ".gpkg", ".shp", ".gml")):
            continue
        try:
            g = gpd.read_file(_p(v.id))
            if 0 < len(g) <= 50 and g.geom_type.isin(["Polygon", "MultiPolygon"]).all():
                polys.append((v, g))
        except Exception:
            pass
    L, cat = [], []
    for s in ras:
        try:
            with rasterio.open(_p(s.id)) as r:
                meta = (box(*r.bounds), r.crs, (r.height, r.width), r.transform)
            res = raster_classes(s.id)
        except ValueError:
            continue
        except Exception as e:
            L.append(f"  {s.name}: class summary failed ({type(e).__name__})")
            continue
        cat.append((s, *meta))
        L.append(f"  {s.name}: categorical {meta[2][0]}x{meta[2][1]}, CRS {meta[1]}, areas in {res['area_unit']}")
        L.append(_fmt(res, "whole raster rectangle"))
    for s, bb, crs, shape, tr in cat:
        twin = next((o for o, _, _, sh2, tr2 in cat if o is not s and sh2 == shape and tr2 == tr), None)
        for v, g in polys:
            gg = g.to_crs(crs) if g.crs is not None else g
            nc = next((c for c in gg.columns if c.lower() in ("name", "municipality", "mun_name", "label", "region")), None)
            nc = nc or next((c for c in gg.columns if c != "geometry" and gg[c].dtype == object), None)
            for i, row in gg.iterrows():
                if not row.geometry.intersects(bb):
                    continue
                nm = row[nc] if nc else f"feature {i}"
                try:
                    res = raster_classes(s.id, row.geometry, other=twin.id if twin is not None else None)
                    L.append(_fmt(res, f"{s.name} inside {v.name} [{nm}] (cell centre inside polygon)"))
                except Exception as e:
                    L.append(f"    {s.name} inside {nm}: failed ({type(e).__name__})")
    if not L:
        return ""
    return ("Categorical rasters, computed by code (raster_classes(raster, boundary=None, other=None) gives the same "
            "for any polygon):\n" + "\n".join(L))
