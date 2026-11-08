"""CityJSON feature pages (3DBAG API responses): distinct Building identifiers against the page counters, a focus
building's attributes, its LoD 2.2 roof area from the decoded mesh (exterior-ring vector area minus interior rings)
against the published flat and sloping roof attributes and against its top-down area, closed-solid volumes per LoD,
and a roof screen on the faces' own tilt and azimuth attributes with panel coverage and rating (11 Test rows; v14
said 'no data provided' for every geometry question).
"""
import json
import re

import numpy as np

import tools


def _pages(sids):
    out = []
    for sid in sids:
        if not tools.name(sid).lower().endswith(".json"):
            continue
        try:
            d = json.loads(tools.path(sid).read_text())
        except Exception:
            continue
        if isinstance(d, dict) and d.get("type") == "FeatureCollection" and d.get("metadata", {}).get("type") == "CityJSON":
            out.append((sid, d))
    return out


def _ring_vec(P):
    """Newell vector area of a closed ring (n x 3): 0.5 * sum of cross products; |v| = area, |v_z| = top-down area."""
    return 0.5 * np.cross(P, np.roll(P, -1, axis=0)).sum(axis=0)


def _buildings(pages):
    """{building id: {'attrs', 'parts': [(geometry, vertices)]}} across pages (each feature carries its own vertices)."""
    out = {}
    for _, d in pages:
        tr = d["metadata"]["transform"]
        sc, tl = np.array(tr["scale"]), np.array(tr["translate"])
        for f in d.get("features", []):
            V = np.array(f["vertices"], float) * sc + tl
            if any(o["type"] == "Building" and oid in out and out[oid]["parts"] for oid, o in f["CityObjects"].items()):
                for oid, o in f["CityObjects"].items():           # the same building on a second page: count it once
                    if o["type"] == "Building":
                        out[oid]["pages"] += 1
                continue
            for oid, o in f["CityObjects"].items():
                if o["type"] == "Building":
                    b = out.setdefault(oid, {"attrs": o.get("attributes", {}), "parts": [], "pages": 0})
                    b["pages"] += 1
                elif o["type"] == "BuildingPart":
                    for p in o.get("parents", []):
                        out.setdefault(p, {"attrs": {}, "parts": [], "pages": 0})["parts"] += [(g, V) for g in o.get("geometry", [])]
    return out


def _faces(geom, V):
    """[(semantic surface dict, [ring arrays])] of a Solid's outer shell (or a MultiSurface)."""
    sem = geom.get("semantics", {})
    surfs, vals = sem.get("surfaces", []), sem.get("values")
    shells = geom["boundaries"] if geom["type"] == "Solid" else [geom["boundaries"]]
    out = []
    for si, shell in enumerate(shells):
        for fi, face in enumerate(shell):
            k = None
            if vals is not None:
                k = vals[si][fi] if geom["type"] == "Solid" else vals[fi]
            out.append((surfs[k] if k is not None and k < len(surfs) else {}, [V[r] for r in face]))
    return out


def _volume(geom, V):
    vol = 0.0
    for _, rings in _faces(geom, V):
        for R in rings:                                   # interior rings run the other way, so their fans subtract
            for i in range(1, len(R) - 1):
                vol += np.dot(R[0], np.cross(R[i], R[i + 1])) / 6
    return abs(vol)


def _area(rings):
    """Exterior-ring vector area minus interior-ring areas; top-down area the same way on the z component."""
    v = [_ring_vec(R) for R in rings]
    return np.linalg.norm(v[0]) - sum(np.linalg.norm(x) for x in v[1:]), abs(v[0][2]) - sum(abs(x[2]) for x in v[1:])


def cityjson_facts(question, context, sids, dec=1):
    """-> [(fact line, sid, locator, quote)]"""
    pages = _pages(sids)
    if not pages:
        return []
    q = question
    out = []
    add = lambda line, sid, loc, quote: out.append((line, sid, loc, str(quote)[:120]))
    B = _buildings(pages)
    s0 = pages[0][0]
    if re.search(r"how many (?:different )?buildings|counters|complete|distinct building|downloaded", q, re.I):
        parts = []
        for sid, d in pages:
            ids = [o for f in d.get("features", []) for o, x in f["CityObjects"].items() if x["type"] == "Building"]
            parts.append(f"{tools.name(sid)}: numberMatched {d.get('numberMatched')}, numberReturned {d.get('numberReturned')}, {len(d.get('features', []))} features, "
                         f"Building ids {', '.join(i.split('.')[-1] for i in ids)}" + (f", next link {'present' if any(l.get('rel') == 'next' for l in d.get('links', [])) else 'absent'}"))
        add("; ".join(parts) + f"; distinct Building identifiers across the pages: {len(B)}.", s0, "both pages, features", len(B))
    focus = re.search(r"Focus building: (\S+?)\.?(?:\s|$)", context)
    ids = [focus.group(1)] if focus else []
    ids += [b for b in B if b.split(".")[-1] in q and b not in ids]
    for bid in ids:
        if bid not in B:
            continue
        b = B[bid]; a = b["attrs"]
        keys = [k for k in a if re.search(r"opp|volume|bouwjaar|datum|date|h_nok|dak_type|status|documentnummer|voorkomen", k, re.I)]
        add(f"{bid} attributes: " + "; ".join(f"{k} {a[k]}" for k in keys) + ".", s0, f"{bid}, attributes", bid)
        g22 = [(g, V) for g, V in b["parts"] if str(g.get("lod")) == "2.2"]
        if g22 and re.search(r"roof|top-down|surface", q, re.I):
            full = proj = 0.0
            for g, V in g22:
                for s, rings in _faces(g, V):
                    if s.get("type") == "RoofSurface":
                        a3, ap = _area(rings); full += a3; proj += ap
            plat, schuin = a.get("b3_opp_dak_plat"), a.get("b3_opp_dak_schuin")
            line = f"{bid} LoD 2.2 roof faces: mesh surface area {full:,.{dec}f} m²; top-down (projected) area {proj:,.{dec}f} m²; the top-down area misses {full - proj:,.{dec}f} m², {100 * (full - proj) / full:.{dec}f}% of the mesh area"
            if plat is not None and schuin is not None:
                line += f"; published b3_opp_dak_plat {plat} + b3_opp_dak_schuin {schuin} = {plat + schuin:,.2f} m² (difference from the mesh {full - plat - schuin:+,.{dec}f} m²)"
            add(line + ".", s0, f"{bid}, LoD 2.2 RoofSurface", f"{full:.{dec}f}")
        if re.search(r"volume", q, re.I):
            vols = {}
            for g, V in b["parts"]:
                if g["type"] == "Solid":
                    vols[str(g.get("lod"))] = vols.get(str(g.get("lod")), 0) + _volume(g, V)
            if vols:
                line = f"{bid} closed-solid volumes from the decoded coordinates: " + "; ".join(f"LoD {k} {v:,.{dec}f} m³" for k, v in sorted(vols.items()))
                if "1.2" in vols and "2.2" in vols:
                    line += f"; LoD 2.2 is {vols['1.2'] - vols['2.2']:,.{dec}f} m³ smaller than LoD 1.2, {100 * (vols['1.2'] - vols['2.2']) / vols['1.2']:.{dec}f}% of LoD 1.2"
                pv = {k: a[k] for k in a if "volume" in k}
                if pv:
                    line += "; precomputed " + ", ".join(f"{k} {v}" for k, v in pv.items())
                add(line + ".", s0, f"{bid}, Solid", f"{vols.get('2.2', 0):.{dec}f}")
    tilt = re.search(r"b3_hellingshoek (\d+)°\s*[–-]\s*(\d+)°", context)
    azi = re.search(r"b3_azimut (\d+)°\s*[–-]\s*(\d+)°", context)
    if tilt and azi and re.search(r"screen|roof area|capacity|panel", q, re.I):
        cov = re.search(r"coverage is (\d+(?:\.\d+)?)%", context); wp = re.search(r"(\d+(?:\.\d+)?) Wp/m²", context)
        t0, t1, a0, a1 = map(float, (*tilt.groups(), *azi.groups()))
        tot = 0.0; per = []
        for bid, b in B.items():
            s = 0.0
            for g, V in b["parts"]:
                if str(g.get("lod")) != "2.2":
                    continue
                for sm, rings in _faces(g, V):
                    h, z = sm.get("b3_hellingshoek"), sm.get("b3_azimut")
                    if sm.get("type") == "RoofSurface" and h is not None and z is not None and t0 <= h <= t1 and a0 <= z <= a1:
                        s += _area(rings)[0]
            per.append((bid.split(".")[-1], s)); tot += s
        line = f"Roof faces with b3_hellingshoek {t0:g}-{t1:g}° and b3_azimut {a0:g}-{a1:g}° (inclusive), LoD 2.2, {len(B)} distinct buildings: " + ", ".join(f"{i} {v:,.2f} m²" for i, v in per) + f"; total {tot:,.2f} m²"
        if cov and wp:
            kwp = tot * float(cov.group(1)) / 100 * float(wp.group(1)) / 1000
            line += f"; x {cov.group(1)}% panel coverage x {wp.group(1)} Wp/m² = {kwp:,.2f} kWp"
        add(line + ".", s0, "LoD 2.2 RoofSurface semantics", f"{tot:.2f}")
    return out
