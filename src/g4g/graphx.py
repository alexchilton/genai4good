"""X18 property-graph lookup (SQLite nodes/edges with labels_json / properties_json): code finds the nodes that carry
the literal terms of the question and context (ids, key=value flags, snake_case tags, 'Street 10' addresses, decimal
values), prints how many records match per label set and under which property key, and for the few focus nodes their
properties, edges and - when they have boundary surfaces - a per-surface geometry table computed from the 3D rings
(sloped area, plan area, tilt from horizontal, azimuth). The model kept re-querying the file by hand, joining on the
wrong id column, getting 0 rows and answering "the data does not contain it". Generic per format."""
from __future__ import annotations

import json
import math
import re
import sqlite3

from g4g import kit as _kit

_SKIP = {"_gen_attrs_map"}


def _con(p):
    return sqlite3.connect(f"file:{p}?mode=ro", uri=True)


def _is_graph(c) -> bool:
    try:
        cols = {r[1] for r in c.execute("pragma table_info(nodes)")}
        ecols = {r[1] for r in c.execute("pragma table_info(edges)")}
        return {"node_id", "labels_json", "properties_json"} <= cols and {"start_node_id", "end_node_id"} <= ecols
    except Exception:
        return False


def _terms(text: str, qtext: str = "") -> list[tuple[str, list[str]]]:
    """(label, [LIKE patterns]) in priority order."""
    out, seen = [], set()

    def add(lbl, pats):
        if lbl.lower() not in seen:
            seen.add(lbl.lower()); out.append((lbl, pats))
    for m in re.finditer(r"""["“'‘]([^"”'’]{3,60})["”'’]""", text):
        add(m.group(1), [f"%{m.group(1)}%"])
    for k, v in re.findall(r"\b([A-Za-z_][\w:]*)\s*=\s*([\w.\-]+)", text):
        add(f"{k}={v}", [f'%"{k}": {v}%', f'%"{k}": "{v}"%', f'%\\"{k}\\": \\"{v}\\"%', f'%\\"{k}\\": {v}%'])
    for t in re.findall(r"[A-Za-z][\w.\-]*[:/][\w.:/\-]+|[A-Za-z]+_[\w\-]+|\b\d{6,}\b|\b[A-Z]{2,}[\w.\-]*\d[\w.\-]*\b", text):
        t = t.strip(".-")
        if len(t) >= 5 and not re.fullmatch(r"(?i)EPSG:?\d+|https?:.*", t):
            add(t, [f"%{t}%"])
    for m in re.finditer(r"\b([A-ZÄÖÅ][a-zäöåéü]{3,}(?:\s[A-ZÄÖÅ][a-zäöåéü]+)*)\s(\d{1,4}[A-Za-z]?)\b", text):
        add(f"{m.group(1)} {m.group(2)}", [f"%{m.group(1)} {m.group(2)}%"])
    for d in re.findall(r"(?<![\w.])\d+\.\d+(?![\w.])", qtext or text):     # values: from the question only
        add(d, [f'%": {d}%', f'%": "{d}"%', f'%\\": \\"{d}\\"%'])
    return out[:14]


def _keys_with(props: dict, term: str, pref="") -> list[str]:
    ks = []
    tl = term.lower().split("=")[-1]
    for k, v in props.items():
        if k in _SKIP:
            continue
        if isinstance(v, str) and v.startswith("{"):
            try:
                ks += _keys_with(json.loads(v), term, f"{pref}{k}.")
                continue
            except Exception:
                pass
        if tl in str(v).lower() or tl == k.lower():
            ks.append(pref + k)
    return ks


def _ring_xyz(pos: str):
    v = [float(x) for x in str(pos).split()]
    return [tuple(v[i:i + 3]) for i in range(0, len(v) - 2, 3)]


def _newell(pts):
    nx = ny = nz = 0.0
    for (x1, y1, z1), (x2, y2, z2) in zip(pts, pts[1:] + pts[:1]):
        nx += (y1 - y2) * (z1 + z2); ny += (z1 - z2) * (x1 + x2); nz += (x1 - x2) * (y1 + y2)
    return nx / 2, ny / 2, nz / 2


def _surfaces(c, nid):
    """per boundary surface of node nid: (surface id tail, type, stored area, sloped area, plan area, tilt, azimuth)."""
    rows = []
    for sid, sprops, slabels in c.execute(
            "select n.node_id, n.properties_json, n.labels_json from edges e join nodes n on n.node_id = e.end_node_id "
            "where e.start_node_id = ? and e.relationship_type = 'HAS_BOUNDARY'", (nid,)):
        sp = json.loads(sprops or "{}")
        typ = next((str(sp[k]) for k in sp if re.search(r"(?i)surface.?type|^type$|class|^kind$", k)), None)
        typ = typ or next((l for l in json.loads(slabels or "[]") if l not in ("Entity", "BoundarySurface")), "?")
        A = P = 0.0; N = [0.0, 0.0, 0.0]
        for (pid,) in c.execute("select end_node_id from edges where start_node_id = ? and relationship_type = 'HAS_POLYGON'", (sid,)):
            for rel, pp in c.execute("select e.relationship_type, n.properties_json from edges e join nodes n on "
                                     "n.node_id = e.end_node_id where e.start_node_id = ? and e.relationship_type in "
                                     "('HAS_EXTERIOR_RING', 'HAS_INTERIOR_RING')", (pid,)):
                pts = _ring_xyz(json.loads(pp).get("pos_list", ""))
                if len(pts) > 1 and pts[0] == pts[-1]:
                    pts = pts[:-1]
                if len(pts) < 3:
                    continue
                n = _newell(pts); sgn = 1 if rel == "HAS_EXTERIOR_RING" else -1
                A += sgn * math.sqrt(n[0] ** 2 + n[1] ** 2 + n[2] ** 2); P += sgn * abs(n[2])
                if sgn > 0:
                    N = [N[i] + n[i] for i in range(3)]
        if N[2] < 0:
            N = [-x for x in N]                     # orient the normal upwards
        nn = math.sqrt(sum(x * x for x in N)) or 1
        tilt = math.degrees(math.acos(min(1, abs(N[2]) / nn)))
        az = (math.degrees(math.atan2(N[0], N[1])) + 360) % 360 if abs(N[2]) / nn < 0.9999 else None
        rows.append((sid[-12:], typ, sp.get("area"), A, P, tilt, az, sp))
    return rows


def graph_brief(question: str, context: str = "") -> str:
    out = []
    for fid, p in _kit.FILES.items():
        n = _kit.NAMES.get(fid, p)
        if not n.lower().endswith((".sqlite", ".db", ".sqlite3")):
            continue
        try:
            c = _con(_kit._path(fid))
        except Exception:
            continue
        if not _is_graph(c):
            continue
        out.append(f"GRAPH LOOKUP (code) over {n}: nodes(node_id, original_id, labels_json, properties_json), "
                   f"edges(start_node_id -> end_node_id, relationship_type). Edges use node_id, not original_id.")
        focus = []
        matched_keys = set()
        for lbl, pats in _terms(question + " \n " + context, question):
            where = " or ".join(["properties_json like ?"] * len(pats))
            exact = c.execute("select node_id from nodes where original_id = ? or node_id = ?", (lbl, lbl)).fetchall()
            cnt = c.execute(f"select labels_json, count(*) from nodes where original_id like ? or {where} group by 1 "
                            f"order by 2 desc", [f"%{lbl}%"] + pats).fetchall()
            tot = sum(x[1] for x in cnt)
            if not tot:
                out.append(f"- '{lbl}': no node carries it")
                continue
            sample = c.execute(f"select node_id, original_id, properties_json from nodes where original_id like ? or "
                               f"{where} limit 400", [f"%{lbl}%"] + pats).fetchall()
            keys = {}
            for _, oid, pj in sample:
                ks = _keys_with(json.loads(pj or "{}"), lbl) or (["original_id"] if lbl.lower() in str(oid).lower() else [])
                for k in ks:
                    keys[k] = keys.get(k, 0) + 1
                    matched_keys.add(k.split(".")[0])
            ktxt = ", ".join(f"{k} ({v})" for k, v in sorted(keys.items(), key=lambda x: -x[1])[:5])
            out.append(f"- '{lbl}': {tot} nodes [" + "; ".join(f"{json.loads(l)[-1] if l.startswith('[') else l} {k}"
                                                         for l, k in cnt[:5]) + f"]; in keys: {ktxt or '?'}")
            if exact:
                focus += [x[0] for x in exact[:2]]
            elif tot <= 3:
                focus += [x[0] for x in sample[:tot]]
        seen = []
        for nid in focus:
            if nid in seen or len(seen) >= 3:
                continue
            seen.append(nid)
            r = c.execute("select original_id, labels_json, properties_json from nodes where node_id = ?", (nid,)).fetchone()
            pr = json.loads(r[2] or "{}")
            order = sorted((k for k in pr if k not in _SKIP), key=lambda k: (
                k not in matched_keys,
                not re.search(r"(?i)height|roof|ground|level|area|pitch|address|osoite|name|type|tags", k)))
            ptxt = "; ".join(f"{k}={str(pr[k])[:140]}" for k in order)
            out.append(f"FOCUS node_id={nid} original_id={r[0]} labels={r[1]}\n  properties: {ptxt[:2400]}")
            eo = c.execute("select e.relationship_type, n.labels_json, count(*) from edges e join nodes n on "
                           "n.node_id = e.end_node_id where e.start_node_id = ? group by 1, 2", (nid,)).fetchall()
            ei = c.execute("select e.relationship_type, n.labels_json, count(*) from edges e join nodes n on "
                           "n.node_id = e.start_node_id where e.end_node_id = ? group by 1, 2", (nid,)).fetchall()
            out.append("  edges out: " + (", ".join(f"{t} -> {l} x{k}" for t, l, k in eo) or "none") +
                       " | edges in: " + (", ".join(f"{l} x{k} -{t}->" for t, l, k in ei) or "none"))
            surf = _surfaces(c, nid)
            if surf:
                out.append("  boundary surfaces from the 3D rings (sloped area = true 3D polygon area; plan = projected "
                           "on the horizontal plane; tilt = angle above horizontal; azimuth of the downslope normal, "
                           "0 = north, clockwise):")
                tot_t = {}
                for sid, typ, st, A, P, tilt, az, sp in surf:
                    extra = "; ".join(f"{k}={sp[k]}" for k in sp if re.search(r"(?i)pitch|orient|azimuth|slope|zmax|zmin", k))[:160]
                    out.append(f"   ..{sid} {typ}: stored area {st}, sloped {A:.3f} m2, plan {P:.3f} m2, tilt {tilt:.3f} deg"
                               f"{'' if az is None else f', azimuth {az:.1f}'} | {extra}")
                    t = tot_t.setdefault(typ, [0, 0.0, 0.0, 0.0])
                    t[0] += 1; t[1] += A; t[2] += P; t[3] += float(st or 0) if re.fullmatch(r"[\d.]+", str(st or "")) else 0
                out.append("  totals by surface type: " + "; ".join(f"{k}: {v[0]} faces, sloped {v[1]:.3f} m2, plan "
                                                                     f"{v[2]:.3f} m2, stored-area sum {v[3]:.1f}" for k, v in tot_t.items()))
    return "\n".join(out)


def brief(question: str, context: str = "") -> None:
    s = graph_brief(question, context)
    print(s[:7000] if s else "no property graph in the pack")
