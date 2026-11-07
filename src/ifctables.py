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
