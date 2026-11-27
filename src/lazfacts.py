"""Point-cloud facts from the LAZ files a question cites (38 of 600 Test questions), without the model.

One pass per file, cached as JSON beside the file's id: the header (count, version, creation date, extrema, CRS and
its unit) and the point counts by classification, by withheld flag within each class, by return number, plus the
synthetic / key-point / overlap flags. Fact lines then answer counts, shares, the x/y rectangle and its density,
the header's creation date, and the records left after the exclusions the question states.
"""
import json
import os
import re

import numpy as np

import catalog
from common import COMPARE_Q, compare_line, fmt as _fmt
import tools

FT = 0.3048006096012192                           # US survey foot in metres
CACHE = catalog.ROOT / "data" / "cache" / "laz"
POINT_Q = re.compile(r"\bpoints?\b|\brecords?\b|\bclass(?:es|ification)?\b|\blabell?ed\b|\breturns?\b|\blaz\b|\blas\b|\bheader\b"
                     r"|\bz\b|\bdensity\b|\bflown\b|\bflight\b|\bwithheld\b|\bcoordinate system\b|\bvertical\b|\bextrema\b|\bpulse", re.I)


def _summary(sid):
    """{header..., classes: {code: n}, withheld_by_class: {code: n}, returns: {k: n}, flags: {...}} (cached)."""
    CACHE.mkdir(parents=True, exist_ok=True)
    f = CACHE / f"{sid}.json"
    if f.exists():
        old = json.loads(f.read_text())
        if "zrange_by_class" in old:              # caches from before the elevation and single-return counts are rebuilt
            return old
    import laspy
    out = {"classes": {}, "withheld_by_class": {}, "returns": {}, "flags": {}, "zrange_by_class": {}}
    with laspy.open(tools.path(sid)) as rd:
        h = rd.header
        crs = h.parse_crs()
        wkt = crs.to_wkt() if crs is not None else ""
        out.update(points=int(h.point_count), version=str(h.version), point_format=int(h.point_format.id),
                   creation_date=str(h.creation_date) if h.creation_date else None,
                   mins=[float(x) for x in h.mins], maxs=[float(x) for x in h.maxs],
                   crs=(crs.name if crs is not None else None),
                   unit="ft" if re.search(r"foot|feet|ftUS", wkt, re.I) else ("m" if wkt else None),
                   system_identifier=str(h.system_identifier).strip("\x00 "), generating_software=str(h.generating_software).strip("\x00 "))
        dims = set(h.point_format.dimension_names)
        for chunk in rd.chunk_iterator(2_000_000):
            cls = np.asarray(chunk.classification)
            for c, n in zip(*np.unique(cls, return_counts=True)):
                out["classes"][str(int(c))] = out["classes"].get(str(int(c)), 0) + int(n)
            if "withheld" in dims:
                w = np.asarray(chunk.withheld).astype(bool)
                for c, n in zip(*np.unique(cls[w], return_counts=True)):
                    out["withheld_by_class"][str(int(c))] = out["withheld_by_class"].get(str(int(c)), 0) + int(n)
            z = np.asarray(chunk.z)
            for c in np.unique(cls):
                zc = z[cls == c]; r = out["zrange_by_class"].setdefault(str(int(c)), [float(zc.min()), float(zc.max())])
                r[0], r[1] = min(r[0], float(zc.min())), max(r[1], float(zc.max()))
            rn = np.asarray(chunk.return_number)
            for c, n in zip(*np.unique(rn, return_counts=True)):
                out["returns"][str(int(c))] = out["returns"].get(str(int(c)), 0) + int(n)
            nr = np.asarray(chunk.number_of_returns)
            out["flags"]["last_returns"] = out["flags"].get("last_returns", 0) + int((rn == nr).sum())
            out["flags"]["single_returns"] = out["flags"].get("single_returns", 0) + int(((rn == 1) & (nr == 1)).sum())
            for flag in ("synthetic", "key_point", "withheld", "overlap"):
                if flag in dims:
                    out["flags"][flag] = out["flags"].get(flag, 0) + int(np.asarray(getattr(chunk, flag)).astype(bool).sum())
    f.write_text(json.dumps(out))
    return out


def _in_zone(sid, label, geom):
    """{points, classes, zpct} of the LAZ records whose x/y fall on or inside one polygon (cached per file and zone).
    zpct[class] holds the 0th..100th percentiles of Z (NumPy method="linear", the guide's rule)."""
    f = CACHE / f"{sid}__zone_{re.sub(r'[^A-Za-z0-9]+', '_', label)[:40]}.json"
    if f.exists():
        old = json.loads(f.read_text())
        if "zpct" in old:                          # caches from before the boundary rule and the Z percentiles are rebuilt
            return old
    import laspy
    import shapely
    shapely.prepare(geom)
    out = {"points": 0, "classes": {}, "zpct": {}}
    zs, cs = [], []
    with laspy.open(tools.path(sid)) as rd:
        for chunk in rd.chunk_iterator(2_000_000):
            x, y = np.asarray(chunk.x), np.asarray(chunk.y)
            inside = shapely.intersects_xy(geom, x, y)   # "for point selections include polygon boundaries" (Analysis.md)
            out["points"] += int(inside.sum())
            zs.append(np.asarray(chunk.z)[inside]); cs.append(np.asarray(chunk.classification)[inside])
    z, c = (np.concatenate(zs), np.concatenate(cs)) if zs else (np.zeros(0), np.zeros(0))
    for k, n in zip(*np.unique(c, return_counts=True)):
        out["classes"][str(int(k))] = int(n)
        out["zpct"][str(int(k))] = [float(v) for v in np.percentile(z[c == k], np.arange(101), method="linear")]
    if z.size:
        out["zpct"]["all"] = [float(v) for v in np.percentile(z, np.arange(101), method="linear")]
    f.write_text(json.dumps(out))
    return out


def zone_facts(question, sids, s, sid, name, dec):
    """Records inside each polygon the question names (ee3dff0a: 'within North quay, how many actual point records').
    A LAZ without a CRS is read in the polygons' own coordinates when they overlap its extent."""
    import raster
    out, per = [], []
    for label, geom, zsid in raster._zones(question, sids, None):
        x0, y0, x1, y1 = geom.bounds
        if x1 < s["mins"][0] or x0 > s["maxs"][0] or y1 < s["mins"][1] or y0 > s["maxs"][1]:
            continue
        z = _in_zone(sid, label, geom)
        n = z["points"]
        per.append((label, z))
        cls = sorted(((int(c), v) for c, v in z["classes"].items()), key=lambda t: -t[1])
        out.append((f"{name}: point records whose x/y fall inside {label} ({tools.name(zsid)}): {n:,}" + (
            "; by classification: " + "; ".join(f"class {c}: {v:,} ({100 * v / n:.{dec}f}%)" for c, v in cls) if n else "")
            + ("" if s.get("crs") else " (the LAZ records no CRS; read in the polygon file's coordinates, which overlap the tile)") + ".",
            sid, f"{name}, inside {label}", f"{n} records inside {label}"))
        pct = [p for p in raster._percentiles(question) if float(p).is_integer()]
        named = {int(x) for x in re.findall(r"(?:class(?:es|ification)?(?: codes?)?|labell?ed|code)[\s-]+(\d{1,3})\b", question.lower())}
        for c in (sorted(named) or ["all"]) if pct and re.search(r"\bz\b|elevation|point height", question, re.I) else []:
            zp = z["zpct"].get(str(c))
            if zp:                                 # "the 95th percentile of code-2 point Z" (53949fcf)
                out.append((f"{name}: point Z of " + (f"classification {c}" if c != "all" else "all") + f" records inside {label}: "
                            + "; ".join(f"{p:g}th percentile {zp[int(p)]:.4f}" for p in pct) + f" (point elevation Z, not height above ground; "
                            f"min {zp[0]:.4f}, max {zp[100]:.4f}).", sid, f"{name}, Z inside {label}", f"class {c} Z p{int(pct[0])} {zp[int(pct[0])]:.4f}"))
    named = sorted({int(x) for x in re.findall(r"(?:class(?:es|ification)?(?: codes?)?|labell?ed|code)[\s-]+(\d{1,3})\b", question.lower())})
    if COMPARE_Q.search(question) and len(per) >= 2:   # "which selects more code-9 point records? Give both counts": the 3B
        for c in named or ["all"]:                     # took another class's count and named the smaller zone (539eea94)
            zv = [(lb, z["classes"].get(str(c), 0) if c != "all" else z["points"]) for lb, z in per]
            what = f"classification {c} point records" if c != "all" else "point records"
            out.insert(0, (compare_line(f"{name} {what} inside each zone", zv, "", 0), sid, f"{name}, comparison of {len(zv)} zones",
                           "; ".join(f"{lb} {v}" for lb, v in zv)))
    return out


def _crs_parts(sid):
    """'; horizontal: NAD83(2011) / Washington North (ftUS), EPSG:6597, US survey foot; vertical: NAVD88 height (ftUS),
    EPSG:6360, US survey foot' for a compound CRS. One compound name ('A + B') was copied as one system when the question
    asked for the two kept apart (2f7e8409); a header read only."""
    import laspy
    try:
        with laspy.open(tools.path(sid)) as rd:
            crs = rd.header.parse_crs()
    except Exception:
        return ""
    if crs is None or not crs.is_compound:
        return ""
    parts = []
    for what, c in zip(("horizontal", "vertical"), crs.sub_crs_list):
        e = c.to_epsg()
        parts.append(f"{what}: {c.name}" + (f", EPSG:{e}" if e else "") + (f", {c.axis_info[0].unit_name}" if c.axis_info else ""))
    return "; " + "; ".join(parts) + " (two systems, no single EPSG code for both)"


def laz_facts(question, sids, dec=2):
    """-> [(fact line, sid, locator, quote)] for every cited LAZ file."""
    out = []
    q = question.lower()
    if not POINT_Q.search(question):             # a raster question beside a LAZ file: the header and class lines made
        return []                                # the 3B garble the raster figure (01711f46)
    for sid in sids:
        if not tools.name(sid).lower().endswith((".laz", ".las")):
            continue
        try:
            s = _summary(sid)
        except Exception:
            continue
        n, name = s["points"], tools.name(sid)
        k = FT if s.get("unit") == "ft" else 1.0
        dx, dy = (s["maxs"][0] - s["mins"][0]) * k, (s["maxs"][1] - s["mins"][1]) * k
        area = dx * dy
        unit = {"ft": "US survey feet", "m": "metres"}.get(s.get("unit"), "unstated units (no CRS in the header)")
        out.append((f"{name} header: {n:,} point records; LAS {s['version']} point format {s['point_format']}; header creation date "
                    f"{s['creation_date'] or 'blank'} (the file's creation, not necessarily the flight); x {s['mins'][0]:,.2f} to {s['maxs'][0]:,.2f}, "
                    f"y {s['mins'][1]:,.2f} to {s['maxs'][1]:,.2f}, z {s['mins'][2]:,.2f} to {s['maxs'][2]:,.2f} ({unit}"
                    + (f"; z = {s['mins'][2] * k:,.2f} to {s['maxs'][2] * k:,.2f} m" if k != 1.0 else "") + "); "   # e7c1c500
                    f"CRS {s.get('crs') or 'none recorded'}{_crs_parts(sid)}.", sid, f"{name}, header", f"points {n}, created {s['creation_date']}"))
        if re.search(r"rectangle|extent|extrema|bounding|density|per square", q):
            out.append((f"{name} x/y rectangle from the header extrema: {_fmt(dx)} m by {_fmt(dy)} m = {_fmt(area)} m2; "
                        f"{n:,} records / {_fmt(area)} m2 = {n / area:.{max(dec, 4)}f} records per m2 (a mean over the rectangle, "
                        f"not a uniform pulse density).", sid, f"{name}, header extrema", f"area {area:.2f} m2"))
        try:
            zl = zone_facts(question, sids, s, sid, name, dec)
        except Exception:
            zl = []
        hdr = next(i for i, t in enumerate(out) if t[1] == sid)
        out[hdr:hdr] = zl                         # the records inside the named zone before the header
        cls = {int(c): v for c, v in s["classes"].items()}
        parts = [f"class {c}: {v:,} ({100 * v / n:.{dec}f}%)" for c, v in sorted(cls.items(), key=lambda t: -t[1])]
        out.append((f"{name} records by classification code: " + "; ".join(parts) + ".", sid, f"{name}, classification", "; ".join(parts)[:120]))
        named = {int(x) for x in re.findall(r"(?:class(?:es|ification)?(?: codes?)?|labell?ed|code)[\s-]+(\d{1,3})\b", q)}   # "class-2" (8d950ba0)
        named |= {int(x) for m in re.finditer(r"class(?:es)?\s+((?:\d{1,3}\s*(?:,|or|and)\s*)+\d{1,3})", q) for x in re.findall(r"\d+", m.group(1))}
        for c in sorted(named):
            v = cls.get(c, 0)
            wh = int(s["withheld_by_class"].get(str(c), 0))
            zr = s["zrange_by_class"].get(str(c))
            el = (f"; their elevations z {zr[0]:,.{dec}f} to {zr[1]:,.{dec}f} ({unit})" if zr and v else "")   # 8d950ba0
            if el and k != 1.0:
                el += f" = {zr[0] * k:,.{dec}f} to {zr[1] * k:,.{dec}f} metres"
            out.append((f"{name}: records with classification {c}: {v:,} ({100 * v / n:.{dec}f}% of {n:,}); of them withheld: {wh:,}{el}.",
                        sid, f"{name}, classification {c}", f"class {c}: {v}"))
        fl = s["flags"]
        rn = {int(c): v for c, v in s["returns"].items()}
        if re.search(r"return|withheld|synthetic|key.?point|overlap|flag", q):
            out.append((f"{name}: first returns (return number 1): {rn.get(1, 0):,} ({100 * rn.get(1, 0) / n:.{dec}f}%); last returns: "
                        f"{fl.get('last_returns', 0):,}; withheld: {fl.get('withheld', 0):,}; synthetic: {fl.get('synthetic', 0):,}; key point: "
                        f"{fl.get('key_point', 0):,}" + (f"; overlap: {fl['overlap']:,}" if "overlap" in fl else "") + "; single-return records "
                        f"(both first and last): {fl.get('single_returns', 0):,}, so first or last returns, each record once: {rn.get(1, 0):,} + "
                        f"{fl.get('last_returns', 0):,} − {fl.get('single_returns', 0):,} = {rn.get(1, 0) + fl.get('last_returns', 0) - fl.get('single_returns', 0):,}"
                        f" (adding the two totals counts the single returns twice).",   # 917d20c9
                        sid, f"{name}, flags", f"first returns {rn.get(1, 0)}"))
        if re.search(r"exclud|remov|drop|eligible|withheld", q) and (named or "withheld" in q):
            ex = sum(cls.get(c, 0) for c in named)
            wh_other = fl.get("withheld", 0) - sum(int(s["withheld_by_class"].get(str(c), 0)) for c in named) if "withheld" in q else 0
            gone = ex + wh_other
            both = fl.get("withheld", 0) - wh_other       # withheld records that are also in the excluded classes
            out.append((f"{name}: excluding " + ("withheld records and " if "withheld" in q else "") + f"classes {', '.join(map(str, sorted(named)))}"
                        f" removes {gone:,} records and leaves {n - gone:,} of {n:,}" + (f"; adding the withheld count {fl.get('withheld', 0):,} and the "
                        f"class counts {ex:,} gives {fl.get('withheld', 0) + ex:,}, " + (f"which counts the {both:,} withheld records of those classes twice" if both
                        else "the same, since no withheld record is in those classes")
                        if "withheld" in q else "") + ".", sid, f"{name}, exclusion", f"left {n - gone}"))   # 69df102e
            start = next(i for i, t in enumerate(out) if t[1] == sid)   # ninth of nine, the 3B wrote its own sums (69df102e)
            out.insert(start, out.pop())
    return out
