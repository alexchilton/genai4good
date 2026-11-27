"""STATS19 collision, vehicle and casualty tables with the DfT code-list workbook and a methods note: police-force
areas by their coded label, bus/coach collisions and vehicle records, casualties linked to a vehicle by
collision_index + vehicle_reference, e-scooter flags on both sides, child ages (0-15; -1 missing; 0 valid) with both
denominators, the note's weekday time-window screen, day/month/year dates, Sunday 00:00-02:00, day_of_week against
the calendar, recorded and severity-adjusted serious totals, a named collision's records, the revisions file
(26 Test rows; v14 answered '0 collisions involved a bus' for the Metropolitan Police).
"""
import re
from functools import lru_cache

import pandas as pd

import tools


@lru_cache(maxsize=4)
def _sheet0(sid):
    return pd.read_excel(tools.path(sid), sheet_name=0)


def _codes(sids):
    for s in sids:
        if tools.name(s).lower().endswith(".xlsx") and "guide" in tools.name(s).lower():
            x = _sheet0(s).copy()
            x.columns = [str(c).strip().lower() for c in x.columns]
            if {"table", "field name", "code/format", "label"} <= set(x.columns):
                return s, x
    return None, None


@lru_cache(maxsize=8)
def _read(sid):
    return pd.read_csv(tools.path(sid), dtype={"collision_index": str, "collision_ref_no": str}, low_memory=False)


def _tab(sids, word):
    for s in sids:
        n = tools.name(s).lower()
        if n.endswith(".csv") and re.search(rf"statistics-{word}\b", n):
            return s, _read(s)
    return None, None


def _label(cb, table, field, code):
    m = cb[(cb["table"] == table) & (cb["field name"] == field) & (cb["code/format"].astype(str) == str(code))]
    return str(m.iloc[0]["label"]) if len(m) else str(code)


def stats19_facts(question, context, sids, dec=2):
    """-> [(fact line, sid, locator, quote)]"""
    gs, cb = _codes(sids)
    cs, col = _tab(sids, "collision")
    vs, veh = _tab(sids, "vehicle")
    ks, cas = _tab(sids, "casualty")
    rs, rev = _tab(sids, "historical")
    if cb is None and rev is None:
        return []
    q = question
    out = []
    add = lambda line, sid, loc, quote: out.append((line, sid, loc, str(quote)[:120]))
    if col is not None:
        col = col.assign(_d=pd.to_datetime(col["date"], format="%d/%m/%Y", errors="coerce"))
    # the area: a police_force label the question names
    area, codes = None, None
    if cb is not None and col is not None:
        pf = cb[(cb["table"] == "collision") & (cb["field name"] == "police_force")]
        hit = [(str(r["label"]), str(r["code/format"])) for _, r in pf.iterrows() if str(r["label"]).lower() in q.lower() or str(r["label"]).lower() in context.lower()[:120]]
        hit = sorted(hit, key=lambda h: -len(h[0]))[:2] if hit else []
        if hit:
            area = {lab: int(code) for lab, code in hit}
    areas = list(area.items()) if area else [(None, None)]

    def scope(code):
        c = col if code is None else col[col["police_force"] == code]
        ids = set(c["collision_index"])
        v = veh[veh["collision_index"].isin(ids)] if veh is not None else None
        k = cas[cas["collision_index"].isin(ids)] if cas is not None else None
        return c, v, k

    for lab, code in areas if col is not None else []:
        c, v, k = scope(code)
        where = lab or "Great Britain (all police forces)"
        if v is not None and re.search(r"\bbus\b|coach", q, re.I):
            bt = cb[(cb["table"] == "vehicle") & (cb["field name"] == "vehicle_type") & cb["label"].astype(str).str.contains(r"\bbus\b|coach", case=False, regex=True)]
            bus = [int(x) for x in bt["code/format"] if str(x).lstrip("-").isdigit() and not re.search(r"minibus", str(bt[bt["code/format"] == x]["label"].iloc[0]), re.I)]
            bv = v[v["vehicle_type"].isin(bus)]
            line = (f"{where}: vehicle_type {', '.join(f'{b} ({_label(cb, 'vehicle', 'vehicle_type', b)})' for b in bus)}: {len(bv):,} bus/coach vehicle records in "
                    f"{bv['collision_index'].nunique():,} distinct collisions")
            if k is not None:
                key = set(zip(bv["collision_index"], bv["vehicle_reference"]))
                linked = k[[t in key for t in zip(k["collision_index"], k["vehicle_reference"])]]
                inc = k[k["collision_index"].isin(set(bv["collision_index"]))]
                cc = linked["casualty_class"].value_counts()
                line += (f"; casualties linked to those vehicle records (collision_index + vehicle_reference): {len(linked):,}, by casualty_class " +
                         ", ".join(f"{_label(cb, 'casualty', 'casualty_class', i)} {n:,} ({100 * n / len(linked):.{dec}f}%)" for i, n in cc.sort_index().items()) +
                         f"; all casualties in collisions involving a bus/coach: {len(inc):,}, of which pedestrians {int((inc['casualty_class'] == 3).sum()):,}"
                         f" (linked to the bus/coach vehicle itself: {int((linked['casualty_class'] == 3).sum()):,})")
            add(line + ".", vs, f"{tools.name(vs)}, vehicle_type; police_force {code}", len(bv))
        if re.search(r"e-scooter|escooter", q, re.I):
            # ae2da702: 'vehicle records ...: 247 in 246 collisions; casualty records ...: 190 in 184 collisions' was
            # written as 247 vehicle records in 184 collisions: the two 'N in M collisions' pairs sat side by side.
            # One entity and one count per line, each count followed by its own collision count.
            if v is not None and "escooter_flag" in v:
                e = v[v["escooter_flag"] == 1]
                add(f"{where}: vehicle records flagged e-scooter: {len(e):,}, spread over {e['collision_index'].nunique():,} collisions.",
                    vs, "escooter_flag", "")
            if k is not None and "escooter_flag" in k:
                e = k[k["escooter_flag"] == 1]
                add(f"{where}: casualty records flagged e-scooter: {len(e):,}, spread over {e['collision_index'].nunique():,} collisions.",
                    ks, "escooter_flag", "")
            ct = re.search(r"casualty_type (\d+)", q)
            if ct and cas is not None:
                n = int((cas["casualty_type"] == int(ct.group(1))).sum())
                add(f"{where}: casualty records with casualty_type {ct.group(1)} ('{_label(cb, 'casualty', 'casualty_type', ct.group(1))}'): {n:,}.",
                    cas, "casualty_type", "")
        if k is not None and re.search(r"under 16|under-16|child|\bages?\b", q, re.I):
            a = k["age_of_casualty"]
            u16 = k[(a >= 0) & (a <= 15)]; known = int((a >= 0).sum())
            line = (f"{where} casualties: {len(k):,}; age 0-15: {len(u16):,} ({100 * len(u16) / len(k):.{dec}f}% of all, {100 * len(u16) / known:.{dec}f}% of the {known:,} with a known age); "
                    f"age missing or out of range (coded -1): {int((a == -1).sum()):,}; age recorded as zero (under 1 year): {int((a == 0).sum()):,}")
            # 'age -1 (missing/out of range): 125; age 0: 10' was written '125 casualties with a recorded age of zero' (5f4214ba run h6)
            if re.search(r"window|weekday|pedestrian|school", q, re.I):
                cc_ = c.set_index("collision_index")
                d = u16.join(cc_[["_d", "time"]], on="collision_index")
                wk = d["_d"].dt.dayofweek < 5
                hm = d["time"].astype(str).str[:5]
                win = wk & (((hm >= "08:00") & (hm < "09:00")) | ((hm >= "15:00") & (hm < "16:00")))
                w = d[win]
                line += (f"; in the Monday-Friday 08:00-09:00 or 15:00-16:00 windows: {len(w):,} casualties in {w['collision_index'].nunique():,} collisions, "
                         f"of which pedestrians {int((w['casualty_class'] == 3).sum()):,} ({100 * (w['casualty_class'] == 3).mean() if len(w) else 0:.{dec}f}%)")
            add(line + ".", ks, f"{tools.name(ks)}, age_of_casualty", len(u16))
        if k is not None and re.search(r"serious|severity|fatal|injury-based", q, re.I) and "casualty_adjusted_severity_serious" in k:
            fat = int((k["casualty_severity"] == 1).sum()); ser = int((k["casualty_severity"] == 2).sum())
            adj = k.loc[k["casualty_severity"] != 1, "casualty_adjusted_severity_serious"].sum()
            ib = k["casualty_injury_based"].value_counts() if "casualty_injury_based" in k else pd.Series(dtype=int)
            add(f"{where} casualties {len(k):,}: recorded serious (casualty_severity 2) {ser:,}; recorded fatal {fat:,}; severity-adjusted serious (sum of casualty_adjusted_severity_serious over non-fatal casualties) "
                f"{adj:,.{dec}f}; adjusted minus recorded {adj - ser:+,.{dec}f}; adjusted serious plus fatal {adj + fat:,.{dec}f}; casualty_injury_based "
                + ", ".join(f"{i}: {n:,} ({100 * n / len(k):.{dec}f}%)" for i, n in ib.sort_index().items()) + ".", ks, f"{tools.name(ks)}, casualty_adjusted_severity_serious", f"{adj:.{dec}f}")
        for dd in re.findall(r"\b(\d{1,2})/(\d{1,2})/(\d{4})\b", q):
            day = pd.Timestamp(int(dd[2]), int(dd[1]), int(dd[0]))
            add(f"{'/'.join(dd)} read day/month/year = {day:%d %B %Y}: {where} collisions that date {int((c['_d'] == day).sum()):,}.", cs, f"{tools.name(cs)}, date", "")
        for dd in re.findall(r"\b(\d{1,2}) ?(January|February|March|April|May|June|July|August|September|October|November|December) ?(\d{4})\b", q):
            day = pd.to_datetime(" ".join(dd), format="%d %B %Y")
            add(f"{where} collisions dated {day:%d/%m/%Y}: {int((c['_d'] == day).sum()):,}.", cs, f"{tools.name(cs)}, date", "")
        if re.search(r"Sunday", q) and re.search(r"00:00|midnight", q):
            s = c[(c["_d"].dt.dayofweek == 6) & (c["time"].astype(str).str[:5] >= "00:00") & (c["time"].astype(str).str[:5] < "02:00")]
            add(f"{where} collisions with a Sunday calendar date and time 00:00 to before 02:00: {len(s):,}.", cs, f"{tools.name(cs)}, date and time", len(s))
    if col is not None and re.search(r"day_of_week", q):
        cal = (col["_d"].dt.dayofweek + 1) % 7 + 1              # STATS19: 1 Sunday ... 7 Saturday
        bad = int((cal != col["day_of_week"]).sum())
        add(f"{tools.name(cs)}: day_of_week code against the calendar weekday of the day/month/year date: {bad:,} disagree of {len(col):,}.", cs, "day_of_week", bad)
    if col is not None and re.search(r"collision total|all road incidents|how many collisions", q, re.I) and area is None:
        add(f"{tools.name(cs)}: {len(col):,} collision records, {col['collision_index'].nunique():,} distinct collision_index; police forces {col['police_force'].nunique()}.", cs, "collision_index", len(col))
    ci = re.search(r"collision (\w{10,})", q)
    if ci and cas is not None:
        cid = ci.group(1)
        vr = re.search(r"vehicle (\d+)", q); kr = re.search(r"casualty (\d+)", q)
        k = cas[(cas["collision_index"] == cid) & ((cas["vehicle_reference"] == int(vr.group(1))) if vr else True) & ((cas["casualty_reference"] == int(kr.group(1))) if kr else True)]
        v = veh[(veh["collision_index"] == cid) & ((veh["vehicle_reference"] == int(vr.group(1))) if vr else True)] if veh is not None else pd.DataFrame()
        for _, r in k.iterrows():
            add(f"Casualty {cid}/{r['vehicle_reference']}/{r['casualty_reference']}: age_of_casualty {r['age_of_casualty']}, casualty_class {r['casualty_class']} ({_label(cb, 'casualty', 'casualty_class', r['casualty_class'])}), "
                f"casualty_severity {r['casualty_severity']} ({_label(cb, 'casualty', 'casualty_severity', r['casualty_severity'])}).", ks, f"{tools.name(ks)}, {cid}", cid)
        for _, r in v.iterrows():
            add(f"Vehicle {cid}/{r['vehicle_reference']}: vehicle_type {r['vehicle_type']} ({_label(cb, 'vehicle', 'vehicle_type', r['vehicle_type'])}), age_of_driver {r.get('age_of_driver')}.", vs, f"{tools.name(vs)}, {cid}", cid)
    if rev is not None:
        idc = next((c for c in rev.columns if "index" in c.lower() or c.lower().endswith("_id")), rev.columns[0])
        if re.search(r"how many change rows|distinct collision|revisions csv", q, re.I):
            add(f"{tools.name(rs)}: {len(rev):,} change rows, {rev[idc].nunique():,} distinct {idc}.", rs, idc, len(rev))
        m = re.search(r"collision (\w{10,})", q)
        if m:
            r = rev[rev[idc].astype(str) == m.group(1)]
            if len(r):
                add(f"{tools.name(rs)} rows for {m.group(1)}: " + "; ".join(", ".join(f"{k_} {v_}" for k_, v_ in x.items()) for _, x in r.iterrows()) + ".", rs, f"{idc} = {m.group(1)}", m.group(1))
    return out
