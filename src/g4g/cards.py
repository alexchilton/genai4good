"""X2 format cards: compact, generic structure facts per format (opt-in via G4G_CARDS=1). No pack-specific content."""
from __future__ import annotations

import json
import sqlite3
import zipfile


def ifc_card(path: str) -> dict:
    import ifcopenshell
    import ifcopenshell.util.element as ue
    m = ifcopenshell.open(path)
    units = []
    for u in m.by_type("IfcSIUnit"):
        if u.UnitType in ("LENGTHUNIT", "AREAUNIT", "VOLUMEUNIT", "PLANEANGLEUNIT"):
            units.append(f"{u.UnitType}={(u.Prefix or '')}{u.Name}")
    storeys = []
    for st in m.by_type("IfcBuildingStorey"):
        agg = sum(len([o for o in r.RelatedObjects if o.is_a("IfcSpace")]) for r in (st.IsDecomposedBy or []))
        cont = sum(len([o for o in r.RelatedElements if o.is_a("IfcSpace")])
                   for r in (getattr(st, "ContainsElements", None) or []))
        storeys.append({"name": st.Name, "elevation": st.Elevation, "spaces_aggregated": agg, "spaces_contained": cont})
    psets = {}
    for s in m.by_type("IfcSpace")[:200]:
        for k, v in (ue.get_psets(s) or {}).items():
            psets.setdefault(k, set()).update(x for x in v if x != "id")
    sample = [{"Name": s.Name, "LongName": getattr(s, "LongName", None)} for s in m.by_type("IfcSpace")[:6]]
    return {"schema": m.schema, "units": units, "storeys": storeys,
            "space_psets": {k: sorted(v)[:15] for k, v in list(psets.items())[:12]}, "space_sample": sample,
            "helpers": "ifc_storeys(f) -> storeys, elevations, spaces per storey; ifc_space_z(f, name) -> body Z range; "
                       "ifc_spaces(f) -> all spaces with property sets",
            "hint": "IfcSpace per storey via storey.IsDecomposedBy (aggregation); geometry Z via "
                    "ifcopenshell.geom.create_shape(settings, space) with settings.set('use-world-coords', True); "
                    "coordinates are in the declared length unit"}


def sqlite_card(path: str) -> dict:
    c = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    out = {}
    for (t,) in c.execute("select name from sqlite_master where type='table'"):
        cols = [r[1] for r in c.execute(f'pragma table_info("{t}")')]
        rows = c.execute(f'select * from "{t}" limit 3').fetchall()
        card = {"columns": cols, "rows": c.execute(f'select count(*) from "{t}"').fetchone()[0],
                "sample": [[str(x)[:120] for x in r] for r in rows]}
        jkeys = {}
        for i, col in enumerate(cols):                    # JSON attribute keys inside text columns
            for r in rows:
                v = r[i]
                if isinstance(v, str) and v.strip().startswith("{"):
                    try:
                        jkeys.setdefault(col, set()).update(json.loads(v).keys())
                    except Exception:
                        pass
        if jkeys:
            card["json_keys"] = {k: sorted(v)[:40] for k, v in jkeys.items()}
        for col in cols:                                  # label / type distributions for short categorical columns
            if col.lower() in ("label", "type", "kind", "category", "edge_type", "relation", "rel"):
                card[f"{col}_counts"] = dict(c.execute(f'select "{col}", count(*) from "{t}" group by 1 '
                                                       f'order by 2 desc limit 15').fetchall())
        out[t] = card
    return {"tables": out, "helpers": "sql_find(f, text) -> rows containing text in any table; sql(f, query)"}


def zip_card(path: str) -> dict:
    z = zipfile.ZipFile(path)
    members = {}
    for i in z.infolist()[:60]:
        if i.filename.endswith((".txt", ".csv")) and i.file_size < 200e6:
            with z.open(i) as f:
                head = f.readline().decode("utf-8-sig", "replace").strip()
                n = sum(1 for _ in f)
            members[i.filename] = {"rows": n, "header": head[:300]}
        else:
            members[i.filename] = {"bytes": i.file_size}
    gtfs = any(k.endswith("stop_times.txt") for k in members)
    card = {"members": members}
    if gtfs:
        card["hint"] = ("GTFS feed: times in stop_times may exceed 24:00:00; pickup_type/drop_off_type 1 = no "
                        "pickup/drop-off; service days from calendar + calendar_dates; transfers.txt min_transfer_time "
                        "in seconds. Read members with pd.read_csv(zipfile.ZipFile(path).open(name), dtype=str). Helper: "
                        "earliest_arrival(feed, from_stop, to_stop, depart='HH:MM:SS', date='YYYYMMDD', min_transfer=s).")
    return card


def laz_classes(path: str, max_points: int = 8_000_000) -> dict:
    import laspy
    import numpy as np
    with laspy.open(path) as f:
        if f.header.point_count > max_points:
            return {}
        pts = f.read()
    v, n = np.unique(np.asarray(pts.classification), return_counts=True)
    z = np.asarray(pts.z)
    return {"class_counts": {int(a): int(b) for a, b in zip(v, n)},
            "z_range": [float(z.min()), float(z.max())] if z.size else None}
