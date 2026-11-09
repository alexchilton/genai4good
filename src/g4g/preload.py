"""X6 code-routed readers: before the first model call, code loads each heavy-format file into a named sandbox
variable, prints a compact summary plus the exact helper call for this pack, and installs reader guards that turn a
wrong reader (geopandas on a .laz, rasterio on a .geojson, pandas on a .tif ...) into 'NOT VALID ... Use: <call>'.
Generic per file format; nothing here knows any particular pack (specificity gate)."""
from __future__ import annotations

import re

from g4g.packs import Source

POINTS, RASTER, VECTOR = ("laz", "las"), ("tif", "tiff"), ("geojson", "gpkg", "gml", "shp", "json")


def _var(prefix: str, name: str, used: set) -> str:
    stem = re.sub(r"\W+", "_", name.rsplit(".", 1)[0].lower()).strip("_")[:28] or "f"
    v = f"{prefix}_{stem}"
    while v in used:
        v += "_"
    used.add(v)
    return v


def preload_code(srcs: list[Source]) -> str:
    """Python source run in the sandbox (after BOOT). Prints the PRELOADED block shown to the model."""
    used: set = set()
    lines = [GUARDS, "_out = []"]
    rasters, polys = [], []
    for s in srcs:
        ext = s.name.rsplit(".", 1)[-1].lower() if "." in s.name else ""
        n = s.name
        if ext in POINTS:
            v = _var("pts", n, used)
            lines.append(PTS.format(v=v, n=n))
        elif ext in RASTER:
            v = _var("ras", n, used)
            rasters.append((v, n))
            lines.append(RAS.format(v=v, n=n))
        elif ext in VECTOR and not n.lower().endswith(("metadata.json", "records.json")):
            v = _var("gdf", n, used)
            polys.append((v, n))
            lines.append(GEO.format(v=v, n=n))
        elif ext == "zip":
            v = _var("gtfs", n, used)
            lines.append(GTFS.format(v=v, n=n))
    if len(rasters) >= 2 and polys:
        (a, an), (b, bn) = rasters[0], rasters[1]
        p = polys[0][0]
        msg = (f"  zonal(raster_a, polygon, minus=raster_b) = stats of raster_a minus raster_b over cells whose CENTRES "
               f"are inside the polygon (holes and nodata in either raster excluded); returns count, nodata_cells, mean, "
               f"min, max, values. e.g. z = zonal({an!r}, {p}, minus={bn!r}); share = (z['values'] >= 5).mean() * 100")
        lines.append(f"_out.append({msg!r})")
    elif rasters and polys:
        msg = (f"  zonal({rasters[0][1]!r}, {polys[0][0]}) -> count, nodata_cells, mean, values of cells whose CENTRES are "
               f"inside the polygon (holes and nodata excluded)")
        lines.append(f"_out.append({msg!r})")
    lines.append("print('\\n'.join(_out)[:3500])")
    return "\n".join(lines)


GUARDS = r'''
import os as _os, zipfile as _zf
import geopandas as _gpd, rasterio as _rio
def _kind(p):
    s = str(p).lower(); e = _os.path.splitext(s)[1]
    if e in (".laz", ".las"): return "a LAS/LAZ point cloud", f"las({_os.path.basename(str(p))!r}) (or the preloaded pts_ variable)"
    if e in (".tif", ".tiff"): return "a GeoTIFF raster", f"zonal({_os.path.basename(str(p))!r}, polygon) or rasterio.open(...) (or the preloaded ras_ variable)"
    if e in (".geojson", ".gpkg", ".gml", ".shp"): return "a vector layer", f"geo({_os.path.basename(str(p))!r}) (or the preloaded gdf_ variable)"
    if e == ".ifc": return "an IFC building model", f"ifc_spaces({_os.path.basename(str(p))!r}) / ifc_storeys(...) / ifcopenshell.open(...)"
    if e in (".sqlite", ".db", ".gpkg_"): return "a SQLite database", f"sql_tables({_os.path.basename(str(p))!r}) then sql(f, query)"
    if e in (".xlsx", ".ods", ".xls"): return "a workbook", f"read_workbook({_os.path.basename(str(p))!r}) or sheet_grid(...)"
    if e == ".pdf": return "a PDF", f"pdf_find({_os.path.basename(str(p))!r}, regex) / pdf_page(f, n)"
    if e == ".zip":
        try:
            if any(n.endswith("stop_times.txt") for n in _zf.ZipFile(p).namelist()):
                return "a GTFS feed (zip)", f"earliest_arrival({_os.path.basename(str(p))!r}, from_stop, to_stop, depart='HH:MM:SS', date='YYYYMMDD', min_transfer=s) (or the preloaded gtfs_ tables)"
        except Exception:
            pass
    return None, None
def _guard(fn, label, bad):
    def w(p, *a, **k):
        kind, use = _kind(p) if isinstance(p, (str, _os.PathLike)) else (None, None)
        if kind and any(str(p).lower().endswith(b) for b in bad):
            raise ValueError(f"NOT VALID: {label} cannot read {_os.path.basename(str(p))}: it is {kind}. Use: {use}")
        return fn(p, *a, **k)
    w.__doc__ = fn.__doc__
    return w
_NOTVEC = (".laz", ".las", ".tif", ".tiff", ".ifc", ".sqlite", ".db", ".xlsx", ".ods", ".pdf", ".zip")
_NOTRAS = (".laz", ".las", ".geojson", ".gpkg", ".gml", ".shp", ".ifc", ".sqlite", ".db", ".xlsx", ".ods", ".csv", ".pdf", ".zip", ".json")
_NOTCSV = (".laz", ".las", ".tif", ".tiff", ".ifc", ".sqlite", ".db", ".xlsx", ".ods", ".pdf", ".geojson", ".gpkg", ".zip")
_gpd.read_file = _guard(_gpd.read_file, "geopandas.read_file", _NOTVEC)
_rio.open = _guard(_rio.open, "rasterio.open", _NOTRAS)
pd.read_csv = _guard(pd.read_csv, "pandas.read_csv", _NOTCSV)
pd.read_file = _gpd.read_file
import importlib.abc as _iabc, sys as _sys
class _NoGdal(_iabc.MetaPathFinder):
    def find_spec(self, name, path=None, target=None):
        if name == "osgeo" or name.startswith("osgeo."):
            raise ModuleNotFoundError("NOT VALID: GDAL Python bindings (osgeo) are not installed here. Use rasterio / "
                                      "zonal(raster, polygon, minus=...) for rasters and geo(f) for vector layers.")
        return None
_sys.meta_path.insert(0, _NoGdal())
_geo0 = geo
def geo(f, layer=None):
    kind, use = _kind(_kit._path(f)) if isinstance(f, str) else (None, None)
    if kind and kind != "a vector layer" and not str(f).lower().endswith((".json", ".zip")):
        raise ValueError(f"NOT VALID: geo() reads vector layers; {f} is {kind}. Use: {use}")
    return _geo0(f, layer)
'''

PTS = r'''
try:
    import laspy as _lp
    with _lp.open({n!r}) as _f:
        _np_ = _f.header.point_count
    if _np_ <= 12_000_000:
        import contextlib as _cl, io as _io
        with _cl.redirect_stdout(_io.StringIO()):
            {v} = las({n!r})
        _c = np.unique({v}["classification"], return_counts=True)
        _z = {v}["z"]
        _out.append(f"{v}  [already loaded; same as las({n!r})]: dict of numpy arrays, {{len(_z):,}} points; keys {{[k for k in {v} if k != 'crs']}}; "
                    f"CRS {{{v}['crs']}}; z is in scaled units (metres if the CRS is metric), range {{_z.min():.2f}}..{{_z.max():.2f}}; "
                    f"classification counts {{dict(zip(_c[0].tolist(), _c[1].tolist()))}}")
        _out.append(f"  e.g. z6 = {v}['z'][{v}['classification'] == 6]; np.percentile(z6, 95); (({v}['classification'] >= 3) & ({v}['classification'] <= 5)).sum()")
    else:
        _out.append(f"{n}: {{_np_:,}} points (too many to preload); use las({n!r}) or laspy chunked reading")
except Exception as _e:
    _out.append(f"{n}: preload failed ({{type(_e).__name__}}: {{str(_e)[:120]}}); use las({n!r})")
'''

RAS = r'''
try:
    with _rio.open(_kit._path({n!r})) as _r:
        _a = _r.read(1).astype("float64"); _nd = _r.nodata
        _m = np.isnan(_a) | ((_a == _nd) if _nd is not None else False)
        _a[_m] = np.nan
        {v} = {{"a": _a, "transform": _r.transform, "crs": str(_r.crs), "nodata": _nd, "res": _r.res,
               "bounds": tuple(_r.bounds), "path": _kit._path({n!r})}}
    _out.append(f"{v}  [already loaded from {n!r}]: dict; {v}['a'] = {{_a.shape[0]}}x{{_a.shape[1]}} float array (nodata {{_nd}} -> NaN, "
                f"{{int(_m.sum())}} cells), cell {{abs({v}['res'][0]):g}} x {{abs({v}['res'][1]):g}}, CRS {{{v}['crs']}}, "
                f"valid range {{np.nanmin(_a):.2f}}..{{np.nanmax(_a):.2f}}; also 'transform', 'bounds'")
except Exception as _e:
    _out.append(f"{n}: preload failed ({{type(_e).__name__}}: {{str(_e)[:120]}}); use zonal() or rasterio.open")
'''

GEO = r'''
try:
    import contextlib as _cl, io as _io
    with _cl.redirect_stdout(_io.StringIO()):
        {v} = geo({n!r})
    _cols = [c for c in {v}.columns if c != "geometry"]
    _out.append(f"{v}  [already loaded; same as geo({n!r})]: GeoDataFrame, {{len({v})}} features, geometry {{sorted(set({v}.geom_type))}}, "
                f"CRS {{{v}.crs.to_string() if {v}.crs else None}}; columns {{_cols[:14]}}")
except Exception as _e:
    pass
'''

GTFS = r'''
try:
    _z = _zf.ZipFile(_kit._path({n!r}))
    _mem = [m for m in _z.namelist() if m.endswith(".txt")]
    if any(m.endswith("stop_times.txt") for m in _mem):
        {v} = {{}}
        for _m in _mem:
            if _z.getinfo(_m).file_size < 150e6:
                {v}[_m.rsplit("/", 1)[-1][:-4]] = pd.read_csv(_z.open(_m), dtype=str)
        _out.append(f"{v}  [already loaded from {n!r}]: dict of GTFS tables (DataFrames of text): " + ", ".join(f"{{k}} ({{len(t)}} rows)" for k, t in {v}.items()))
        _out.append(f"  earliest_arrival({n!r}, from_stop, to_stop, depart='HH:MM:SS', date='YYYYMMDD', min_transfer=<seconds>) "
                    f"-> arrival + legs; stops by stop_id or stop_name; honours calendar/calendar_dates for the date and "
                    f"pickup_type/drop_off_type = 1")
except Exception as _e:
    _out.append(f"{n}: preload failed ({{type(_e).__name__}}: {{str(_e)[:120]}})")
'''


def csv_dialect_code(srcs: list[Source]) -> str:
    """X7: sniff every pack CSV; pd.read_csv on a pack CSV fills sep / decimal / encoding the caller left out; prints a
    note (with the exact call) only for files whose dialect is not plain comma / dot / utf-8."""
    cnt = {}
    for s in srcs:
        cnt[s.name] = cnt.get(s.name, 0) + 1
    items = [(s.id, s.name if cnt[s.name] == 1 else f"{s.id}/{s.name}") for s in srcs if s.ext in ("csv", "tsv")]
    return CSVD % {"names": repr(items)}


CSVD = r'''
import os as _os2
_DIAL = {}
for _sid, _n in %(names)s:
    try:
        _DIAL[_os2.path.realpath(_kit._path(_sid))] = (_n, csv_dialect(_sid))
    except Exception:
        pass
_read_csv0 = pd.read_csv
def _read_csv_dialect(p, *a, **k):
    if isinstance(p, (str, _os2.PathLike)) and not a:
        try:
            hit = _DIAL.get(_os2.path.realpath(str(p))) or _DIAL.get(_os2.path.realpath(_kit._path(str(p))))
        except Exception:
            hit = None
        if hit:
            d = hit[1]
            if "sep" not in k and "delimiter" not in k:
                k["sep"] = d["sep"]
            if "decimal" not in k and d["decimal"] != "." and k.get("dtype") not in (str, "str", object):
                k["decimal"] = d["decimal"]
            if "encoding" not in k and d["encoding"] != "utf-8":
                k["encoding"] = d["encoding"]
    return _read_csv0(p, *a, **k)
_read_csv_dialect.__doc__ = _read_csv0.__doc__
pd.read_csv = _read_csv_dialect
_o = []
for _p, (_n, _d) in _DIAL.items():
    if _d["odd"]:
        _kw = ", ".join(f"{k}={_d[k]!r}" for k in ("sep", "decimal", "encoding") if (k, _d[k]) not in (("sep", ","), ("decimal", "."), ("encoding", "utf-8")))
        _o.append(f"{_n}: separator {_d['sep']!r}, decimal separator {_d['decimal']!r}, encoding {_d['encoding']!r}. "
                  f"pd.read_csv({_n!r}) applies this automatically (= pd.read_csv({_n!r}, {_kw}))"
                  + ("; decimal-comma numbers such as '12,5' are then read as 12.5, not as text." if _d["decimal"] == "," else "."))
print("\n".join(_o)[:2000])
'''
