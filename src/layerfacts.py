"""Facts across vector layers that hold the same kind of records (32 of 600 Test questions cite two tree layers, each
in three formats), without the model.

The planner reads one table, so "combining both layers" and "within each layer" questions got one layer's numbers.
Here: one table per layer (alternate formats of the same file stem hold the same records, so the first readable one
stands for the stem), then per-layer and pooled shares of a value the question names, distinct counts of columns the
question names, point counts within a radius of a named record, and the overlap of two named records' circles.
"""
import math
import re

import numpy as np
import pandas as pd

import tools

VECTOR = (".gpkg", ".geojson", ".gml")


def layers(sids):
    """{stem: GeoDataFrame}: one per file stem, in a projected CRS, only when two or more stems share most columns."""
    got = {}
    for ext in VECTOR:                            # gpkg first: typed columns and a declared CRS
        for sid in sids:
            n = tools.name(sid)
            stem = n.rsplit(".", 1)[0]
            if not n.lower().endswith(ext) or stem in got:
                continue
            try:
                lay = tools.layers(sid)
                g = tools.vector(sid, lay[0])
            except Exception:
                continue
            if g.crs is not None and not g.crs.is_projected:
                g = g.to_crs(g.estimate_utm_crs())
            got[stem] = g
    if len(got) < 2:
        return {}
    cols = [set(g.columns) - {"geometry"} for g in got.values()]
    shared = set.intersection(*cols)
    if len(shared) < 0.6 * min(len(c) for c in cols):
        return {}
    if len({frozenset(g.geom_type.dropna().unique()) for g in got.values()}) > 1:
        return {}                                 # points beside polygons are different things (dev07 zones)
    for c in shared:                              # two versions of one register share ids: they are not layers
        sets = [set(g[c].dropna().astype(str)) for g in got.values() if c in _id_cols(g)]
        if len(sets) == len(got) and len(set.intersection(*sets)) > 0.1 * min(map(len, sets)):
            return {}                             # (dev07 trees.gpkg and trees-2026-06-23.geojson, Train 1bbb3964)
    return got


def _pct(a, b, dec):
    return f"{100 * a / b:.{dec}f}%" if b else "n/a"


def _id_cols(g):
    return [c for c in g.columns if c != "geometry" and g[c].dtype.kind in "OSU" and g[c].nunique() == len(g) and len(g) > 1]


def _find_ids(question, L):
    """[(stem, row)] for every record whose unique id string the question quotes."""
    toks = {t.strip(".:-") for t in re.findall(r"[\w:.-]{6,}", question)}
    hits = []
    for stem, g in L.items():
        for c in _id_cols(g):
            m = g[g[c].astype(str).isin(toks)]
            for _, r in m.iterrows():
                if not any(r.name == x[1].name and stem == x[0] for x in hits):
                    hits.append((stem, r))
    return hits


def layer_facts(question, context, sids, dec=2):
    """-> [(fact line, sid, locator, quote[, verdict])]."""
    if not re.search(r"\blayers?\b", question + " " + context, re.I):
        return []                                 # the Context says "both native layers" when the records are split
    L = layers(sids)
    if not L:
        return []
    sid_of = {tools.name(s).rsplit(".", 1)[0]: s for s in sids if tools.name(s).lower().endswith(VECTOR)}
    out = []
    n = {k: len(g) for k, g in L.items()}
    total = sum(n.values())
    shared = sorted(set.intersection(*[set(g.columns) - {"geometry"} for g in L.values()]))
    records = []                                  # the deciding lines first, record dumps and the layer sizes last: with
    summary = [(f"Layers: " + "; ".join(f"{k} {v:,} records" for k, v in n.items()) + f"; {total:,} records in all "   # the
                f"(alternate formats of a layer hold the same records).", None, "layers", f"{total} records")]   # dumps first
                                                  # the 3B wrote "395 remain" past "1,232 of 1,233" (92a82540)

    # a value the question names, in a shared label column: per-layer share, pooled share, simple mean of the shares
    words = set(re.findall(r"\b[A-ZÄÖÜ][\w-]{2,}\b", question)) | set(re.findall(r"[\"“']([^\"”']{1,40})[\"”']", question))
    for c in shared:
        kinds = {g[c].dtype.kind for g in L.values()}
        if not kinds <= set("OSU"):
            continue
        for w in sorted(words):
            cnt = {k: int((g[c].astype(str) == w).sum()) for k, g in L.items()}
            if sum(cnt.values()) == 0 or all(cnt[k] == n[k] for k in L):
                continue
            per = [_pct(cnt[k], n[k], dec) for k in L]
            mean = sum(100 * cnt[k] / n[k] for k in L) / len(L)
            pooled = 100 * sum(cnt.values()) / total
            pcts = [round(100 * cnt[k] / n[k], dec) for k in L]
            v = ""
            if re.search(r"\bequally\b|\bthe same (?:share|percentage|proportion)\b", question, re.I):
                v = "Yes" if len(set(pcts)) == 1 else "No"
            elif re.search(r"averag", question, re.I) and re.search(r"\bcorrect\b|\bright\b|\bvalid\b", question, re.I):
                v = "Yes" if round(mean, dec) == round(pooled, dec) else "No"
            out.append((f"{c} = {w}: " + "; ".join(f"{k} {cnt[k]:,} of {n[k]:,} ({p})" for k, p, in zip(L, per)) +
                        f"; both layers pooled {sum(cnt.values()):,} of {total:,} ({_pct(sum(cnt.values()), total, dec)}); "
                        f"the unweighted mean of the layer percentages is {mean:.{dec}f}% (it ignores the layer sizes).",
                        None, f"{c} = {w}", f"{w} {sum(cnt.values())} of {total}", v))

    # columns the question names: distinct values per layer and across the layers
    named = [c for c in shared if re.search(r"(?<![\w])" + re.escape(c) + r"(?![\w])", question)
             and not all(c in _id_cols(g) for g in L.values())]   # an id column's distinct count is its row count
    for c in named:
        vals = {k: set(g[c].dropna().astype(str).str.strip()) - {""} for k, g in L.items()}
        blank = {k: int(g[c].isna().sum() + (g[c].astype(str).str.strip() == "").sum()) for k, g in L.items()}
        allv = set().union(*vals.values())
        top = pd.concat([g[c] for g in L.values()]).dropna().astype(str).value_counts().head(3)
        out.append((f"Column {c}: distinct non-blank values " + "; ".join(f"{k} {len(v)}" for k, v in vals.items()) +
                    f"; across both layers {len(allv)} distinct; blank or null " + "; ".join(f"{k} {b}" for k, b in blank.items()) +
                    "; most common across both: " + ", ".join(f"{a} ({b})" for a, b in top.items()) + ".",
                    None, f"column {c}", f"{c}: {len(allv)} distinct"))

    ids = _find_ids(question, L)
    rad = re.search(r"within\s+(\d+(?:\.\d+)?)\s*(?:m\b|metres|meters)", question, re.I)
    if ids and rad and all(getattr(r.geometry, "geom_type", "") == "Point" for _, r in ids[:1]):
        r0 = float(rad.group(1))
        c0 = ids[0][1].geometry
        per = {}
        for k, g in L.items():
            d = g.geometry.distance(c0)
            per[k] = int((d <= r0 + 1e-9).sum())
        out.append((f"Points within {r0:g} m of {ids[0][0]} record {_label(ids[0][1], L[ids[0][0]])} (boundary included, centre included): "
                    + "; ".join(f"{k} {v}" for k, v in per.items()) + f"; {sum(per.values())} in all.",
                    sid_of.get(ids[0][0]), f"radius {r0:g} m", f"{sum(per.values())} within {r0:g} m"))
    if len(ids) >= 2 and re.search(r"circle|crown|diamet", question, re.I):
        (ka, a), (kb, b) = ids[:2]
        dcol = _col(L[ka], r"diam|durch|crown")
        if dcol is not None and pd.notna(a[dcol]) and pd.notna(b[dcol]):
            r1, r2 = float(a[dcol]) / 2, float(b[dcol]) / 2
            d = a.geometry.distance(b.geometry)
            area = _lens(d, r1, r2)
            gap = d - r1 - r2
            union = math.pi * (r1 * r1 + r2 * r2) - area   # "covered by at least one circle" (d91eaaf6)
            said = (f"the circles overlap; the area covered by both is {area:,.{dec}f} m2 and the area covered by at least one "
                    f"is {union:,.{dec}f} m2" if area > 0 else
                    f"the circles do not overlap; {gap:,.{dec}f} m separate their edges")
            out.append((f"Circles from {dcol} (diameters {2 * r1:g} m and {2 * r2:g} m) with centres {d:,.{dec}f} m apart: {said} "
                        f"(each circle {math.pi * r1 * r1:,.{dec}f} and {math.pi * r2 * r2:,.{dec}f} m2).",
                        sid_of.get(ka), f"{dcol}", f"overlap {area:.2f} m2",
                        ("Yes" if area > 0 else "No") if re.search(r"\boverlap\b|\bintersect|\btouch", question, re.I) else ""))
    for k, r in ids[:3]:                          # the named records' own fields
        g = L[k]
        cols = [c for c in g.columns if c != "geometry" and pd.notna(r[c]) and str(r[c]).strip() != ""]
        cols = [c for c in cols if c in _id_cols(g)][:1] + [c for c in cols if c not in _id_cols(g)][:10]   # not every id form
        f = "; ".join(f"{c} {r[c]}" for c in cols)
        nul = [c for c in g.columns if c != "geometry" and (pd.isna(r[c]) or str(r[c]).strip() == "")]
        pt = r.geometry
        xy = f"; point x {pt.x:,.{dec}f}, y {pt.y:,.{dec}f} ({g.crs.to_string() if g.crs is not None else 'CRS not declared'})" \
            if getattr(pt, "geom_type", "") == "Point" else ""
        if xy and g.crs is not None and re.search(r"longitude|latitude|lon/lat|wgs ?84|4326", question, re.I):
            import geopandas as gpd               # "which CRS, and what longitude and latitude" (cf900a74)
            ll = gpd.GeoSeries([pt], crs=g.crs).to_crs(4326).iloc[0]
            xy += f"; in EPSG:4326 longitude {ll.x:.6f}, latitude {ll.y:.6f}"
        records.append((f"{k} record {_label(r, g)}: {f}{xy}" + (f"; blank or null: {', '.join(nul)}" if nul else "") + ".",
                    sid_of.get(k), f"record {_label(r, g)}", _label(r, g)))
        dcol = _col(g, r"diam|durch|crown")
        if dcol and pd.notna(r[dcol]) and re.search(r"\barea\b", question, re.I) and len(ids) == 1:
            out.append((f"Disc from {dcol} {r[dcol]:g} m: radius {r[dcol] / 2:g} m, area pi x {r[dcol] / 2:g}^2 = {math.pi * (r[dcol] / 2) ** 2:,.{dec}f} m2.",
                        sid_of.get(k), dcol, f"{math.pi * (r[dcol] / 2) ** 2:.2f} m2"))
        ccol = _col(g, r"umf|circ|girth")
        if ccol and pd.notna(r[ccol]) and re.search(r"circumference|girth", question, re.I):
            out.append((f"Circumference {ccol} {r[ccol]:g}: diameter = {r[ccol]:g} / pi = {r[ccol] / math.pi:,.{dec}f} (same unit as {ccol}).",
                        sid_of.get(k), ccol, f"{r[ccol] / math.pi:.2f}"))

    if len(L) == 2 and re.search(r"smallest|closest|nearest|minimum", question, re.I) and re.search(r"distance|apart|centre-to-centre|center-to-center", question, re.I):
        (ka, ga), (kb, gb) = list(L.items())   # the closest pair across the two layers (c13d0d1b)
        filt = ""
        dcol = _col(ga, r"diam|durch|crown")
        if dcol and re.search(r"positive", question, re.I) and dcol in gb:
            ga, gb = ga[ga[dcol] > 0], gb[gb[dcol] > 0]
            filt = f" among records with {dcol} > 0 ({len(ga):,} and {len(gb):,})"
        if len(ga) and len(gb) and len(ga) * len(gb) <= 5_000_000:
            import numpy as np
            A = np.c_[ga.geometry.x, ga.geometry.y]; B = np.c_[gb.geometry.x, gb.geometry.y]
            d = np.sqrt(((A[:, None, :] - B[None, :, :]) ** 2).sum(-1))
            i, j = np.unravel_index(np.argmin(d), d.shape)
            out.append((f"Closest {ka} / {kb} pair{filt}: {_label(ga.iloc[i], ga)} and {_label(gb.iloc[j], gb)}, {d[i, j]:,.{dec}f} m apart "
                        f"(planar, {ga.crs.to_string() if ga.crs is not None else 'native CRS'}).",
                        sid_of.get(ka), "closest pair", f"{d[i, j]:.2f} m"))

    box = re.search(r"(\d[\d,.]*)\s*(?:≤|<=)\s*(?:easting|x)\s*(?:≤|<=)\s*(\d[\d,.]*).*?(\d[\d,.]*)\s*(?:≤|<=)\s*(?:northing|y)\s*(?:≤|<=)\s*(\d[\d,.]*)", question, re.I)
    if box:                                       # an inclusive coordinate box (4b3ce667, 92a82540)
        x0, x1, y0, y1 = (float(box.group(i).replace(",", "")) for i in range(1, 5))
        inside, outside = {}, []
        for k, g in L.items():
            x, y = g.geometry.x, g.geometry.y
            ok = (x >= x0) & (x <= x1) & (y >= y0) & (y <= y1)
            inside[k] = int(ok.sum())
            for i in g.index[~ok][:6]:
                p = g.geometry[i]
                edge = ", ".join(f"{e} edge ({ax} {lim:,.0f}) by {abs(v - lim):,.{dec}f} m" for e, ax, v, lim, bad in (
                    ("west", "easting", p.x, x0, p.x < x0), ("east", "easting", p.x, x1, p.x > x1),
                    ("south", "northing", p.y, y0, p.y < y0), ("north", "northing", p.y, y1, p.y > y1)) if bad)
                outside.append(f"{k} {_label(g.loc[i], g)} at x {p.x:,.{dec}f}, y {p.y:,.{dec}f}, beyond the {edge}")
        kept = sum(inside.values())
        out.append((f"Box easting {x0:,.0f} to {x1:,.0f}, northing {y0:,.0f} to {y1:,.0f} (edges included): {kept:,} of {total:,} records "
                    f"remain inside (" + ", ".join(f"{k} {v:,} of {n[k]:,}" for k, v in inside.items()) + f") and {total - kept:,} "
                    f"{'is' if total - kept == 1 else 'are'} removed" + (": " + "; ".join(outside) if 0 < len(outside) <= 5 else "") + ".",
                    None, "coordinate box", f"{sum(inside.values())} inside"))

    if re.search(r"\bnull|\bblank|\bmissing|\bno (?:stored|recorded|planting)|\bempty|\bzero\b", question, re.I):
        parts, full = [], []
        for c in shared:
            nn = {k: int(g[c].isna().sum() + (g[c].astype(str).str.strip() == "").sum()) for k, g in L.items()}
            if sum(nn.values()):                  # "18 null (8 in a, 10 in b)": the 3B read "8 (a) + 10 (b) = 18" as two
                parts.append(f"{c} is null in {sum(nn.values())} records (" + ", ".join(f"{v} in {k}" for k, v in nn.items()) + ")")
            else:                                 # columns' counts (43f6db7e)
                full.append(c)
        at = len(out)                             # the zero lines go above the null line they follow (585a7a0d)
        nulls = {c: {k: g[c].isna() | (g[c].astype(str).str.strip() == "") for k, g in L.items()} for c in shared}
        withnull = [c for c in shared if any(m.any() for m in nulls[c].values())]
        for a in withnull:                        # "missing planting years that still have an age" (e6c6b765)
            for b in withnull:
                if a != b:
                    n_ab = sum(int((nulls[a][k] & ~nulls[b][k]).sum()) for k in L)
                    if n_ab:
                        parts.append(f"{a} null while {b} is present in {n_ab} records")
        out.append(("Null fields across both layers: " + ("; ".join(parts) if parts else "none in the shared columns") +
                    (f"; null in 0 records: {', '.join(full)}" if full else "") + ".", None, "null counts", "; ".join(parts)[:100]))
        if re.search(r"\bzero\b", question, re.I):
            for k, g in L.items():
                num = [c for c in g.columns if c != "geometry" and g[c].dtype.kind in "fi"]
                z = (g[num] == 0)
                for i in g.index[z.sum(axis=1) >= 2][:5]:
                    out.insert(at, (f"{k} record {_label(g.loc[i], g)} stores zero in " + ", ".join(c for c in num if z.loc[i, c]) + ".",
                                sid_of.get(k), f"record {_label(g.loc[i], g)}", "zero"))

    out = out + records + summary
    first = next(iter(sid_of.values()))         # a line over both layers cites the first layer's file
    return [(x, sid or first, f"{tools.name(sid or first)}, {loc}", q, *v) for x, sid, loc, q, *v in out]


def _col(g, pat):
    return next((c for c in g.columns if c != "geometry" and re.search(pat, c, re.I) and g[c].dtype.kind in "fi"), None)


def _label(r, g):
    c = _id_cols(g)                               # "gisid 00008100_00150580": with a bare id the 3B said the data does
    return f"{c[0]} {r[c[0]]}" if c else str(r.name)   # not give the gisid (4b3ce667, 585a7a0d)


def _lens(d, r1, r2):
    """Area common to two circles with radii r1, r2 whose centres are d apart."""
    if d >= r1 + r2:
        return 0.0
    if d <= abs(r1 - r2):
        return math.pi * min(r1, r2) ** 2
    a = r1 * r1 * math.acos((d * d + r1 * r1 - r2 * r2) / (2 * d * r1))
    b = r2 * r2 * math.acos((d * d + r2 * r2 - r1 * r1) / (2 * d * r2))
    c = 0.5 * math.sqrt((-d + r1 + r2) * (d + r1 - r2) * (d - r1 + r2) * (d + r1 + r2))
    return a + b - c
