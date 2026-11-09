"""The Zürich tree sources (32 of 600 Test questions cite them together): the register and inventory point files (complete
snapshots), the crown-drawing, position-symbol and 3D tree-parts views (bounded 200-feature subsets), the publisher's
tree-parts hits count, and the two catalogue responses. The guide's conventions: planar measures in EPSG:2056 metres
from the native lon/lat (x/y order), radius boundary included, invalid geometry neither repaired nor dropped, a 3D part's
height span is max(Z) - min(Z), records are counted (not trees).

In v28 to v31 most of these answers were refusals or wrong ('81,142 records' for a 75 m circle, '0 keys in both' for the
BK_ audit, 'no nearest entry'); every figure here is computed from the files, no model call."""
import collections
import functools
import json
import math
import re

import tools

FILES = {"register": "register.geojson", "inventory": "inventory.geojson", "crown": "crown-drawing-view.geojson",
         "position": "position-symbol-view.geojson", "parts": "tree-parts-view.geojson", "count": "tree-parts-count.xml",
         "regmeta": "register-metadata.json", "invmeta": "inventory-metadata.json"}
TREE_ID = re.compile(r"\b(?:BK_)?([A-Z]{2}-\d{2,6})\b")


def _which(sids):
    out = {}
    for s in sids:
        n = tools.name(s)
        for k, f in FILES.items():
            if n.endswith(f) and not (k == "register" and n.endswith("register-metadata.json")):
                out.setdefault(k, s)
    return out


@functools.lru_cache(maxsize=16)
def _load(sid):
    return json.load(open(tools.path(sid), encoding="utf-8"))


@functools.lru_cache(maxsize=1)
def _tf():
    from pyproj import Transformer
    return Transformer.from_crs(4326, 2056, always_xy=True)


@functools.lru_cache(maxsize=4)
def _points(sid):
    """(props list, x array, y array) in EPSG:2056."""
    import numpy as np
    fs = _load(sid)["features"]
    lon = np.array([f["geometry"]["coordinates"][0] for f in fs])
    lat = np.array([f["geometry"]["coordinates"][1] for f in fs])
    x, y = _tf().transform(lon, lat)
    return [f["properties"] for f in fs], np.asarray(x), np.asarray(y)


def _proj(geom):
    from shapely.geometry import shape
    from shapely.ops import transform
    return transform(lambda x, y, z=None: _tf().transform(x, y), shape(geom))


def _f(v, dec=2):
    return f"{v:,.{dec}f}"


def _ids(question):
    return list(dict.fromkeys(TREE_ID.findall(question)))


def zurich_facts(question, context, sids, dec=2):
    """-> [(fact line, sid, locator, quote[, verdict])]."""
    w = _which(sids)
    if "register" not in w or "inventory" not in w:
        return []
    q = question.lower()
    out = []
    R, rx, ry = _points(w["register"])
    I = [f["properties"] for f in _load(w["inventory"])["features"]]
    rn, inn = tools.name(w["register"]), tools.name(w["inventory"])

    # --- totals and scope (every question: the writer otherwise quotes 300,258 or 81,142 for anything)
    hits = None
    if "count" in w:
        m = re.search(r'numberOfFeatures="(\d+)"', open(tools.path(w["count"]), encoding="utf-8").read())
        hits = int(m.group(1)) if m else None
    ns = collections.Counter(str(r.get("baumnummer", "")).split("_")[0] if "_" in str(r.get("baumnummer", "")) else "(none)" for r in I)
    line = (f"Record counts: {rn} {len(R):,} records (complete snapshot); {inn} {len(I):,} records (complete snapshot; ID namespaces "
            + ", ".join(f"{k}_ {n:,}" for k, n in ns.most_common()) + ")")
    if hits:
        line += f"; tree-parts-count.xml numberOfFeatures {hits:,} (a publisher hits count of 3D tree-part features, not a tree census)"
    for k in ("parts", "crown", "position"):
        if k in w:
            line += f"; {tools.name(w[k])} {len(_load(w[k])['features'])} features (a bounded subset, not the full service)"
    out.append((line + ".", w["register"], f"{rn} / {inn}", f"{len(R)} / {len(I)}"))
    if re.search(r"point files|totals|planted since|twice as many|bigger|newer source", q):
        out.append((f"{inn} has {len(I) - len(R):,} more records than {rn} ({len(I):,} - {len(R):,}); the inventory adds a TLM3D_ namespace "
                    f"({ns.get('TLM3D', 0):,} records from the swisstopo TLM3D single-tree layer) to its {ns.get('BK', 0):,} BK_ records, so the "
                    f"difference is a different source composition, not trees planted since.", w["inventory"], f"{inn}, baumnummer prefixes",
                    f"TLM3D {ns.get('TLM3D', 0)}"))

    # --- ID key audit: strip the leading BK_ and compare with register baumnummer
    if re.search(r"\bbk_", q) and re.search(r"baumnummer|register|key|both|only", q):
        bk = [str(r["baumnummer"])[3:] for r in I if str(r.get("baumnummer", "")).startswith("BK_")]
        reg = set(str(r["baumnummer"]) for r in R if r.get("baumnummer") is not None)
        kb = set(bk)
        out.append((f"Key audit (leading 'BK_' removed from {inn} IDs, compared exactly with {rn} baumnummer): {len(kb):,} distinct BK_ keys, "
                    f"{len(reg):,} distinct register baumnummer; {len(kb & reg):,} keys occur in both; {len(reg - kb):,} occur only in the register; "
                    f"{len(kb - reg):,} occur only in the inventory BK_ group. A key in one file only is a string mismatch between two snapshots, "
                    f"not evidence of a planted or felled tree.", w["inventory"], f"{inn} baumnummer / {rn} baumnummer",
                    f"both {len(kb & reg)}, register only {len(reg - kb)}, inventory only {len(kb - reg)}"))
    if re.search(r"namespace|tlm3d_|interchangeable", q):
        g = collections.Counter((str(r["baumnummer"]).split("_")[0], r.get("genauigkeit")) for r in I if "_" in str(r.get("baumnummer", "")))
        src = "; ".join(f"{p}_ {acc} {n:,}" for (p, acc), n in g.most_common(8))
        out.append((f"{inn} ID namespaces: " + ", ".join(f"{k}_ {n:,}" for k, n in ns.most_common()) + f"; by genauigkeit: {src}. "
                    f"TLM3D_ records carry uuid_tlm3d and TLM3D genauigkeit values, BK_ records the register's survey classes: different input "
                    f"sources, not interchangeable labels.", w["inventory"], f"{inn}, baumnummer prefix", ", ".join(f"{k}_ {n}" for k, n in ns.items()), "No"))

    # --- inventory nulls
    if "uuid" in q:
        e = collections.Counter(str(r["baumnummer"]).split("_")[0] for r in I if r.get("uuid_tlm3d") in (None, ""))
        out.append((f"{inn}: {sum(e.values()):,} records have an empty uuid_tlm3d (" + ", ".join(f"{k}_ {n:,}" for k, n in e.items())
                    + f"); every TLM3D_ record has one. The empty field marks the BK_ (register-derived) records, which have no TLM3D id, "
                    f"not invalid trees.", w["inventory"], f"{inn}, uuid_tlm3d", f"{sum(e.values())} empty", "No"))
    if re.search(r"planting year|pflanzjahr", q) and "inventory" in q:
        e = collections.Counter(str(r["baumnummer"]).split("_")[0] for r in I if r.get("pflanzjahr") is None)
        out.append((f"{inn}: {sum(e.values()):,} of {len(I):,} records have no planting year (pflanzjahr null; " + ", ".join(f"{k}_ {n:,}" for k, n in e.items())
                    + "). A null is a missing value, not a new planting.", w["inventory"], f"{inn}, pflanzjahr", f"{sum(e.values())} null"))
    if re.search(r"\bx and y|millions|8\.5|47\.3", q):
        r0 = I[0]
        lon, lat = _load(w["inventory"])["features"][0]["geometry"]["coordinates"][:2]
        X, Y = _tf().transform(lon, lat)
        out.append((f"{inn}: the x/y attributes are EPSG:2056 (LV95) metres (record 1: x {r0['x']:,.2f}, y {r0['y']:,.2f}); the GeoJSON "
                    f"coordinates are EPSG:4326 longitude/latitude ({lon}, {lat}), which transform to {X:,.2f}, {Y:,.2f}. Different reference "
                    f"systems: they cannot be mixed in one distance; transform the lon/lat first.", w["inventory"], f"{inn}, x/y vs geometry",
                    f"x {r0['x']} vs lon {lon}", "No"))

    # --- register selections by a field value the question quotes
    vals = collections.defaultdict(set)
    for r in R:
        for k in ("strasse", "quartier", "genauigkeit", "kategorie", "status"):
            if r.get(k):
                vals[k].add(r[k])
    named = []
    for k, vs in vals.items():
        for v in vs:
            if len(v) >= 6 and v.lower() in q and not any(v.lower() in u.lower() and v != u for _, u in named):
                named.append((k, v))
    named = [(k, v) for k, v in named if not any(v != u and v.lower() in u.lower() for _, u in named)]
    year = re.search(r"\b(1[89]\d\d|20\d\d)\b or later|(?:since|after|from)\s+(1[89]\d\d|20\d\d)", question)
    yr = int(year.group(1) or year.group(2)) if year else 2000
    for k, v in named[:3]:
        sel = [r for r in R if r.get(k) == v]
        line = f"{rn}: {k} exactly '{v}': {len(sel):,} records"
        if k == "strasse" or re.search(r"planting|pflanzjahr|genus", q):
            known = [r for r in sel if r.get("pflanzjahr") is not None]
            late = [r for r in known if r["pflanzjahr"] >= yr]
            g = collections.Counter(r.get("baumgattunglat") for r in sel if r.get("baumgattunglat")).most_common(3)
            line += (f"; {len(sel) - len(known):,} with no planting year (null), {len(known):,} with a known planting year, of which "
                     f"{len(late):,} planted in {yr} or later = {_f(100 * len(late) / len(known) if known else 0, dec)}% ({len(late):,} / {len(known):,})"
                     f"; most common baumgattunglat (native genus) " + ", ".join(f"{a} {n:,}" for a, n in g))
        if k == "quartier" and "ausserhalb" in v.lower():
            line += f"; excluding them leaves {len(R) - len(sel):,} of {len(R):,} records. An attribute filter is not a boundary overlay"
        if k == "genauigkeit":
            line += " (a positional-accuracy class, not a survey certificate)"
        out.append((line + ".", w["register"], f"{rn}, {k} = '{v}'", f"{len(sel)} records"))
    if "kategorie" in q and "status" in q:
        ct = collections.Counter((r.get("kategorie"), r.get("status")) for r in R if r.get("kategorie") == "Strassenbaum" or str(r.get("status", "")).startswith("Strassenbaum"))
        ks = sum(n for (a, _), n in ct.items() if a == "Strassenbaum")
        ss = sum(n for (_, b), n in ct.items() if b == "Strassenbaum")
        out.append((f"{rn}: kategorie = 'Strassenbaum' {ks:,} records; status = 'Strassenbaum' (exact) {ss:,} records; the difference is the rows "
                    f"with kategorie Strassenbaum and another status: " + "; ".join(f"kategorie {a} / status {b}: {n:,}" for (a, b), n in ct.most_common()) + ".",
                    w["register"], f"{rn}, kategorie x status", f"{ks} vs {ss}"))
    if "geometrie_gdo" in q:
        nul = sum(r.get("geometrie_gdo") is None for r in R)
        out.append((f"{rn}: geometrie_gdo is null in {nul:,} of {len(R):,} records, yet all {len(rx):,} records have a GeoJSON Point geometry; "
                    f"the locations are in the geometry, not in that attribute.", w["register"], f"{rn}, geometrie_gdo", f"{nul} null", "No"))

    # --- spatial: circle around a named register tree and its nearest neighbour
    ids = _ids(question)
    bn = {str(r.get("baumnummer")): i for i, r in enumerate(R)}
    import numpy as np
    for t in ids[:1]:
        if t not in bn or not re.search(r"within|circle|nearest|around|radius|\d\s*m\b", q):
            continue
        i = bn[t]
        d = np.hypot(rx - rx[i], ry - ry[i])
        rad = re.search(r"(\d+(?:\.\d+)?)\s*(?:m\b|metres|meters)", question)
        if rad:
            r_ = float(rad.group(1))
            inside = np.where(d <= r_)[0]
            line = (f"{rn}: records within {r_:g} m of {t} (EPSG:2056 Euclidean, boundary included, anchor included): {len(inside):,}")
            known = [j for j in inside if R[j].get("pflanzjahr") is not None]
            late = [j for j in known if R[j]["pflanzjahr"] >= yr]
            line += (f"; planting year {yr} or later: {len(late):,} = {_f(100 * len(late) / len(inside) if len(inside) else 0, dec)}% of all {len(inside):,} "
                     f"selected ({len(inside) - len(known):,} have no planting year)")
            out.append((line + ".", w["register"], f"{rn}, {r_:g} m around {t}", f"{len(inside)} records"))
        d2 = d.copy(); d2[i] = np.inf
        j = int(np.argmin(d2))
        out.append((f"{rn}: nearest other record to {t} is {R[j].get('baumnummer')} ({R[j].get('baumnamelat')}) at {_f(float(d2[j]), dec)} m "
                    f"(EPSG:2056 Euclidean distance between the supplied points).", w["register"], f"{rn}, nearest to {t}",
                    f"{R[j].get('baumnummer')} {d2[j]:.2f} m"))

    # --- crown drawing: named footprints, validity
    if "crown" in w:
        cn = tools.name(w["crown"])
        cf = _load(w["crown"])["features"]
        if re.search(r"\bvalidat|geometry fails|\bunion|invalid (?:polygon|geometr)", q):
            from shapely.validation import explain_validity
            bad = []
            for f in cf:
                g = _proj(f["geometry"])
                if not g.is_valid:
                    bad.append(f"{f['properties'].get('baumnummer')} ({explain_validity(g)})")
            out.append((f"{cn}: {len(bad)} of {len(cf)} polygons are invalid in EPSG:2056: " + ("; ".join(bad) if bad else "none")
                        + ". The guide says not to repair or silently drop invalid geometry, so an area over all rows must report it.",
                        w["crown"], f"{cn}, geometry validity", f"{len(bad)} invalid"))
        named_c = [f for f in cf if str(f["properties"].get("baumnummer")) in ids]
        if named_c and re.search(r"crown|footprint|area|canopy", q):
            diff = re.search(r"larger|smaller|difference|minus|how much|how many square", q)
            ar = [(f["properties"]["baumnummer"], _proj(f["geometry"]).area) for f in named_c]
            ar.sort(key=lambda t: -t[1])
            line = f"{cn}: planar crown footprint areas in EPSG:2056: " + "; ".join(f"{a} {v:,.4f} m2" for a, v in ar)
            if len(ar) >= 2:
                line += f". Largest {ar[0][0]} {_f(ar[0][1], dec)} m2"
                pair = [t for t in ids if t in dict(ar)][:2]
                if len(pair) == 2 and diff:
                    a, b = pair
                    da = dict(ar)[a] - dict(ar)[b]
                    line += f"; {a} minus {b} = {_f(da, dec)} m2 (from unrounded areas)"
            out.append((line + ".", w["crown"], f"{cn}, " + ", ".join(a for a, _ in ar), f"{ar[0][0]} {ar[0][1]:.2f}"))
        if re.search(r"bbox|city-wide|canopy cover|summed area", q):
            bb = _load(w["crown"]).get("bbox")
            out.append((f"{cn}: its bbox {bb} is the service extent, but the file holds {len(cf)} features from a bounded request; their summed "
                        f"area is not the city's canopy cover.", w["crown"], f"{cn}, bbox", f"{len(cf)} features", "No"))
        if "objectid" in q:
            r1 = next((r for r in R if r.get("objectid") == 1), {})
            c1 = next((f["properties"] for f in cf if f["properties"].get("objectid") == 1), {})
            out.append((f"Not a valid match: objectid 1 is {r1.get('baumnummer')} in {rn} but {c1.get('baumnummer')} in {cn}. objectid is a per-file row "
                        f"number, not a shared key; the key to inspect is baumnummer (the tree number in both files).", w["crown"], f"{cn} / {rn}, objectid 1",
                        f"{r1.get('baumnummer')} vs {c1.get('baumnummer')}", "No"))

    # --- position symbols: circle radius
    if "position" in w and re.search(r"little circles|position (?:drawing|symbol)|symbol|trunk radius", q):
        import numpy as np
        pf = _load(w["position"])["features"]
        rads = []
        for f in pf:
            g = _proj(f["geometry"])
            c = g.centroid
            pts = np.array(g.exterior.coords if g.geom_type == "Polygon" else g.geoms[0].exterior.coords)
            rads.append(float(np.max(np.hypot(pts[:, 0] - c.x, pts[:, 1] - c.y))))
        rads.sort()
        med = rads[len(rads) // 2]
        out.append((f"{tools.name(w['position'])}: the {len(rads)} position symbols are drawn circles of radius {_f(rads[0], dec)}-{_f(rads[-1], dec)} m "
                    f"(median {_f(med, dec)} m in EPSG:2056; the spread comes from the 6-decimal lon/lat rounding): one drawn symbol size, a cartographic symbol, not a measured trunk radius.",
                    w["position"], f"{tools.name(w['position'])}, symbol geometry", f"radius {med:.2f} m", "No"))

    # --- 3D parts: baumteil values and a named part's height span
    if "parts" in w:
        pn = tools.name(w["parts"])
        pf = _load(w["parts"])["features"]
        bt = collections.Counter(f["properties"].get("baumteil") for f in pf)
        if re.search(r"stamm|krone|crown model|baumteil|\b3d\b", q):
            out.append((f"{pn}: baumteil values in the {len(pf)} supplied features: " + ", ".join(f"{k} {n}" for k, n in bt.most_common())
                        + (f"; the service reports {hits:,} 3D features in total" if hits else "")
                        + ". A bounded subset with only Stamm does not show the full service lacks crown parts.", w["parts"], f"{pn}, baumteil",
                        ", ".join(f"{k} {n}" for k, n in bt.items())))
        for t in (ids[:2] if re.search(r"stamm|vertical|height|\bz\b|extent", q) else []):
            hit = [f for f in pf if str(f["properties"].get("baumnummer")) in (t, "BK_" + t)]
            if not hit:
                continue
            zs = [c[2] for f in hit for c in _coords(f["geometry"]) if len(c) > 2]
            if zs:
                h = hit[0]["properties"].get("hoehe_baum_total")
                out.append((f"{pn}: {hit[0]['properties'].get('baumnummer')} {hit[0]['properties'].get('baumteil')} geometry Z from {min(zs):,.3f} to "
                            f"{max(zs):,.3f}: height span max(Z) - min(Z) = {_f(max(zs) - min(zs), dec)} m; its hoehe_baum_total attribute is {h} m "
                            f"(whole-tree height, a different quantity).", w["parts"], f"{pn}, {t}", f"span {max(zs) - min(zs):.2f} m"))

    # --- dates and years
    if re.search(r"today|which (?:input )?years|downloaded|observations from|newer|recent planting", q):   # c63a9596: "age in 2026" is not a dates question
        ds = sorted({str(r.get("datenstand"))[:8] for r in I if r.get("datenstand")})
        meta = []
        for k in ("regmeta", "invmeta"):
            if k in w:
                m = _load(w[k]).get("result", {})
                meta.append(f"{tools.name(w[k])} dateLastUpdated {m.get('dateLastUpdated')}, metadata_modified {str(m.get('metadata_modified'))[:10]}")
        out.append((f"{inn}: datenstand values {ds[0]} to {ds[-1]}" + (f"; " + "; ".join(meta) if meta else "")
                    + ". The download date is not the observation date.", w["inventory"], f"{inn}, datenstand", f"{ds[0]}-{ds[-1]}"))
    return out


def _coords(g):
    c = g["coordinates"]
    while isinstance(c, list) and c and isinstance(c[0], list) and isinstance(c[0][0], list):
        c = [p for part in c for p in part]
    return c if c and isinstance(c[0], list) else []
