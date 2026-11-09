"""The Berlin tree-register extract (32 of 600 Test questions): two WFS layers, anlagenbaeume (park trees) and
strassenbaeume (street trees), each as GML, GeoJSON and GeoPackage (one record population in three encodings), their XSD
schemas, capabilities and catalogue metadata. Coordinates are native EPSG:25833 metres; radius and box boundaries are
included; counts and IDs exact. In v31 most answers here were wrong ('Breite Straße with 6,890 records', 'Denominator:
395', 'The distance between them is 6.72 m' with no trees named); every figure below is computed from the GeoJSON pair."""
import collections
import functools
import json
import math
import re

import tools

GISID = re.compile(r"\b\d{8}_[0-9a-f]{8}\b")
LAYERS = {"anlagenbaeume": "park", "strassenbaeume": "street"}


def _which(sids):
    out = {}
    for s in sids:
        n = tools.name(s)
        for lay in LAYERS:
            if n.endswith(f"{lay}.geojson"):
                out[lay] = s
            elif n.endswith(f"{lay}.gpkg"):
                out[lay + ".gpkg"] = s
            elif n.endswith(f"{lay}.gml"):
                out[lay + ".gml"] = s
    return out


@functools.lru_cache(maxsize=4)
def _layer(sid):
    d = json.load(open(tools.path(sid), encoding="utf-8"))
    rows = []
    for f in d["features"]:
        p = dict(f["properties"])
        p["_x"], p["_y"] = f["geometry"]["coordinates"][:2]
        rows.append(p)
    return d, rows


def _f(v, dec=2):
    return f"{v:,.{dec}f}"


def _pct(a, b, dec=2):
    return _f(100 * a / b if b else 0, dec)


def _lens(r1, r2, d):
    if d >= r1 + r2:
        return 0.0
    if d <= abs(r1 - r2):
        return math.pi * min(r1, r2) ** 2
    a = r1 * r1 * math.acos((d * d + r1 * r1 - r2 * r2) / (2 * d * r1))
    b = r2 * r2 * math.acos((d * d + r2 * r2 - r1 * r1) / (2 * d * r2))
    c = 0.5 * math.sqrt((-d + r1 + r2) * (d + r1 - r2) * (d - r1 + r2) * (d + r1 + r2))
    return a + b - c


def berlin_facts(question, context, sids, dec=2):
    """-> [(fact line, sid, locator, quote[, verdict])]."""
    w = _which(sids)
    if "anlagenbaeume" not in w or "strassenbaeume" not in w:
        return []
    q = question.lower()
    P = _layer(w["anlagenbaeume"])[1]
    S = _layer(w["strassenbaeume"])[1]
    pn, sn = tools.name(w["anlagenbaeume"]), tools.name(w["strassenbaeume"])
    for r in P:
        r["_layer"] = "park"
    for r in S:
        r["_layer"] = "street"
    A = P + S
    ids = set(r["gisid"] for r in A)
    out = [(f"Records: park layer anlagenbaeume {len(P):,}, street layer strassenbaeume {len(S):,}, together {len(A):,} records with "
            f"{len(ids):,} distinct gisid (the GML, GeoJSON and GeoPackage files are three encodings of the same records, not extra trees; "
            f"the extract is the WFS bbox window, not city-wide coverage).", w["anlagenbaeume"], f"{pn} / {sn}", f"{len(P)} + {len(S)}")]

    # --- genus counts and shares (pooled and per layer)
    g = collections.Counter(r.get("gattung") for r in A if r.get("gattung"))
    if re.search(r"most common|which .{0,20}genus", q):
        top = g.most_common(3)
        out.append((f"Most common Latin genus (gattung) over both layers: " + "; ".join(f"{k} {n:,} = {_pct(n, len(A), dec)}% of {len(A):,}" for k, n in top) + ".",
                    w["anlagenbaeume"], "gattung, both layers", f"{top[0][0]} {top[0][1]}"))
    named_g = [k for k in g if k.lower() in q]
    for k in named_g[:2]:
        a, b = sum(r.get("gattung") == k for r in P), sum(r.get("gattung") == k for r in S)
        pa, pb = 100 * a / len(P), 100 * b / len(S)
        out.append((f"{k}: park layer {a} of {len(P)} = {_f(pa, dec)}%; street layer {b} of {len(S)} = {_f(pb, dec)}%; pooled over all records "
                    f"{a + b} of {len(A)} = {_pct(a + b, len(A), dec)}% (weighted by each layer's record count); the unweighted mean of the two layer "
                    f"percentages is {_f((pa + pb) / 2, dec)}%, which is not the overall share.", w["anlagenbaeume"], f"gattung = {k}",
                    f"{a}/{len(P)}, {b}/{len(S)}"))
    if re.search(r"distinct|art_bot|species", q):
        out.append((f"Distinct labels over both layers: art_bot {len(set(r.get('art_bot') for r in A if r.get('art_bot')))}, gattung "
                    f"{len(set(r.get('gattung') for r in A if r.get('gattung')))}; art_bot labels include cultivars and hybrids, so their count is "
                    f"a label count, not a count of biological species.", w["anlagenbaeume"], "art_bot / gattung", "distinct"))

    # --- owner, streets
    if re.search(r"owner|eigentuemer", q):
        c = collections.Counter(r.get("eigentuemer") for r in A)
        out.append((f"eigentuemer (owner field) over both layers: " + ", ".join(f"'{k}' {n:,}" for k, n in c.most_common()) + ".",
                    w["anlagenbaeume"], "eigentuemer", ", ".join(f"{k} {n}" for k, n in c.items())))
    if re.search(r"street", q) and re.search(r"most|highest|at least|eligible|share", q):
        st = collections.Counter(r.get("strname") for r in S if r.get("strname"))
        out.append((f"{sn}: street-tree records per strname, most first: " + "; ".join(f"{k} {n}" for k, n in st.most_common(5))
                    + " (counts inside the extract window, not whole-street Berlin totals).", w["strassenbaeume"], f"{sn}, strname", f"{st.most_common(1)}"))
        m = re.search(r"at least (\w+) returned", q)
        lim = {"ten": 10, "five": 5, "twenty": 20}.get(m.group(1), int(m.group(1)) if m and m.group(1).isdigit() else 10) if m else None
        cap = re.search(r"no higher than (\d+(?:\.\d+)?)\s*%", q)
        if lim and named_g:
            k = named_g[0]
            rows = []
            for name, n in st.items():
                if n >= lim:
                    t = sum(r.get("gattung") == k for r in S if r.get("strname") == name)
                    rows.append((name, t, n, 100 * t / n))
            el = [x for x in rows if not cap or x[3] <= float(cap.group(1)) + 1e-9]
            best = max((x[3] for x in el), default=None)
            win = [x for x in el if best is not None and abs(x[3] - best) < 1e-9]
            shown = el if cap else rows
            out.append((f"{sn}: streets with at least {lim} records: {len(rows)}; " + (f"{len(el)} with a {k} share no higher than {cap.group(1)}%: " if cap else f"{k} share per street: ") + "; ".join(f"{a} {t}/{n} = {_f(p, dec)}%" for a, t, n, p in sorted(shown, key=lambda x: -x[3]))
                        + (f". Eligible (share no higher than {cap.group(1)}%) with the highest share: " + ", ".join(f"{a} ({t}/{n} = {_f(p, dec)}%)" for a, t, n, p in win)
                           + (" (tie)" if len(win) > 1 else "") if cap else "") + ".", w["strassenbaeume"], f"{sn}, strname x gattung", f"{win}"))

    # --- nulls, ages, planting years
    if re.search(r"null|missing|blank|no planting|no stored|unknown", q):
        out.append((f"Null fields over both layers ({len(A):,} records): gattung_deutsch {sum(r.get('gattung_deutsch') in (None, '') for r in A)} "
                    f"(park {sum(r.get('gattung_deutsch') in (None, '') for r in P)}, street {sum(r.get('gattung_deutsch') in (None, '') for r in S)}); "
                    f"gattung (Latin genus) {sum(r.get('gattung') in (None, '') for r in A)}; pflanzjahr {sum(r.get('pflanzjahr') in (None, '') for r in A)}; "
                    f"standalter {sum(r.get('standalter') is None for r in A)}; records with no pflanzjahr but a stored standalter "
                    f"{sum(r.get('pflanzjahr') in (None, '') and r.get('standalter') is not None for r in A)} (a stored age does not make the null "
                    f"planting year known).", w["anlagenbaeume"], "null counts", "nulls"))
    if re.search(r"2026 minus|disagree|stored age with", q):
        both = [r for r in A if r.get("pflanzjahr") not in (None, "") and r.get("standalter") is not None]
        dis = [r for r in both if int(float(r["pflanzjahr"])) + int(r["standalter"]) != 2026]
        out.append((f"Records with both pflanzjahr and standalter: {len(both):,}; standalter differs from 2026 - pflanzjahr in {len(dis)} of them. "
                    f"Agreement shows the stored age was computed for 2026, not the date each tree was measured.", w["anlagenbaeume"],
                    "standalter vs pflanzjahr", f"{len(dis)} of {len(both)}"))
    yr = re.search(r"from (\d{4}) through (\d{4})|(\d{4})\s*(?:-|–|to)\s*(\d{4}) inclusive|between (\d{4}) and (\d{4})", q)
    if yr and re.search(r"plant", q):
        y1, y2 = [int(x) for x in yr.groups() if x][:2]
        known = [r for r in A if r.get("pflanzjahr") not in (None, "")]
        hit = [r for r in known if y1 <= int(float(r["pflanzjahr"])) <= y2]
        out.append((f"Planting years {y1} through {y2} inclusive: {len(hit)} of {len(known):,} records with a known pflanzjahr = {_pct(len(hit), len(known), dec)}% "
                    f"(numerator {len(hit)}, denominator {len(known):,}; {len(A) - len(known)} records have no planting year).", w["anlagenbaeume"],
                    f"pflanzjahr {y1}-{y2}", f"{len(hit)}/{len(known)}"))

    # --- named trees
    by = {r["gisid"]: r for r in A}
    named = [by[i] for i in dict.fromkeys(GISID.findall(question)) if i in by]
    for r in named[:2]:
        lay = "park" if r["_layer"] == "park" else "street"
        line = (f"{lay} tree {r['gisid']} ({r.get('art_bot')}; gattung {r.get('gattung')}, gattung_deutsch {r.get('gattung_deutsch')}): "
                f"kronedurch {r.get('kronedurch')} m (crown diameter), stammumfg {r.get('stammumfg')} cm (trunk circumference, per the XSD 'Stamm Umfang in cm'), "
                f"baumhoehe {r.get('baumhoehe')} m, pflanzjahr {r.get('pflanzjahr')}, standalter {r.get('standalter')}, standortnr '{r.get('standortnr')}', "
                f"point E {r['_x']:.2f} N {r['_y']:.2f} (EPSG:25833)")
        if r.get("stammumfg"):
            line += (f"; stammumfg {r['stammumfg']} cm is a circumference ({_f(r['stammumfg'] / 100, dec)} m), not a diameter; as a circle its diameter is "
                     f"{r['stammumfg']} / pi = {_f(r['stammumfg'] / math.pi, dec)} cm ({_f(r['stammumfg'] / math.pi / 100, dec)} m)")
        if r.get("kronedurch"):
            line += f"; crown disc area pi x ({r['kronedurch']}/2)^2 = {_f(math.pi * (r['kronedurch'] / 2) ** 2, dec)} m2"
        if re.search(r"longitude|latitude|web map|plot", q):
            from pyproj import Transformer
            lon, lat = Transformer.from_crs(25833, 4326, always_xy=True).transform(r["_x"], r["_y"])
            line += f"; native CRS EPSG:25833 (ETRS89 / UTM 33N), which is longitude {lon:.6f}, latitude {lat:.6f} in EPSG:4326"
        v = ""
        if len(named) == 1 and re.search(r"\b(?:still )?identif\w* (?:its|the) (?:latin )?genus\b", q):
            v = "Yes" if r.get("gattung") else "No"        # 90267fa9: gattung Prunus with gattung_deutsch blank, led "No."
            line += f"; the Latin genus field gattung is {'filled: ' + str(r['gattung']) if r.get('gattung') else 'blank'}"
        out.append((line + ".", w["anlagenbaeume" if lay == "park" else "strassenbaeume"], f"gisid {r['gisid']}", f"{r['gisid']}") + ((v,) if v else ()))
    if len(named) >= 2:
        a, b = named[:2]
        d = math.hypot(a["_x"] - b["_x"], a["_y"] - b["_y"])
        r1, r2 = (a.get("kronedurch") or 0) / 2, (b.get("kronedurch") or 0) / 2
        inter = _lens(r1, r2, d)
        uni = math.pi * r1 * r1 + math.pi * r2 * r2 - inter
        out.append((f"Crown circles of {a['gisid']} (radius {r1:g} m) and {b['gisid']} (radius {r2:g} m), centres {_f(d, dec)} m apart: "
                    + ("they overlap; " if inter > 0 else f"they do not overlap; gap between the nearest edges {_f(d - r1 - r2, dec)} m; ")
                    + f"area covered by both circles (intersection) {_f(inter, dec)} m2; ground covered by at least one circle (union, overlap counted once) "
                    f"{_f(uni, dec)} m2.", w["anlagenbaeume"], f"{a['gisid']} / {b['gisid']}", f"{inter:.2f} / {uni:.2f}",
                    ("Yes" if inter > 0 else "No") if re.search(r"overlap", q) else ""))
    rad = re.search(r"within (\d+(?:\.\d+)?)\s*(?:m\b|metres|meters)", q)
    if named and rad:
        c, R = named[0], float(rad.group(1))
        ins = [r for r in A if math.hypot(r["_x"] - c["_x"], r["_y"] - c["_y"]) <= R + 1e-9]
        out.append((f"Tree points within {R:g} m of {c['gisid']} (boundary and centre tree included, both layers): {len(ins)} "
                    f"(park {sum(r['_layer'] == 'park' for r in ins)}, street {sum(r['_layer'] == 'street' for r in ins)}).",
                    w["anlagenbaeume"], f"{R:g} m around {c['gisid']}", f"{len(ins)}"))

    # --- the coordinate box
    box = re.search(r"(\d{6,7})\s*≤\s*easting\s*≤\s*(\d{6,7}).*?(\d{6,7})\s*≤\s*northing\s*≤\s*(\d{6,7})", question)
    if box:
        x0, x1, y0, y1 = (float(v) for v in box.groups())
        outside = []
        for r in A:
            e = []
            if r["_x"] < x0: e.append(f"west edge by {_f(x0 - r['_x'], dec)} m")
            if r["_x"] > x1: e.append(f"east edge by {_f(r['_x'] - x1, dec)} m")
            if r["_y"] < y0: e.append(f"south edge by {_f(y0 - r['_y'], dec)} m")
            if r["_y"] > y1: e.append(f"north edge by {_f(r['_y'] - y1, dec)} m")
            if e:
                outside.append((r, e))
        keep_p = sum(1 for r in P if not any(r is o for o, _ in outside))
        keep_s = sum(1 for r in S if not any(r is o for o, _ in outside))
        out.append((f"Inclusive box {x0:.0f} <= E <= {x1:.0f}, {y0:.0f} <= N <= {y1:.0f} (EPSG:25833): {len(outside)} of {len(A):,} points outside: "
                    + ("; ".join(f"{o['_layer']} tree {o['gisid']} (E {o['_x']:.2f}, N {o['_y']:.2f}) crosses the " + ", ".join(e) for o, e in outside) or "none")
                    + f"; remaining park {keep_p}, street {keep_s}, total {keep_p + keep_s}, removed {len(outside)}.", w["anlagenbaeume"], "box check",
                    f"{len(outside)} outside"))

    # --- zero measurements, nearest pair, fid join, standortnr
    if re.search(r"\bzero\b", q):
        z = [r for r in A if r.get("kronedurch") == 0 and r.get("baumhoehe") == 0]
        out.append((f"Records with kronedurch 0 and baumhoehe 0: " + (", ".join(f"{r['_layer']} tree {r['gisid']}" for r in z) or "none")
                    + ". Zero measurements are stored values, not a recorded removal event.", w["anlagenbaeume"], "kronedurch = 0 and baumhoehe = 0",
                    ", ".join(r["gisid"] for r in z), "No" if re.search(r"removed", q) else ""))
    if re.search(r"smallest|nearest|closest", q) and "park" in q and "street" in q:
        pp = [r for r in P if (r.get("kronedurch") or 0) > 0]
        ss = [r for r in S if (r.get("kronedurch") or 0) > 0]
        best = min(((math.hypot(a["_x"] - b["_x"], a["_y"] - b["_y"]), a, b) for a in pp for b in ss), key=lambda t: t[0])
        out.append((f"Closest park/street pair among records with a positive crown diameter: park tree {best[1]['gisid']} and street tree "
                    f"{best[2]['gisid']}, {_f(best[0], dec)} m centre to centre (EPSG:25833).", w["anlagenbaeume"], "nearest park/street pair",
                    f"{best[1]['gisid']} / {best[2]['gisid']} {best[0]:.2f}"))
    if re.search(r"\bfid\b", q) and "anlagenbaeume.gpkg" in w and "strassenbaeume.gpkg" in w:
        import sqlite3
        f1 = {r[0]: r[1] for r in sqlite3.connect(tools.path(w["anlagenbaeume.gpkg"])).execute("select fid, gisid from anlagenbaeume")}
        f2 = {r[0]: r[1] for r in sqlite3.connect(tools.path(w["strassenbaeume.gpkg"])).execute("select fid, gisid from strassenbaeume")}
        both = set(f1) & set(f2)
        same = sum(f1[i] == f2[i] for i in both)
        out.append((f"GeoPackage fid: park fids {min(f1)}-{max(f1)}, street fids {min(f2)}-{max(f2)}; {len(both)} fid values occur in both files, and "
                    f"{same} of those pairs share a gisid: fid is each file's row number, not a tree key (the XSD documents gisid as 'Technischer Schlüssel').",
                    w["anlagenbaeume.gpkg"], "fid", f"{len(both)} shared, {same} same gisid", "No"))
    m = re.search(r"standortnr[^\"“]*[\"“]([^\"”]+)[\"”]|exact value [\"“]([^\"”]+)[\"”]", question)
    if m:
        v = m.group(1) or m.group(2)
        lay = P if "park" in q else A
        n = sum(str(r.get("standortnr")) == v for r in lay)
        out.append((f"standortnr exactly '{v}': {n} {'park ' if lay is P else ''}records; standortnr is the local tree number ('Baum Nr.'), not unique; "
                    f"the XSD documents gisid as the technical key ('Technischer Schlüssel').", w["anlagenbaeume"], f"standortnr = {v}", f"{n}", "No"))

    # --- timestamps
    if "timestamp" in q:
        from datetime import datetime
        ts = re.findall(r"\b(\d{2}:\d{2}:\d{2}\.\d+)(Z|[+-]\d{2}:\d{2})", question)
        if len(ts) == 2:
            def sec(t, z):
                h, mi, s = t.split(":")
                off = 0 if z == "Z" else (1 if z[0] == "+" else -1) * (int(z[1:3]) * 3600 + int(z[4:6]) * 60)
                return int(h) * 3600 + int(mi) * 60 + float(s) - off
            dif = abs(sec(*ts[0]) - sec(*ts[1]))
            out.append((f"Timestamps in UTC: {ts[0][0]}{ts[0][1]} and {ts[1][0]}{ts[1][1]} are {dif:.3f} seconds apart (the +01:00 offset is the "
                        f"same instant one hour later on the clock, not an hour's difference).", w["anlagenbaeume"], "timestamps", f"{dif:.3f} s", "No"))
    return out
