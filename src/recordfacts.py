"""JSON arrays of nested records (RNB buildings: point, shape, addresses, ext_ids, plots): the records the question names,
collection counts, projected footprints with holes excluded, marker distances, list links by source and missing
subfields, shared addresses (Records.json / BuildingDetails.json: 32 Test rows; the planner flattened the lists and
answered 'does not give' for the largest footprint).
"""
import itertools
import json
import re

import tools

GEOM = {"Point", "MultiPoint", "Polygon", "MultiPolygon", "LineString", "MultiLineString"}
SYN = {"parcel": "plots", "parcels": "plots", "address": "addresses", "external": "ext_ids", "reference": "ext_ids"}


def _records(sids):
    """The richest JSON array of dicts among the cited files (BuildingDetails.json has plots; Records.json does not)."""
    best = None
    for sid in sids:
        n = tools.name(sid).lower()
        if not n.endswith(".json") or n.endswith(".geojson"):
            continue
        try:
            d = json.loads(tools.path(sid).read_text())
        except Exception:
            continue
        if isinstance(d, dict):
            d = next((v for v in d.values() if isinstance(v, list) and v and isinstance(v[0], dict)), None)
        if not (isinstance(d, list) and len(d) >= 5 and all(isinstance(x, dict) for x in d)):
            continue
        if not any(isinstance(v, dict) and v.get("type") in GEOM for v in d[0].values()):
            continue
        keys = len({k for x in d for k in x})
        if best is None or keys > best[2]:
            best = (sid, d, keys)
    return best[:2] if best else (None, None)


def _idkey(d):
    for k in d[0]:
        vals = [x.get(k) for x in d]
        if re.search(r"id$", k, re.I) and all(isinstance(v, str) for v in vals) and len(set(vals)) == len(vals):
            return k
    return None


def _proj(context):
    m = re.search(r"EPSG:(\d{4,5})", context)
    if not m or m.group(1) == "4326":
        return None
    from pyproj import Transformer
    tr = Transformer.from_crs(4326, int(m.group(1)), always_xy=True)
    from shapely.ops import transform
    return lambda g: transform(tr.transform, g), m.group(1)


def _list_field(word, lists):
    w = word.lower()
    w = SYN.get(w, w)
    return next((k for k in lists if k.lower() == w or k.lower().startswith(w[:5]) or w.startswith(k.lower()[:5])), None)


def f2(x, dec=2):
    return f"{x:,.{dec}f}"


def record_facts(question, context, sids, dec=2):
    """-> [(fact line, sid, locator, quote)]"""
    sid, d = _records(sids)
    if not d:
        return []
    from shapely.geometry import shape, Polygon, MultiPolygon
    q = question
    fn = tools.name(sid)
    ik = _idkey(d)
    if not ik:
        return []
    pj = _proj(context)
    P = pj[0] if pj else (lambda g: g)
    crs = f"EPSG:{pj[1]}" if pj else "source coordinates"
    gkeys = [k for k, v in d[0].items() if isinstance(v, dict) and v.get("type") in GEOM]
    pkey = next((k for k in gkeys if all((x.get(k) or {}).get("type") == "Point" for x in d)), None)       # marker
    skey = next((k for k in gkeys if k != pkey), None)                                                      # outline
    lists = [k for k in d[0] if any(isinstance(x.get(k), list) and x.get(k) and isinstance(x[k][0], dict) for x in d)]
    out = []
    add = lambda line, loc, quote, v="": out.append((line, sid, f"{fn}, {loc}", str(quote)[:120]) + ((v,) if v else ()))
    byid = {x[ik]: x for x in d}
    named = [i for i in byid if i in q]
    geo = {}
    for x in d:
        g = x.get(skey)
        if g and g.get("type") in ("Polygon", "MultiPolygon"):
            geo[x[ik]] = P(shape(g))

    def filled(g):
        polys = g.geoms if isinstance(g, MultiPolygon) else [g]
        from shapely.ops import unary_union
        return unary_union([Polygon(p.exterior) for p in polys])

    if re.search(r"how many (?:\w+ )?records|repeat|duplicate|before i import", q, re.I):
        ids = [x[ik] for x in d]
        add(f"{fn}: {len(d):,} records; {len(set(ids)):,} distinct {ik}; {ik} values that repeat: {len(ids) - len(set(ids))}.", ik, len(d))
    allq = not named or re.search(r"largest|total|average|mean|all supplied|every supplied|which (?:supplied )?buildings", q, re.I)
    if skey and allq and re.search(r"point|outline|polygon|footprint|measur|area|hectare|m²|square met", q, re.I):
        types = {}
        for x in d:
            types.setdefault((x.get(skey) or {}).get("type", "none"), []).append(x[ik])
        line = f"{skey} geometry types in {fn}: " + "; ".join(f"{k} {len(v)}" for k, v in sorted(types.items()))
        pts = types.get("Point", [])
        if pts and len(pts) <= 10:
            line += f"; records whose {skey} is only a Point (no outline to measure): {', '.join(pts)}"
        add(line + ".", skey, len(geo))
    if geo and re.search(r"footprint|area|hectare|m²|square met", q, re.I):
        areas = {i: g.area for i, g in geo.items()}
        tot = sum(areas.values())
        big = max(areas, key=areas.get)
        if allq: add(f"Footprints ({skey} polygons projected to {crs}, holes excluded): {len(areas)} of {len(d)} records have a polygon "
            f"({100 * len(areas) / len(d):.{dec}f}%; {len(d) - len(areas)} left out); total {f2(tot)} m² = {tot / 1e4:.5f} ha; mean {f2(tot / len(areas))} m² over "
            f"{len(areas)} polygons; largest {big} {f2(areas[big])} m².", skey, f2(tot))
        cap = re.search(r"(?:exactly )?two\b.*?(?:capped at|at most|no more than|up to|under)\s*([\d,]+(?:\.\d+)?)\s*m", q, re.I)
        if cap:
            c = float(cap.group(1).replace(",", ""))
            pairs = [(a + b, i, j) for (i, a), (j, b) in itertools.combinations(areas.items(), 2) if a + b <= c]
            if pairs:
                s, i, j = max(pairs)
                add(f"Largest pair of polygon footprints with combined area at most {f2(c)} m²: {i} ({f2(areas[i])} m²) + {j} ({f2(areas[j])} m²) = {f2(s)} m².", skey, f2(s))
        for i in named:
            if i in geo:
                g = geo[i]; fl = filled(g)
                add(f"{i} footprint ({crs}): {f2(g.area)} m² with holes excluded; {f2(fl.area)} m² with holes filled; hole area {f2(fl.area - g.area)} m².", f"{ik} = {i}", f2(g.area))
    for i in named:
        x = byid[i]
        line = f"{i} in {fn}: " + ", ".join(f"{k} {x[k]}" for k in x if not isinstance(x[k], (dict, list)) and k != ik)
        if pkey:
            lon, lat = x[pkey]["coordinates"][:2]
            line += f"; {pkey} (WGS84) longitude {lon}, latitude {lat}"
        if skey:
            line += f"; {skey} type {(x.get(skey) or {}).get('type')}"
        for k in lists:
            items = x.get(k) or []
            line += f"; {k}: {len(items)}"
            src = {}
            for it in items:
                src[it.get("source")] = src.get(it.get("source"), 0) + 1
            if any(s is not None for s in src):
                line += " (" + ", ".join(f"{s} {n}" for s, n in src.items()) + ")"
        add(line + ".", f"{ik} = {i}", i)
        for k in lists:
            items = x.get(k) or []
            if not items or not _asks(q, k):
                continue
            nulls = {c: sum(1 for it in items if it.get(c) in (None, "")) for c in dict.fromkeys(k2 for it in items for k2 in it)}
            miss = ", ".join(f"{n} with no {c}" for c, n in nulls.items() if n and len(c) > 2 and re.search(rf"\b{re.escape(c)}\b", q, re.I))
            ratio = next((c for c in items[0] if re.search(r"ratio|share|percent", c) and isinstance(items[0][c], (int, float))), None)
            if ratio:
                top = max(items, key=lambda it: it[ratio] or 0)
                s = sum(it[ratio] or 0 for it in items)
                line = (f"{i} {k}: {len(items)} links; largest {ratio} {top.get('id')} {100 * top[ratio]:.{dec}f}%; sum of {ratio} {100 * s:.{dec}f}%")
                if i in geo:
                    line += f"; footprint {f2(geo[i].area)} m² x (1 - {s:.4f}) = {f2(geo[i].area * (1 - s))} m² outside the listed {k}"
                for it in items:
                    if it.get("id") and str(it["id"]) in q:
                        line += f"; {it['id']}: {100 * it[ratio]:.{dec}f}% of the building"
                add(line + ".", f"{ik} = {i}, {k}", f"{100 * s:.{dec}f}%")
            elif len(items) <= 8:
                add(f"{i} {k}: " + "; ".join(", ".join(f"{c} {v}" for c, v in it.items() if v not in (None, "")) for it in items) + (f"; {miss}" if miss else "") + ".",
                    f"{ik} = {i}, {k}", len(items))
        fl = re.search(r"flatten", q, re.I) and [k for k in lists if re.search(k.replace("_", "[_ ]?"), q, re.I)]
        if fl and len(fl) == 2:
            a, b = (len(x.get(k) or []) for k in fl)
            add(f"{i}: flattening {fl[0]} ({a}) and {fl[1]} ({b}) and joining on {ik} gives {a} x {b} = {a * b} rows, all for 1 record.", f"{ik} = {i}", a * b)
    addr = next((k for k in lists if re.search(r"addr", k, re.I)), None)
    m = hits = None
    if addr:
        m = re.search(r"\b(\d{1,4})(?:\s+(?:BIS|TER))?\s+((?:Rue|Avenue|Boulevard|Place|Chemin|Allée|Impasse|Quai)(?:\s+(?:[A-ZÀ-Ý][\w'’-]*|du|de|des|la|le|les|d’|l’|d'|l')\b)+)", q)
        if m:
            words = set(re.findall(r"\w{3,}", m.group(2).lower()))
            hits = []
            for x in d:
                for it in x.get(addr) or []:
                    st = " ".join(str(it.get(c) or "") for c in it if re.search(r"street", c)).lower()
                    if str(it.get("street_number")) == m.group(1) and words <= set(re.findall(r"\w{3,}", st)):
                        hits.append((x[ik], it.get("id"), it.get("street_rep")))
            if hits:
                add(f"Address links to {m.group(1)} {m.group(2).strip()}: " + "; ".join(f"{i} via address {a}" + (f" ({r})" if r else "") for i, a, r in hits)
                    + f"; {len({h[0] for h in hits})} distinct records.", addr, len(hits),
                    ("Yes" if len({h[0] for h in hits}) == 1 else "No") if re.search(r"\b(?:linked|belong|point|refer)\w* to the same\b|\bthe same (?:RNB )?building\b", q, re.I) else "")
                # "Are 281 and 281 BIS ... linked to the same RNB building?" was led "No." with one building (108e75f2)
    if addr and not named and m and hits and re.search(r"apart|distance|overlap|gap", q, re.I):
        named = list(dict.fromkeys(h[0] for h in hits))
    if pkey and pj and named and (re.search(r"closest|nearest|distance|apart|within|inside|gap", q, re.I) or (len(named) > 1 and re.search(r"overlap", q, re.I))):
        pts = {x[ik]: P(shape(x[pkey])) for x in d}
        a = named[0]
        if len(named) >= 2:
            b = named[1]
            line = f"{a} to {b} ({crs}): marker-to-marker distance {f2(pts[a].distance(pts[b]))} m"
            if a in geo and b in geo:
                line += f"; shortest gap between their {skey} geometries {f2(geo[a].distance(geo[b]))} m; overlap {f2(geo[a].intersection(geo[b]).area)} m²"
            add(line + ".", pkey, f2(pts[a].distance(pts[b])))
        else:
            dist = sorted((pts[a].distance(p), i) for i, p in pts.items() if i != a)
            lim = re.search(r"([\d,]+(?:\.\d+)?)\s*(?:metres|meters|m)\b", q)
            if lim:
                L = float(lim.group(1).replace(",", ""))
                ins = [(dd, i) for dd, i in dist if dd <= L]
                add(f"Markers within {f2(L)} m of {a} ({crs}, straight line): {len(ins)}" + (": " + "; ".join(f"{i} {f2(dd)} m" for dd, i in ins[:15]) if ins else "") + ".", pkey, len(ins))
            else:
                add(f"Nearest other marker to {a} ({crs}, straight line): {dist[0][1]} at {f2(dist[0][0])} m; next {dist[1][1]} at {f2(dist[1][0])} m.", pkey, f2(dist[0][0]))
    if addr:
        if not named and re.search(r"no address|missing|without|more than one address|distinct address|postal|zip|letter", q, re.I):
            n0 = sum(1 for x in d if not x.get(addr))
            items = [it for x in d for it in x.get(addr) or []]
            keys = list(dict.fromkeys(k2 for it in items for k2 in it))
            line = f"{addr} in {fn}: {n0} records with no {addr}; {len(items)} {addr} rows; {len({it.get('id') for it in items})} distinct {addr} ids"
            for c in keys:
                if (len(c) > 2 and re.search(rf"\b{re.escape(c)}\b", q, re.I)) or (c.endswith("zipcode") and re.search(r"postal|zip", q, re.I)) or (c.endswith("insee_code") and re.search(r"insee|commune", q, re.I)):
                    miss = sum(1 for x in d if x.get(addr) and any(it.get(c) in (None, "") for it in x[addr]))
                    vals = sorted({str(it.get(c)) for it in items if it.get(c) not in (None, "")})
                    line += f"; records with {addr} but at least one missing {c}: {miss}" + (f"; nonblank {c} values: {', '.join(vals[:12])}" if len(vals) <= 12 else "")
            multi = [x for x in d if len(x.get(addr) or []) > 1]
            line += f"; records with more than one {addr} link: {len(multi)}, holding {sum(len(x[addr]) for x in multi)} links"
            add(line + ".", addr, n0)
            rate = re.search(r"([\d.]+)\s*per building plus\s*[€$£]?\s*([\d.]+)\s*for each", q, re.I) or re.search(r"[€$£]\s*([\d.]+) per building plus [€$£]\s*([\d.]+) for each", q, re.I)
            if rate and multi:
                a, b = float(rate.group(1)), float(rate.group(2)); L = sum(len(x[addr]) for x in multi)
                add(f"{len(multi)} buildings x {a:g} + {L} links x {b:g} = {f2(len(multi) * a + L * b)}.", addr, f2(len(multi) * a + L * b))
            per = re.search(r"[€$£]\s*([\d.]+)\s*per (?:letter|item|address)", q, re.I)
            if per:
                v = float(per.group(1)); nd = len({it.get('id') for it in items})
                add(f"One per distinct {addr} id: {nd} x {v:g} = {f2(nd * v)}; one per {addr} row: {len(items)} x {v:g} = {f2(len(items) * v)}; saving {f2((len(items) - nd) * v)}.", addr, f2(nd * v))
    pct = re.search(r"(\d+(?:\.\d+)?)\s*% of (?:its )?(?:projected )?footprint", q, re.I)
    per_m2 = re.search(r"([\d.]+)\s*(\w+) per (?:usable )?square met", q, re.I)
    if pct and per_m2 and named and named[0] in geo:
        A = geo[named[0]].area; u = A * float(pct.group(1)) / 100; cap = u * float(per_m2.group(1))
        line = f"{named[0]}: footprint {f2(A)} m² x {pct.group(1)}% = {f2(u)} m² usable; x {per_m2.group(1)} {per_m2.group(2)} per m² = {f2(cap)} {per_m2.group(2)}"
        y = re.search(rf"([\d,.]+)\s*(\w+) per {re.escape(per_m2.group(2))}", q, re.I)
        if y:
            line += f"; x {y.group(1)} {y.group(2)} per {per_m2.group(2)} = {f2(cap * float(y.group(1).replace(',', '')))} {y.group(2)} a year"
        add(line + ".", f"{ik} = {named[0]}", f2(cap))
    xk = next((k for k in lists if re.search(r"ext", k)), None)
    ext = re.search(r"external reference but no", q, re.I)
    if ext and xk:
        norm = lambda s: re.sub(r"\W", "", s.lower())
        srcs = {norm(it.get("source", "")) for x in d for it in x.get(xk) or []}
        nq = [(norm(q[:ext.start()]).rfind(sname), sname) for sname in srcs]
        aft = [(norm(q[ext.end():]).find(sname), sname) for sname in srcs]
        a = max((p, sname) for p, sname in nq)[1] if any(p >= 0 for p, _ in nq) else ""
        b = min((p, sname) for p, sname in aft if p >= 0)[1] if any(p >= 0 for p, _ in aft) else ""
        ids = [x[ik] for x in d if any(norm(it.get("source", "")) == a for it in x.get(xk) or []) and not any(norm(it.get("source", "")) == b for it in x.get(xk) or [])]
        add(f"Records with a {a} {xk} link but no {b} link: {len(ids)}" + (f": {', '.join(ids[:20])}" if ids else "") + ".", xk, len(ids))
    cond = re.findall(r"(?:over|more than|above|at least|under|below|fewer than)\s+([\d,]+(?:\.\d+)?|two|three|one)\s*(m²|m2|square met\w*|\w+)?(?:\s+(\w+))?", q, re.I)
    if len(cond) >= 2 and re.search(r"keep|satisfy|shortlist|which", q, re.I):
        num = {"one": 1, "two": 2, "three": 3}
        tests = []
        for (v, u, w), mm in zip(cond, re.finditer(r"(over|more than|above|at least|under|below|fewer than)\s+", q, re.I)):
            val = float(num.get(v.lower(), str(v).replace(",", "")) if v.lower() in num else v.replace(",", ""))
            op = mm.group(1).lower()
            if re.match(r"m²|m2|square", u or "", re.I) or re.search(r"area\s+$", q[max(0, mm.start() - 25):mm.start()], re.I):
                tests.append((f"footprint {op} {val:g} m²", lambda x, val=val, op=op: x[ik] in geo and _cmp(geo[x[ik]].area, op, val)))
            else:
                k = _list_field(u or w or "", lists)
                if k:
                    tests.append((f"{k} {op} {val:g}", lambda x, val=val, op=op, k=k: _cmp(len(x.get(k) or []), op, val)))
        if len(tests) >= 2:
            ok = [x[ik] for x in d if all(t(x) for _, t in tests)]
            add(f"Records with {' and '.join(n for n, _ in tests)}: {len(ok)}" + (f": {', '.join(ok)}" if ok else "") + ".", ik, len(ok))
    return out


def _cmp(a, op, v):
    return {"over": a > v, "more than": a > v, "above": a > v, "at least": a >= v, "under": a < v, "below": a < v, "fewer than": a < v}[op]


def _asks(q, k):
    """Does the question ask about list field k (addresses, ext_ids, plots)?"""
    words = {"addresses": r"address|ban_id|postal|street", "ext_ids": r"external|ext_ids|bd ?topo|bdnb|created_at|reference|source version",
             "plots": r"parcel|plot|cover|built on"}
    return bool(re.search(words.get(k, re.escape(k)), q, re.I))
