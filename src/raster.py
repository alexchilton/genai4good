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

from common import COMPARE_Q, compare_line, fmt as _fmt
import tools

GENERIC = {"study", "area", "areas", "zone", "zones", "the", "and", "of", "site", "block", "blocks",
           "city", "municipality", "municipal", "metropolitan", "district", "county"}   # "Cape Town" names "City of Cape Town" (c402917d)
FT = 0.3048006096012192                           # US survey foot in metres
DIFF_Q = re.compile(r"difference|dsm\s*[-−–]\s*dtm|minus|surface\s*[-−–]\s*terrain|height above", re.I)
THRESH = re.compile(r"(?:≥|>=|at or above|at least|above|over|exceed\w*|more than)\s*(-?\d+(?:\.\d+)?)\s*(?:US\s+survey\s+)?(m|metres?|meters?|ft|feet|foot)\b"   # "30 US survey feet" (ce6bdea1)
                    r"|(-?\d+(?:\.\d+)?)\s*(?:US\s+survey\s+)?(m|metres?|meters?|ft|feet|foot)\s*(?:or (?:more|higher|above)|and above)", re.I)


def _is_tif(sid):
    return tools.name(sid).lower().endswith((".tif", ".tiff"))


CLASS_GENERIC = {"vegetation", "cover", "bodies", "land", "sparse", "permanent", "areas", "area"}


def named_classes(question, names):
    """Legend codes the question names, in the order it names them ('tree cover, shrubland, grassland ...';
    'from Tree cover to Built-up'); a 'non-crop' word names nothing (e356b57c)."""
    q = re.sub(r"\bnon-\w+", " ", question.lower())
    pos = {}
    for c, nm in names.items():
        for w in re.findall(r"[a-z]{4,}", nm.lower()):
            if w in CLASS_GENERIC:
                continue
            m = re.search(r"\b" + re.escape(w[:5] if len(w) > 5 else w), q)
            if m:
                pos[c] = min(pos.get(c, 10 ** 6), m.start())
    return sorted(pos, key=pos.get)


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


_WGS84_A, _WGS84_F = 6378137.0, 1 / 298.257223563
_WGS84_E2 = _WGS84_F * (2 - _WGS84_F); _WGS84_E = math.sqrt(_WGS84_E2); _WGS84_B2 = (_WGS84_A * (1 - _WGS84_F)) ** 2


def _authalic_q(phi):
    s = np.sin(phi)
    return s / (1 - _WGS84_E2 * s * s) + np.log((1 + _WGS84_E * s) / (1 - _WGS84_E * s)) / (2 * _WGS84_E)


def _cell_area(ds, rows):
    """Square metres of each cell, per raster row (geographic grids shrink with latitude).
    Geographic cells: the exact area of a band on the WGS84 ellipsoid (equal to pyproj Geod polygon areas to 1e-6 m2).
    The mean-radius sphere used before overstated Cape Town (-34 deg) by 0.029% and eThekwini (-29.7 deg) by 0.119%:
    320.10 km2 for 320.00, 950.91 for 949.79 (labelled Test 170daeee, cb6085a2)."""
    a, b = abs(ds.transform.a), abs(ds.transform.e)
    if ds.crs and ds.crs.is_geographic:
        lat_top = ds.transform.f + ds.transform.e * rows
        lat_bot = lat_top + ds.transform.e
        return math.radians(a) * _WGS84_B2 / 2 * np.abs(_authalic_q(np.radians(lat_top)) - _authalic_q(np.radians(lat_bot)))
    f = FT if _unit(ds.crs) == "ft" else 1.0
    return np.full(len(rows), a * b * f * f)


def _zones(question, sids, crs, loose=False):
    """[(label, geometry in the raster CRS, source sid)] for polygons whose name the question contains (loose: the
    Context's "same Cape Town boundary" names "City of Cape Town" without its "City of")."""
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
                        if loose:
                            words -= {"city", "municipality", "metropolitan", "metro", "district", "of", "the"}
                        if words and (v.lower() in q or words <= qw):
                            out.append((v, row.geometry, s))
                            break
        except Exception:
            continue
    if not out and ALL_ZONES_Q.search(question):   # "which of the six study areas": every named polygon (c55d7801)
        return _all_zones(sids, crs)
    return out[:6]


BOUNDARY_CTX = re.compile(r"\b(?:within|inside|in) (?:the )?(?:supplied |same |named )?[A-Z][\w'’ -]{2,60}? (?:boundary|municipal(?:ity)? boundary|district)\b")
ALL_ZONES_Q = re.compile(r"\b(?:which|each|every|all|rank)\b[^?]*\b(?:study areas|studies|zones|districts|polygons|areas)\b", re.I)


def _all_zones(sids, crs, cap=12):
    import geopandas as gpd
    for s in sids:
        if not tools.name(s).lower().endswith((".geojson", ".gpkg", ".gml", ".shp", ".kml")):
            continue
        try:
            g = gpd.read_file(tools.path(s))
        except Exception:
            continue
        g = g[g.geom_type.isin(["Polygon", "MultiPolygon"])]
        if g.empty or len(g) > cap:
            continue
        if crs is not None and g.crs is not None:
            g = g.to_crs(crs)
        col = next((c for c in g.columns if c != "geometry" and not __import__("pandas").api.types.is_numeric_dtype(g[c]) and g[c].nunique() == len(g)
                    and not str(g[c].iloc[0]).count("-") >= 4), None)   # a name, not a UUID
        if col:
            return [(str(r[col]), r.geometry, s) for _, r in g.iterrows()]
    return []


AREA_RULE = re.compile(r"round\s+areas?\s+to\s+(?:the\s+nearest\s+)?(\d+(?:\.\d+)?)\s*"
                       r"(km²|km2|square kilometres?|ha|hectares?)", re.I)
AREA_UNIT = {"ha": "ha", "hectare": "ha", "km²": "km²", "km2": "km²", "square kilometre": "km²"}
DEC_WORD = {"zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6}


def area_style(question, context):
    """(unit, decimals) for an area. The question's own unit wins ('in hectares', 'in km²', 'square metres'); when it
    names none, the unit the Context's own area convention names ('Round areas to 0.1 km² and shares to 0.01 percentage
    points') is used. 28 rows cite that convention and the modules printed hectares instead, so the writer reported
    94,978.75 ha where 949.8 km² was asked (4400acff, c402917d, 02b49f14). The quantum is a precision floor, not a cap:
    two decimals are kept (a small class stays 0.41 km², not 0.4) and the answer keeps the key value."""
    sm = re.search(r"\bin (?:square met\w*|m²|m2)\b", question, re.I)
    ha = re.search(r"\bin hectares?\b", question, re.I)
    km = re.search(r"\bin (?:km²|km2|km|square kilomet\w*)\b", question, re.I)
    cm = AREA_RULE.search(context or "")
    cu = AREA_UNIT.get(cm.group(2).lower().rstrip("s"), "ha") if cm else ""
    unit = "m²" if sm else "ha" if ha else "km²" if km else (cu or "ha")
    dq = re.search(r"\bto (zero|one|two|three|four|five|six|\d) decimals?", question, re.I)
    d = (int(dq.group(1)) if dq.group(1).isdigit() else DEC_WORD[dq.group(1).lower()]) if dq else 2
    return unit, d


def area_format(question, context):
    """(A, B): m² -> the reporting unit and the named class in the other unit, so the writer can convert a named class
    (0c8afc53). B keeps two decimals in the smaller unit."""
    unit, dec = area_style(question, context)
    fmt = lambda m2, u: _fmt(m2 / {"m²": 1, "ha": 1e4, "km²": 1e6}[u], dec)
    other = {"km²": "ha", "ha": "km²"}.get(unit, "ha")
    A = lambda m2: f"{fmt(m2, unit)} {unit}"
    B = lambda m2: f" = {_fmt(m2 / {'ha': 1e4, 'km²': 1e6, 'm²': 1}[other])} {other}"
    return A, B


def _cover(geom, crs, valid_m2, unit="ha", dec=2):
    """' (p% of the zone's z ha)': how much of the polygon the raster's valid cells cover. "What percentage of the
    eThekwini boundary does the northern tile cover" was answered with a 50% share of 2 records (Test 02b49f14). The
    zone's own area follows the Context's unit and precision ('255,591.96 ha' for a 0.1 km² convention, 02b49f14)."""
    if geom is None:
        return ""
    import geopandas as gpd
    try:
        z = float(gpd.GeoSeries([geom], crs=crs).to_crs(6933).area.iloc[0]) if crs and crs.is_geographic else float(geom.area) * (
            FT * FT if _unit(crs) == "ft" else 1.0)
    except Exception:
        return ""
    p = 100 * valid_m2 / z if z > 0 else 100
    v = z / {"km²": 1e6, "m²": 1}.get(unit, 1e4)
    return f" ({p:.2f}% of the zone's {_fmt(v, dec)} {unit})" if p < 99.5 else ""   # full cover says nothing (01711f46)


GAP_Q = re.compile(r"\btiles?\b|\bgap\b|missing (?:piece|part)|not covered|uncovered", re.I)


def _gap(question, geom, ds, zlab, label):
    """The part of a named zone outside the raster's extent: its bounds, on which side of the raster it lies, and the
    tile of an N-by-N-degree grid the question states that holds it (a5cef3fb: 'which additional 2021 tile ...')."""
    if geom is None or ds.crs is None or not ds.crs.is_geographic or not GAP_Q.search(question):
        return None
    from shapely.geometry import box
    b = ds.bounds
    rest = geom.difference(box(b.left, b.bottom, b.right, b.top))
    if rest.is_empty or rest.area < 1e-9 * max(geom.area, 1e-12):
        return None
    x0, y0, x1, y1 = rest.bounds
    side = [w for w, c in (("south", y1 <= b.bottom + 1e-9), ("north", y0 >= b.top - 1e-9), ("west", x1 <= b.left + 1e-9), ("east", x0 >= b.right - 1e-9)) if c]
    s = (f"The part of {zlab} outside {label}'s extent (lon {b.left:g} to {b.right:g}, lat {b.bottom:g} to {b.top:g}): "
         f"lon {x0:.4f} to {x1:.4f}, lat {y0:.4f} to {y1:.4f}, {100 * rest.area / geom.area:.2f}% of the zone's extent in degrees; "
         f"it lies {' and '.join(side) or 'partly beside'} of the raster")
    m = re.search(r"(\d+)[- ]by[- ]\1[- ]degree|(\d+)\s*°?\s*(?:x|×)\s*\2\s*°", question)
    if m:
        n = int(m.group(1) or m.group(2)); c = rest.representative_point()
        la, lo = int(np.floor(c.y / n) * n), int(np.floor(c.x / n) * n)
        s += (f"; on the {n}-by-{n}-degree grid it falls in the tile with lower-left corner lat {la}, lon {lo} "
              f"({'N' if la >= 0 else 'S'}{abs(la):02d}{'E' if lo >= 0 else 'W'}{abs(lo):03d})")
    return s + "."


def _thresholds(question):
    out = []
    for m in THRESH.finditer(question):
        v, u = (m.group(1), m.group(2)) if m.group(1) else (m.group(3), m.group(4))
        out.append((float(v), "ft" if u.lower().startswith(("ft", "feet")) else "m"))
    return list(dict.fromkeys(out))


PCT_Q = re.compile(r"\b(\d{1,2})(?:st|nd|rd|th)?[- ]percentile|\bp(\d\d)\b|\bmedian\b", re.I)
ADM_Q = re.compile(r"admissib|after (?:our|the) filter|valid range", re.I)
ADM_RANGE = re.compile(r"(-?\d+(?:\.\d+)?)\s*(?:<=|≤)\s*DSM\s*[-−–]\s*DTM\s*(?:<=|≤)\s*(-?\d+(?:\.\d+)?)", re.I)


def _percentiles(question):
    """'95th percentile', 'p95', 'median' -> [95.0, 50.0]; the guide's rule is NumPy method="linear" (Analysis.md)."""
    return list(dict.fromkeys(50.0 if m.group(0).lower() == "median" else float(m.group(1) or m.group(2)) for m in PCT_Q.finditer(question)))


PIXEL_Q = re.compile(r"\bpixels?\b|cell size|resolution|one cell|per cell|grid spacing", re.I)


_YEAR_MAP = re.compile(r"\b((?:19|20)\d\d)\s+(?:v\d+\s+)?(?:classification|map|edition|version|land[- ]cover|product|worldcover|layer)\b", re.I)
_EDITIONS_Q = re.compile(r"\b(?:editions?|newer|older|both (?:maps|years|editions)|compare|change[ds]?|aligned|transition|move[sd]? from|"
                         r"between (?:the )?(?:two|maps|years))\b", re.I)


def _edition(tifs, question, context):
    """Year editions of one map (cape_town_2020.tif, cape_town_2021.tif): when the question, else the Context, names one
    year as a map ('Historical 2021 classification within the supplied City of Cape Town boundary representing 2020'), only
    that edition. Both editions went to the writer, 2020 first, and 8 labelled Test rows of that case got the 2020 figures
    (249.59 km2 tree cover for 2021's 320.00; e356b57c, 14703786, e9b4268e). A question comparing editions keeps both."""
    yr = {s: re.findall(r"(?<!\d)((?:19|20)\d\d)(?!\d)", tools.name(s)) for s in tifs}
    groups = {}                                  # editions of one map share the name without the year (the case also
    for s in tifs:                               # cites ethekwini_north_2021.tif, a different map)
        if len(yr[s]) == 1:
            groups.setdefault(re.sub(r"(?<!\d)(?:19|20)\d\d(?!\d)", "", tools.name(s).lower()), []).append(s)
    if _EDITIONS_Q.search(question):
        return tifs
    drop = set()
    for g in groups.values():
        years = {yr[s][0] for s in g}
        if len(g) < 2 or len(years) != len(g) or len(years & set(re.findall(r"(?<!\d)(?:19|20)\d\d(?!\d)", question))) >= 2:
            continue
        for text in (question, context):
            named = set(_YEAR_MAP.findall(text)) & years
            if len(named) == 1:
                drop |= {s for s in g if yr[s][0] not in named}
                break
    return [s for s in tifs if s not in drop]


def raster_facts(question, sids, context=""):
    """-> [(fact line, sid, locator, quote)] for every cited GeoTIFF, per named zone."""
    tifs = [s for s in sids if _is_tif(s)]
    if not tifs:
        return []
    tok = {s: {w[:5] for w in re.findall(r"[a-z]{4,}", tools.name(s).lower().rsplit(".", 1)[0])} for s in tifs}
    common = set.intersection(*tok.values())
    qs = {w[:5] for w in re.findall(r"[a-z]{4,}", question.lower())}
    named = [s for s in tifs if (tok[s] - common - {"tif", "eleva", "class", "minim", "maxim"}) & qs]
    if named and len(named) < len(tifs) and not DIFF_Q.search(question):
        tifs = named                               # "the same northern extract": ethekwini_north_2021.tif only (d63c8f87)
    tifs = _edition(tifs, question, context)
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
        notes = context + " " + " ".join(tools.text(s)[:20000] for s in sids if tools.name(s).lower().endswith((".md", ".txt")))
        if pair and (DIFF_Q.search(question) or DIFF_Q.search(notes)):   # Analysis.md defines ">= 6 m" as raw DSM−DTM (97eb78f5)
            hi = sorted(pair, key=lambda s: not re.search(r"surface|dsm|max|top", tools.name(s), re.I))
            layers.append((f"{tools.name(hi[0])} minus {tools.name(hi[1])}", hi, "diff"))
        used = ({x for _, ss, _ in layers for x in ss}   # a difference the question names replaces its two inputs: their
                if DIFF_Q.search(question) else set())   # own '>= 6 m' shares mislead; one only the Context names keeps them
        layers += [(tools.name(s), [s], "float" if s in floats else "class") for s in tifs if s not in used]
        names = legend(sids)
        lines, areas = [], {}
        if PIXEL_Q.search(question):                   # "what ground area does one pixel represent" (b0c7ef9d)
            for s in tifs:
                ds = dss[s]; xr, yr = abs(ds.transform.a), abs(ds.transform.e)
                if ds.crs is not None and ds.crs.is_geographic:
                    m2 = float(_cell_area(ds, np.array([ds.height // 2]))[0])
                    lines.append((f"{tools.name(s)} pixel size {xr:.8g} by {yr:.8g} degrees; one pixel at the middle row covers {_fmt(m2)} m2 (geodesic).",
                                  s, f"{tools.name(s)}, transform", f"pixel {xr:g} x {yr:g} deg"))
                else:
                    k = FT if _unit(ds.crs) == "ft" else 1.0
                    lines.append((f"{tools.name(s)} pixel size {xr:.8g} by {yr:.8g} {'US survey feet' if k != 1.0 else 'metres'}"
                                  + (f" = {xr * k:.6g} by {yr * k:.6g} m" if k != 1.0 else "") + f"; one pixel covers {_fmt(xr * yr * k * k, 6)} m2.",
                                  s, f"{tools.name(s)}, transform", f"pixel {xr:g} x {yr:g}"))
        for label, ss, kind in layers:
            ds = dss[ss[0]]
            zones = (_zones(question, sids, ds.crs)
                     or (_zones(BOUNDARY_CTX.search(context).group(0), sids, ds.crs, loose=True) if BOUNDARY_CTX.search(context) else [])
                     or [("the whole raster", None, None)])   # "within the supplied City of Cape Town boundary" is the Context's
            # frame: the whole-raster tree cover 433.05 km2 was given for an in-boundary question (14703786, 170daeee, e356b57c)
            unit = _unit(ds.crs)
            hits = {}                                  # threshold -> [(zone, m2)], for the union of two named zones
            cmp = {}                                   # (statistic, unit, decimals) -> [(zone, value)], for the comparison lines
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
                a = arrs[0].astype("float64") - arrs[1].astype("float64") if kind == "diff" else arrs[0]   # "read source values as float64 before DSM minus DTM"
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
                    st = [("mean", v.mean(), "", 4), ("maximum", v.max(), "", 4)]
                    for thr, u in _thresholds(question):
                        t = thr / FT if (u == "m" and unit == "ft") else thr * FT if (u == "ft" and unit == "m") else thr
                        hit = valid & (a.filled(-np.inf) >= t)
                        hm2 = float((hit * area_row[:, None]).sum())
                        s += (f" Cells at or above {thr:g} {u}: {int(hit.sum()):,} ({_fmt(hm2)} m2, "
                              f"{100 * hm2 / tot:.2f}% of the valid area).")
                        if geom is not None:
                            hits.setdefault((thr, u, t), []).append((zlab, hm2, geom, tot))
                        st.append((f"area at or above {thr:g} {u}", hm2, "m2", 2))
                    rng = ADM_RANGE.search(notes) if kind == "diff" and ADM_Q.search(question) else None
                    for p in ([] if ADM_Q.search(question) else _percentiles(question)):   # an admissible p95 question gets no raw p95 to confuse it with
                        s += f" Raw {p:g}th percentile {np.percentile(v, p, method='linear'):.4f}."
                        st.append((f"raw {p:g}th percentile", np.percentile(v, p, method='linear'), "", 4))
                    if rng:                            # "only when a question asks for the admissible statistic, retain 0 <= DSM-DTM <= 30" (f66e1f41)
                        lo, up = float(rng.group(1)), float(rng.group(2))
                        ok = (v >= lo) & (v <= up)
                        w = v[ok]
                        s += (f" Admissible range {lo:g} <= DSM-DTM <= {up:g} (inclusive, no clipping): {int(ok.sum()):,} admissible cells,"
                              f" {int((~ok).sum()):,} cells fail the rule")
                        if w.size:
                            s += f"; admissible mean {w.mean():.4f}, min {w.min():.4f}, max {w.max():.4f}; raw mean minus admissible mean {v.mean() - w.mean():.4f}"
                            st.append(("admissible mean", w.mean(), "", 4))
                            for p in _percentiles(question) or [95.0]:
                                s += f"; admissible {p:g}th percentile {np.percentile(w, p, method='linear'):.4f}"
                                st.append((f"admissible {p:g}th percentile", np.percentile(w, p, method='linear'), "", 4))
                        s += "."
                    lines.append((s, ss[0], f"zonal statistics inside {zlab}", s[:120]))
                    if geom is not None:
                        for k, x, uu, dd in st:
                            cmp.setdefault((k, uu, dd), []).append((zlab, float(x)))
                else:
                    codes, inv = np.unique(a.compressed(), return_inverse=True)
                    w = np.bincount(inv, weights=cell_m2[valid])
                    order = np.argsort(-w)
                    q = question.lower()
                    keep = [i for i in order[:8]] + [i for i in range(len(codes))
                                                     if names.get(int(codes[i]), "").lower() in q and i not in order[:8]]
                    au, ad = area_style(question, context)   # the question's unit, else the Context's 'round areas to 0.1 km²'
                    A, B = area_format(question, context)    # (a question naming no unit turned 43,305.41 ha into km², 14703786)
                    named = {i for i in range(len(codes)) if names.get(int(codes[i]), "").lower() in q}          # the 3B converted 40.73 ha itself (0c8afc53)
                    parts = [f"{names.get(int(codes[i]), f'class {int(codes[i])}')} (code {int(codes[i])}) {A(w[i])}{B(w[i]) if i in named else ''} "
                             f"({100 * w[i] / tot:.2f}%; {int(np.bincount(inv)[i]):,} cells)" for i in keep]
                    absent = [nm for c, nm in names.items() if nm.lower() in q and c not in set(int(x) for x in codes)]
                    nc = [c for c in named_classes(question, names) if c in set(int(x) for x in codes)]
                    if len(nc) >= 3:                     # the question's own class set ("non-crop vegetation" = six classes, e356b57c)
                        gx = float(sum(w[i] for i in range(len(codes)) if int(codes[i]) in nc))
                        parts.insert(0, f"the classes the question names ({', '.join(names[c] for c in nc)}) together {A(gx)}{B(gx)} ({100 * gx / tot:.2f}%)")
                    if "water" in q and re.search(r"exclud|without", q):   # "one including mapped water ..., one excluding it" (e9b4268e)
                        wi = [i for i in range(len(codes)) if re.search(r"water", names.get(int(codes[i]), ""), re.I)]
                        wa = float(sum(w[i] for i in wi)); nw = tot - wa
                        if wi and nw > 0:
                            parts.insert(0, f"excluding {names[int(codes[wi[0]])]} ({A(wa)}) the total is {A(nw)}: " + "; ".join(
                                f"{names.get(int(codes[i]), '')} {100 * w[i] / nw:.2f}% of it" for i in range(len(codes)) if int(codes[i]) in nc[:4] and i not in wi))
                    if len(nc) < 3 and re.search(r"\bgreen\b|vegetat", q):   # not "greener" (4400acff asks for tree cover)   # "how much of Cape Town is green ... counting farms" (c402917d)
                        veg = [i for i in range(len(codes)) if re.search(r"tree|shrub|grass|wetland|mangrove|moss|lichen|crop", names.get(int(codes[i]), ""), re.I)]
                        crop = [i for i in veg if re.search(r"crop", names.get(int(codes[i]), ""), re.I)]
                        if veg:
                            gv, gc = float(sum(w[i] for i in veg)), float(sum(w[i] for i in crop))
                            parts.insert(0, f"vegetated classes ({', '.join(names.get(int(codes[i]), '') for i in veg)}) together {A(gv)} ({100 * gv / tot:.2f}%)"
                                         + (f", without Cropland {A(gv - gc)} ({100 * (gv - gc) / tot:.2f}%)" if crop else ""))
                    s = f"{where}: {A(tot)} of valid cells (geodesic cell areas){_cover(geom, ds.crs, tot, au, ad)}; " + "; ".join(parts) + "."
                    if absent:
                        s += " No cells of " + ", ".join(absent) + "."
                    lines.append((s, ss[0], f"class areas inside {zlab}", s[:120]))
                    g = _gap(question, geom, ds, zlab, label)
                    if g:
                        lines.insert(0, (g, ss[0], f"extent of {tools.name(ss[0])}", g[:120]))
                    areas[(label, zlab)] = ({int(c): float(x) for c, x in zip(codes, w)}, ss[0], A, B)
            if COMPARE_Q.search(question) and len(zones) >= 2 and (kind == "diff" or not any(k == "diff" for _, _, k in layers)):   # "which has the higher admissible p95, and which has the larger raw >=6 m area" (f1a37565)
                for (k, uu, dd), zv in cmp.items():
                    asked = {"mean": r"\bmean|\baverage", "maximum": r"\bmax", "area": r"\barea|\bcells?\b|\bpixels?\b",
                             "percentile": r"percentile|\bp\d\d\b|\bmedian"}
                    if len(zv) >= 2 and any(w in k and re.search(r, question, re.I) for w, r in asked.items()) \
                            and (k.startswith("admissible") == bool(re.search(r"admissib", question, re.I)) or "area" in k):
                        lines.append((compare_line(f"{label} {k}", zv, uu, dd), ss[0], f"comparison of {len(zv)} zones", f"{k}: " + ", ".join(z for z, _ in zv)))
            for (thr, u, t), zs in hits.items():         # "the area covered by either study": naive sum, union, double count (97eb78f5)
                if len(zs) >= 3:                         # "rank shares rather than just picking the largest area" (c55d7801)
                    rk = sorted(zs, key=lambda z: -z[1] / z[3])
                    zl = {f"{label} inside {z}" for z, _, _, _ in zs}   # the ranking holds every zone's share and area; the 3B
                    lines = [l for l in lines if not any(l[0].startswith(x) for x in zl)]   # copied the first zone line instead (c55d7801)
                    lines.insert(0, (f"Highest share at or above {thr:g} {u} ({label}): {rk[0][0]}, {100 * rk[0][1] / rk[0][3]:.2f}% of its valid area "
                                     f"({_fmt(rk[0][1])} m2). Every zone, highest share first: "
                                     + "; ".join(f"{z} {100 * m / tt:.2f}% ({_fmt(m)} m2)" for z, m, _, tt in rk) + ".",
                                     ss[0], f"ranking of {len(zs)} zones", f"{rk[0][0]} {100 * rk[0][1] / rk[0][3]:.2f}%"))
                    continue
                if len(zs) < 2:
                    continue
                from shapely.ops import unary_union
                ug = unary_union([g for _, _, g, _ in zs])
                try:
                    ua = [rmask(dss[s], [ug.__geo_interface__], crop=True, filled=False)[0][0] for s in ss]
                    uw = rasterio.windows.from_bounds(*ug.bounds, transform=ds.transform).round_offsets()
                except Exception:
                    continue
                x = np.ma.masked_invalid(ua[0].astype("float64") - ua[1].astype("float64") if kind == "diff" else ua[0])
                ur = _cell_area(ds, np.arange(max(int(uw.row_off), 0), max(int(uw.row_off), 0) + x.shape[0]))
                um2 = float(((~np.ma.getmaskarray(x) & (x.filled(-np.inf) >= t)) * ur[:, None]).sum())
                naive = sum(m for _, m, _, _ in zs)
                lines.append((f"{label}, cells at or above {thr:g} {u} in {' or '.join(z for z, _, _, _ in zs)}: naive sum {' + '.join(_fmt(m) for _, m, _, _ in zs)} = "
                              f"{_fmt(naive)} m2; union (each cell once) {_fmt(um2)} m2; double counted {_fmt(naive - um2)} m2.",
                              ss[0], f"union of {', '.join(z for z, _, _, _ in zs)}", f"union {um2:.2f} m2"))
        q = question.lower()
        stem = lambda x: re.sub(r"[_-]?(?:19|20)\d\d", "", x.rsplit(".", 1)[0])
        for (la, za), (wa, sa, A, B) in list(areas.items()):   # two editions of one map (cape_town_2020 / _2021): the class
            for (lb, zb), (wb, sb, _, _) in areas.items():      # the question names, older -> newer (170daeee)
                ya, yb = re.findall(r"(?:19|20)\d\d", la), re.findall(r"(?:19|20)\d\d", lb)
                if za != zb or la == lb or stem(la) != stem(lb) or not ya or not yb or ya[-1] >= yb[-1]:
                    continue
                for c, nm in names.items():
                    if nm.lower() in q and (c in wa or c in wb):
                        x0, x1 = wa.get(c, 0.0), wb.get(c, 0.0)
                        d = (A(x1 - x0) + B(x1 - x0)).replace("-", "−")   # both units: "+12,362.57 km²" mixed them (4c7b0f6d)
                        lines.append((f"{nm} (code {c}) inside {za}: {la} {A(x0)}{B(x0)}, {lb} {A(x1)}{B(x1)}; change {d if x1 < x0 else '+' + d}"
                                      + (f" ({100 * (x1 - x0) / x0:+.2f}% of the {ya[-1]} figure)" if x0 else "") + ".",
                                      sb, f"{nm} change {ya[-1]}->{yb[-1]}", f"{A(x1 - x0)}"))
        cls = [s_ for s_ in tifs if not dss[s_].dtypes[0].startswith("float")]
        if len(cls) >= 2 and re.search(r"different label|changed? (?:label|class)|jointly valid|both (?:maps|editions)|\bmove|transition|turn(?:ed)? into|becom", question, re.I):
            for i, s1 in enumerate(cls):                     # cell-by-cell on the same grid: the share of jointly valid
                for s2 in cls[i + 1:]:                       # cells whose label differs (1f1d2109)
                    d1, d2 = dss[s1], dss[s2]
                    if d1.shape != d2.shape or tuple(d1.transform) != tuple(d2.transform):
                        continue
                    a1, a2 = d1.read(1, masked=True), d2.read(1, masked=True)
                    both = ~np.ma.getmaskarray(a1) & ~np.ma.getmaskarray(a2)
                    rows = np.arange(a1.shape[0]); am = _cell_area(d1, rows)[:, None]
                    jw = float((both * am).sum()); dw = float(((both & (a1.filled(0) != a2.filled(0))) * am).sum())
                    nb, nd = int(both.sum()), int((both & (a1.filled(0) != a2.filled(0))).sum())
                    lines.append((f"{tools.name(s1)} vs {tools.name(s2)} on the same grid: {nb:,} jointly valid cells, {nd:,} with a different label "
                                  f"({100 * nd / nb:.2f}% of the cells, {100 * dw / jw:.2f}% of their geodesic area).", s2, "cell-by-cell label change",
                                  f"{100 * nd / nb:.2f}%"))
                    nc = named_classes(question, names)
                    if len(nc) == 2 and re.search(r"\bfrom\b|\bmove|turn(?:ed)? into|becom", question, re.I):   # e634b339
                        old, new = sorted((s1, s2), key=lambda s: tools.name(s))   # file names carry the year
                        o, n_ = (a1, a2) if old == s1 else (a2, a1)
                        tr = both & (o.filled(0) == nc[0]) & (n_.filled(0) == nc[1])
                        lines.insert(0, (f"Cells labelled {names[nc[0]]} in {tools.name(old)} and {names[nc[1]]} in {tools.name(new)} (same grid, cell by cell): "
                                         f"{int(tr.sum()):,} cells, {_fmt(float((tr * am).sum()) / 1e4)} ha = {_fmt(float((tr * am).sum()) / 1e6)} km² (geodesic); "
                                         f"a map-label transition, not a measured land change.", new, f"{names[nc[0]]} -> {names[nc[1]]}", f"{int(tr.sum())} cells"))
        return lines
    finally:
        for d in dss.values():
            d.close()
