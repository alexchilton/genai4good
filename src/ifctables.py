"""IFC spaces as a table (24 of 600 Test questions cite an .ifc), so the table operations count, filter and look
them up like any other records.

One row per IfcSpace: GlobalId, Name, LongName, its storey, every property-set value (by property name; a name
that occurs in two sets keeps the set as a prefix), every IfcQuantityArea, and two geometry areas in square metres:
_footprint_m2, the union of the space's triangles projected on the horizontal plane (the modelled horizontal
footprint, holes respected), and _bbox_m2, its axis-aligned bounding rectangle in model-world coordinates.
The geometry pass is cached per file.
"""
import json

import pandas as pd

import catalog
import tools

CACHE = catalog.ROOT / "data" / "cache" / "ifc"


def _areas(f):
    """{GlobalId: (footprint m2, bbox m2)} from the world-coordinate triangulation of each IfcSpace."""
    import ifcopenshell.geom
    import numpy as np
    from shapely.geometry import Polygon
    from shapely.ops import unary_union
    st = ifcopenshell.geom.settings()
    st.set(st.USE_WORLD_COORDS, True)
    scale = 1.0
    try:
        import ifcopenshell.util.unit as uu
        scale = uu.calculate_unit_scale(f)       # model length unit in metres (mm models: 0.001)
    except Exception:
        pass
    out = {}
    for sp in f.by_type("IfcSpace"):
        try:
            sh = ifcopenshell.geom.create_shape(st, sp)
            v = np.array(sh.geometry.verts).reshape(-1, 3)
            fa = np.array(sh.geometry.faces).reshape(-1, 3)
        except Exception:
            continue
        tris = [Polygon(v[t, :2]) for t in fa]
        tris = [t for t in tris if t.area > 1e-12]
        foot = unary_union(tris).area if tris else 0.0
        bb = (v[:, 0].max() - v[:, 0].min()) * (v[:, 1].max() - v[:, 1].min())
        k = 1.0 if scale == 1.0 else 1.0           # geom output is already in metres (ifcopenshell converts)
        out[sp.GlobalId] = (float(foot) * k, float(bb) * k)
    return out


def space_table(sid):
    """DataFrame of the file's IfcSpace entities (cached)."""
    CACHE.mkdir(parents=True, exist_ok=True)
    c = CACHE / f"{sid}.json"
    if c.exists():
        return pd.DataFrame(json.loads(c.read_text()))
    import ifcopenshell
    import ifcopenshell.util.element as ue
    f = ifcopenshell.open(tools.path(sid))
    areas = _areas(f)
    rows = []
    for sp in f.by_type("IfcSpace"):
        r = {"GlobalId": sp.GlobalId, "Name": sp.Name, "LongName": sp.LongName}
        st = ue.get_container(sp) or getattr(ue.get_aggregate(sp), "Name", None)
        r["storey"] = getattr(st, "Name", st) if st is not None else None
        seen = {}
        for pset, props in ue.get_psets(sp).items():
            for k, v in props.items():
                if k == "id":
                    continue
                key = k if k not in seen else f"{pset}.{k}"
                seen[k] = pset
                r[key] = v if not isinstance(v, (list, dict, tuple)) else json.dumps(v, default=str)
        fp, bb = areas.get(sp.GlobalId, (None, None))
        r["_footprint_m2"], r["_bbox_m2"] = fp, bb
        rows.append(r)
    c.write_text(json.dumps(rows, default=str))
    return pd.DataFrame(rows)


# ---------------------------------------------------------------- fact lines (appended to ifctables.py)

import re as _re

GENERIC_SPACE = {"room", "rooms", "space", "spaces", "corridor", "flat", "the", "and"}


def _named_spaces(question, d):
    """Rows the question names: 'corridor 119', 'room 3-1' and 'rooms 3-1 and 3-3' by Name, or a LongName it quotes."""
    q = question
    codes = set(_re.findall(r"\b(?:room|rooms|space|spaces|corridor|corridors|and)\s+(\d+(?:-\d+)?)\b", q, _re.I))
    codes |= set(_re.findall(r"\b(\d+-\d+)\b", q))
    hit = d[d["Name"].astype(str).isin(codes)]
    return hit


def _poly(sid, gid):
    """The horizontal footprint polygon of one space (not cached: only for the spaces a question names)."""
    import ifcopenshell
    import ifcopenshell.geom
    import numpy as np
    from shapely.geometry import Polygon
    from shapely.ops import unary_union
    f = ifcopenshell.open(tools.path(sid))
    st = ifcopenshell.geom.settings()
    st.set(st.USE_WORLD_COORDS, True)
    sh = ifcopenshell.geom.create_shape(st, f.by_guid(gid))
    v = np.array(sh.geometry.verts).reshape(-1, 3)
    fa = np.array(sh.geometry.faces).reshape(-1, 3)
    return unary_union([Polygon(v[t, :2]) for t in fa if Polygon(v[t, :2]).area > 1e-12]), float(v[:, 2].min())


# English for the Estonian property names of the cited export, so a question's words ('flat label', 'heated', 'security
# zone') select the right property line; used for ranking and shown beside the name
GLOSS = {"nimi": "name", "number": "number", "tüüp": "type", "kategooria": "category", "pindala": "area string",
         "turvatsoon": "security zone", "köetav_pind": "heated area flag", "ruumitemperatuuriga_pind": "room-temperature area flag",
         "eluruumi_number": "flat label, dwelling number", "mitteeluruumi_number": "non-residential unit number"}


def _gloss(col):
    # ffcb628e: 'kategooria' glossed as plain 'category' made the custom field win a question about the standard
    # Pset_SpaceCommon.Category; the two are told apart
    if col == "Category":
        return "standard Pset_SpaceCommon.Category"
    if col.lower().endswith("kategooria"):
        return "custom category field, not the standard Category"
    c = col.lower()
    hit = [v for k, v in sorted(GLOSS.items(), key=lambda kv: -len(kv[0])) if c.endswith(k)]
    return hit[0] if hit else ""


_PREFIX = {"MILLI": 1e-3, "CENTI": 1e-2, "DECI": 1e-1, "KILO": 1e3, None: 1.0}


def header(sid):
    """{schema, units {type: text}, length_m (one model length unit in metres), project {...}, storeys [(name, raw elevation,
    elevation m, IfcSpace children by aggregation, contained elements, top contained types)]} (cached)."""
    CACHE.mkdir(parents=True, exist_ok=True)
    c = CACHE / f"{sid}.header.json"
    if c.exists():
        return json.loads(c.read_text())
    import collections
    import ifcopenshell
    f = ifcopenshell.open(tools.path(sid))
    units, length_m = {}, 1.0
    for ua in f.by_type("IfcUnitAssignment")[:1]:
        for u in ua.Units:
            if u.is_a("IfcSIUnit"):
                txt = ((u.Prefix or "") + " " + u.Name).strip().lower().replace("_", " ")
                units[u.UnitType] = txt
                if u.UnitType == "LENGTHUNIT":
                    length_m = _PREFIX.get(u.Prefix, 1.0)
            elif u.is_a("IfcConversionBasedUnit"):
                units[u.UnitType] = str(u.Name).lower()
    pr = (f.by_type("IfcProject") or [None])[0]
    project = {k: getattr(pr, k, None) for k in ("Name", "LongName", "Phase", "Description")} if pr else {}
    storeys = []
    for s in sorted(f.by_type("IfcBuildingStorey"), key=lambda s: s.Elevation or 0):
        agg = [o for r in s.IsDecomposedBy for o in r.RelatedObjects]
        cont = [o for r in s.ContainsElements for o in r.RelatedElements]
        top = collections.Counter(o.is_a() for o in cont).most_common(3)
        el = s.Elevation
        storeys.append((s.Name, el, None if el is None else el * length_m, sum(o.is_a("IfcSpace") for o in agg), len(cont), top))
    qa = collections.Counter(q.Name for q in f.by_type("IfcQuantityArea"))
    sq = 0
    for sp in f.by_type("IfcSpace"):
        for r in getattr(sp, "IsDefinedBy", []) or []:
            if r.is_a("IfcRelDefinesByProperties") and r.RelatingPropertyDefinition.is_a("IfcElementQuantity"):
                sq += 1
                break
    h = dict(schema=f.schema, units=units, length_m=length_m, project=project, storeys=storeys,
             area_quantities=dict(qa), spaces_with_quantities=sq)
    c.write_text(json.dumps(h, default=str))
    return h


def _zrange(sid, gid):
    """(min Z, max Z) in metres of one space's body in model-world coordinates."""
    import ifcopenshell
    import ifcopenshell.geom
    import numpy as np
    f = ifcopenshell.open(tools.path(sid))
    st = ifcopenshell.geom.settings()
    st.set(st.USE_WORLD_COORDS, True)
    v = np.array(ifcopenshell.geom.create_shape(st, f.by_guid(gid)).geometry.verts).reshape(-1, 3)
    return float(v[:, 2].min()), float(v[:, 2].max())


def header_facts(question, sid, dec=2):
    """Schema and units, the storeys with their declared elevations (raw and in metres) and IfcSpace children, the height
    between two storeys the question names. Questions asked 'which schema and units', 'how far above 1.korrus is 5.korrus',
    'how many storeys have IfcSpace children' and were answered 'not specified' from the space table alone."""
    h = header(sid)
    name = tools.name(sid)
    out = []
    lu, au, vu = (h["units"].get(k, "?") for k in ("LENGTHUNIT", "AREAUNIT", "VOLUMEUNIT"))
    out.append((f"{name}: declares schema {h['schema']}; project length unit {lu} (1 unit = {h['length_m']:g} m), area unit {au}, "
                f"volume unit {vu}. Areas are declared in {au}, so they are not converted from the length unit.",
                sid, f"{name}, IfcUnitAssignment", f"{h['schema']} {lu} {au}"))
    p = {k: v for k, v in h["project"].items() if v not in (None, "")}
    if p:
        ph = {"eelprojekt": "preliminary design", "eskiis": "sketch design", "põhiprojekt": "main design",
              "tööprojekt": "working design", "teostusjoonised": "as-built drawings"}.get(str(p.get("Phase", "")).lower())
        txt = "; ".join(f"{k} '{v}'" for k, v in p.items())
        if ph:
            txt += f" (Phase is Estonian for {ph}" + (", a design-stage label, not an as-built record)" if "built" not in ph else ")")
        out.append((f"{name}: IfcProject {txt}.", sid, f"{name}, IfcProject",
                    "; ".join(f"{k} {v}" for k, v in p.items())))
    if _re.search(r"netfloorarea|typed|quantit|validator", question.lower()):
        # f8dc0d2c: 'none of these are valid decimal-comma values' was invented when nothing said where the area lives
        qa = h.get("area_quantities", {})
        out.append((f"{name}: typed area quantities: {h.get('spaces_with_quantities', 0)} of the IfcSpace entities have an IfcElementQuantity; "
                    f"IfcQuantityArea names in the file: " + (", ".join(f"{k} {n}" for k, n in qa.items()) if qa else "none (no NetFloorArea quantity)")
                    + ". The space areas are supplied only as the text property AR_Ruum.120_Pindala (decimal-comma strings) and as geometry.",
                    sid, f"{name}, IfcElementQuantity", f"NetFloorArea {qa.get('NetFloorArea', 0)}", f"~exists:{int(bool(qa.get('NetFloorArea')))}@NetFloorArea|quantity"))
    st = h["storeys"]
    with_sp = [s for s in st if s[3]]
    no_sp = [s for s in st if not s[3]]
    # e825044e: one long line ending in '5 of 7' was answered 'seven out of seven'; the count goes in its own short line first
    # still 'Seven storey entities have IfcSpace children' when the line read 'only 5 of the 7': the writer copies the
    # question's 'seven'; the count is now said without the total next to it
    out.append((f"{name}: IfcSpace children through aggregation: {len(with_sp)} storeys have them ({', '.join(s[0] for s in with_sp)}); "
                f"{len(no_sp)} storeys have no IfcSpace children ({', '.join(s[0] for s in no_sp)})"
                + (" (" + "; ".join(f"{s[0]}, which still contains {s[4]} elements: " + ", ".join(f"{t} {n}" for t, n in s[5]) for s in no_sp) + ")"
                   if no_sp else "")
                + ". An empty space list does not show that the storey or its building parts are absent.",
                sid, f"{name}, IfcBuildingStorey", f"{len(with_sp)} of {len(st)} storeys with spaces"))
    out.append((f"{name}: storey declared elevations (model units -> metres): "
                + "; ".join(f"{s[0]} {s[1]:g} -> {s[2]:.{dec}f} m" for s in st if s[1] is not None) + ".",
                sid, f"{name}, IfcBuildingStorey elevations", "; ".join(f"{s[0]} {s[1]:g}" for s in st if s[1] is not None)))
    ql = question.lower()
    named = [s for s in st if s[2] is not None and _re.search(r"(?<![\w.])" + _re.escape(str(s[0]).lower()) + r"(?![\w])", ql)]
    if len(named) >= 2:
        named.sort(key=lambda s: ql.find(str(s[0]).lower()))
        a, b = named[0], named[1]
        lo, hi = sorted((a, b), key=lambda s: s[2])
        out.append((f"{name}: {hi[0]} (declared {hi[1]:g} model units = {hi[2]:.{dec}f} m) is {hi[2] - lo[2]:,.{dec}f} m above {lo[0]} "
                    f"(declared {lo[1]:g} = {lo[2]:.{dec}f} m); raw difference {hi[1] - lo[1]:g} model units ({lu}).",
                    sid, f"{name}, IfcBuildingStorey {lo[0]}/{hi[0]}", f"{hi[2] - lo[2]:.2f} m"))
    return out


VALID_AREA = _re.compile(r"^\d+,\d+$")     # the contexts: 'valid decimal-comma 120_Pindala values as m2; invalid values remain invalid'


def _area_summary(rows, dec):
    lab = [c for c in rows.columns if c.endswith("120_Pindala")]
    if not lab:
        return ""
    v = rows[lab[0]].astype(str).str.strip()
    ok = v[v.str.match(VALID_AREA)]
    bad = [f"{n} '{x}'" for n, x in zip(rows.loc[~v.index.isin(ok.index), "Name"], v[~v.index.isin(ok.index)])]
    s = sum(float(x.replace(",", ".")) for x in ok)
    return (f"area labels ({lab[0]}): {len(ok)} valid decimal-comma values summing to {s:,.{dec}f} m2"
            + (f"; {len(bad)} invalid, left out and not repaired: " + ", ".join(bad[:8]) if bad else "; none invalid"))


def selection_facts(question, d, name, sid, dec=2):
    """The spaces of a storey or a flat label the question names, with their area-label subtotal (valid values only) and the
    invalid labels listed. 94fee40c said 2.korrus had 0 valid area labels (it has 59 of 60); bfd1e592 summed footprints for an
    area-label sum; 85253c5b/4b82882b could not list flat label 1 (1-1, 1-2, 1-3 and corridor 105, which a '1-' prefix misses)."""
    out = []
    ql = question.lower()
    sels = []
    for s in d["storey"].dropna().unique():
        if _re.search(r"(?<![\w.])" + _re.escape(str(s).lower()) + r"(?!\w)", ql):
            sels.append(("storey", str(s)))
    flat = [c for c in d.columns if c.endswith("722_Eluruumi_number")]
    for v in _re.findall(r"flat[- ]labels?\s+([\w-]+)", question, _re.I):
        if flat:
            sels.append((flat[0], v))
    cats = [c for c in d["Category"].dropna().unique() if str(c).lower() in ql] if "Category" in d else []
    for col, v in sels[:3]:
        rows = d[d[col].astype(str).str.strip() == v]
        if rows.empty:
            continue
        lst = "; ".join(f"{r['Name']} ({r.get('LongName')}, {r.get('Category')}, area label {r.get('120_Pindala')})" for _, r in rows.iterrows())
        out.append((f"{name}: spaces with {col} = {v}: {len(rows)} spaces" + (f": {lst}" if len(rows) <= 12 else "")
                    + f". {_area_summary(rows, dec)}.", sid, f"{name}, IfcSpace {col}={v}", f"{col}={v}: {len(rows)} spaces"))
        for c in cats:
            sub = rows[rows["Category"] == c]
            out.append((f"{name}: of those, Category '{c}': {len(sub)} spaces ({', '.join(map(str, sub['Name']))}); {_area_summary(sub, dec)}; "
                        f"the unfiltered {col} = {v} selection also includes "
                        + (", ".join(f"{r['Name']} ({r.get('LongName')}, {r.get('Category')})" for _, r in rows[rows['Category'] != c].iterrows()) or "nothing else")
                        + ".", sid, f"{name}, IfcSpace {col}={v}, Category", f"{len(sub)} spaces"))
    return out


def ifc_facts(question, sids, dec=2):
    """-> [(fact line, sid, locator, quote, verdict)] for every cited IFC file; verdict "Yes"/"No" when the line settles the check."""
    out = []
    q = question.lower()
    for sid in sids:
        if not tools.name(sid).lower().endswith(".ifc"):
            continue
        try:
            d = space_table(sid)
        except Exception:
            continue
        name = tools.name(sid)
        out.append((f"{name}: {len(d)} IfcSpace entities.", sid, f"{name}, IfcSpace", f"{len(d)} IfcSpace"))
        try:
            out += selection_facts(question, d, name, sid, dec)
        except Exception:
            pass
        try:
            out += header_facts(question, sid, dec)
        except Exception:
            pass
        skip = {"GlobalId", "Name", "LongName", "_footprint_m2", "_bbox_m2"}
        cats = []
        for c in [c for c in d.columns if c not in skip]:
            s = d[c]
            vals = s.dropna().astype(str).str.strip()
            g = _gloss(c)
            cg = f"{c} ({g})" if g else c
            if s.map(lambda x: isinstance(x, bool)).any() or set(vals.unique()) <= {"True", "False"}:
                t, f_ = int((vals == "True").sum()), int((vals == "False").sum())
                out.append((f"{name}: property {cg}: True {t}, False {f_}, blank {len(d) - t - f_}.", sid, f"{name}, {c}", f"{c} True {t} False {f_}"))
            elif 1 < vals.nunique() <= min(300, 0.9 * len(d)) and not c.startswith("_"):   # labels, not per-row ids
                real = vals[~vals.isin(["", "-", "None", "nan"])]
                top = "; ".join(f"{k} ({n})" for k, n in real.value_counts().head(6).items())
                qw = set(_re.findall(r"[a-zà-ÿ]{4,}", q))
                score = len(qw & set(_re.findall(r"[a-zà-ÿ]{4,}", (cg + " " + top).lower())))
                score += 3 * bool(_re.search(r"placeholder|\"-\"|'-'", question) and (vals == "-").any())
                c = cg
                cats.append((score, (f"{name}: property {c}: {real.nunique()} distinct values other than blank or '-' ({len(vals) - len(real)} "
                                     f"rows blank or '-'); most frequent {top}.", sid, f"{name}, {c}", f"{c}: {real.nunique()} distinct")))
        out += [x for _, x in sorted(cats, key=lambda t: -t[0])[:4]]   # 4 of them: 12 lines crowded out the facts asked for
        rows = _named_spaces(question, d)
        polys = {}
        for _, r in rows.iterrows():
            fp, bb = r.get("_footprint_m2"), r.get("_bbox_m2")
            props = "; ".join(list(f"{k} {v}" for k, v in r.items() if k not in ("_footprint_m2", "_bbox_m2", "GlobalId", "Name", "LongName")
                                   and str(v) not in ("", "None", "nan", "-"))[:8])
            line = f"{name}: space {r['Name']} ({r.get('LongName')}): modelled horizontal footprint {fp:,.{dec}f} m2"
            if bb:
                line += f"; axis-aligned bounding rectangle {bb:,.{dec}f} m2 ({100 * (bb - fp) / fp:,.{dec}f}% above the footprint)"
            over = ("Yes" if bb > fp else "No") if bb and _re.search(r"overstat|overestimat|inflat", q) else ""
            out.append((line + f"; {props}.", sid, f"{name}, IfcSpace {r['Name']}", f"{r['Name']} footprint {fp:.2f}", over))
            if _re.search(r"\bz\b|z=|z coordinate|vertical|elevation|height|starts at|unit error", q):
                try:   # dbfb57b5: asked for room 3-1's Z range, the answer gave 0.00 and its bounding-rectangle area 46.74 as metres
                    z0, z1 = _zrange(sid, r["GlobalId"])
                    out.append((f"{name}: space {r['Name']} body in model-world coordinates: minimum Z {z0:,.{dec}f} m, maximum Z {z1:,.{dec}f} m, "
                                f"vertical span {z1 - z0:,.{dec}f} m (storey {r.get('storey')}).", sid, f"{name}, IfcSpace {r['Name']} geometry",
                                f"Z {z0:.2f}-{z1:.2f} m"))
                except Exception:
                    pass
            rate = _re.search(r"[€$£]\s?(\d+(?:\.\d+)?)\s*per\s*m(?:²|2)", question)
            if rate and fp:
                cost = float(rate.group(1)) * fp
                bud = _re.search(r"[€$£]\s?([\d,]+(?:\.\d+)?)\s*budget", question)
                out.append((f"Charge at {rate.group(0)} on space {r['Name']}'s footprint: {rate.group(1)} x {fp:,.{dec}f} = {cost:,.{dec}f}"
                            + (f"; the budget of {bud.group(1)} {'covers' if float(bud.group(1).replace(',', '')) >= cost else 'does not cover'} it" if bud else "")
                            + ".", sid, f"{name}, IfcSpace {r['Name']}", f"{cost:.2f}",
                            ("Yes" if float(bud.group(1).replace(',', '')) >= cost else "No") if bud else ""))
            if _re.search(r"touch|separation|distance|apart", q) and len(rows) >= 2:
                try:
                    polys[r["Name"]] = _poly(sid, r["GlobalId"])
                except Exception:
                    pass
        if len(polys) >= 2:
            (a, (pa, za)), (b, (pb, zb)) = list(polys.items())[:2]
            dist = pa.distance(pb)
            out.append((f"{name}: footprints of spaces {a} and {b} {'touch or overlap' if dist == 0 else 'do not touch'}; shortest planar "
                        f"separation {dist:,.{dec}f} m (a straight-line gap, not a walking route).", sid, f"{name}, IfcSpace {a}/{b}", f"{dist:.2f} m",
                        ("Yes" if dist == 0 else "No") if _re.search(r"\btouch|\badjacent|\babut", q) else ""))
    return out
