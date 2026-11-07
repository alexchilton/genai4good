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
        skip = {"GlobalId", "Name", "LongName", "_footprint_m2", "_bbox_m2"}
        cats = []
        for c in [c for c in d.columns if c not in skip]:
            s = d[c]
            vals = s.dropna().astype(str).str.strip()
            if s.map(lambda x: isinstance(x, bool)).any() or set(vals.unique()) <= {"True", "False"}:
                t, f_ = int((vals == "True").sum()), int((vals == "False").sum())
                out.append((f"{name}: property {c}: True {t}, False {f_}, blank {len(d) - t - f_}.", sid, f"{name}, {c}", f"{c} True {t} False {f_}"))
            elif 1 < vals.nunique() <= min(300, 0.9 * len(d)) and not c.startswith("_"):   # labels, not per-row ids
                real = vals[~vals.isin(["", "-", "None", "nan"])]
                top = "; ".join(f"{k} ({n})" for k, n in real.value_counts().head(6).items())
                qw = set(_re.findall(r"[a-zà-ÿ]{4,}", q))
                score = len(qw & set(_re.findall(r"[a-zà-ÿ]{4,}", (c + " " + top).lower())))
                score += 3 * bool(_re.search(r"placeholder|\"-\"|'-'", question) and (vals == "-").any())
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
