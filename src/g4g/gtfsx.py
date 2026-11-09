"""X17 GTFS brief: code resolves the places and routes a question names to stop_ids / route_ids of the pack's GTFS
feeds, works out the service date, and prints (a) departures from each matched place on that date per route and
direction with the trip's final stop, and (b) every direct trip between each ordered pair of matched places
(dep / arr times). The model kept failing at the first step ("Terminal One" vs stop_name 'TERMINAL ONE' / route
'TERMINAL1 - ...'; "Port Dickson stop not found") and then claimed there was no service. Generic per format."""
from __future__ import annotations

import re
import zipfile
from functools import lru_cache

from g4g import kit as _kit

_NUMW = {"ONE": "1", "TWO": "2", "THREE": "3", "FOUR": "4", "FIVE": "5", "SIX": "6", "SEVEN": "7", "EIGHT": "8",
         "NINE": "9", "TEN": "10"}
_MONTHS = {m: i + 1 for i, m in enumerate(["january", "february", "march", "april", "may", "june", "july", "august",
                                           "september", "october", "november", "december"])}
_STOPW = {"THE", "BUS", "BUSES", "STOP", "STOPS", "AND", "FROM", "AT", "TO", "IN", "ON", "OF", "FOR", "A", "AN", "MY",
          "I", "CAN", "WHAT", "WHICH", "HOW", "IS", "ARE", "DOES", "DO", "WILL", "THIS", "THAT", "THESE", "LEAVE",
          "ARRIVE", "ARRIVAL", "DEPARTURE", "DEPARTURES", "STATION", "ROUTE", "TRIP", "TRIPS", "BOARD"}


def _norm(s: str) -> str:
    w = re.findall(r"[A-Za-z]+|\d+", str(s).upper())
    return "".join(_NUMW.get(x, x) for x in w)


@lru_cache(maxsize=8)
def _feed(path: str):
    import pandas as pd
    z = zipfile.ZipFile(path)
    names = z.namelist()

    def rd(n):
        m = next((x for x in names if x.rsplit("/", 1)[-1] == n), None)
        return pd.read_csv(z.open(m), dtype=str).fillna("") if m else None
    return {k[:-4]: rd(k) for k in ("stops.txt", "routes.txt", "trips.txt", "stop_times.txt", "calendar.txt",
                                     "calendar_dates.txt")}


def _date(text: str, feeds) -> tuple[str | None, str]:
    t = text.lower()
    m = re.search(r"(\d{1,2})(?:st|nd|rd|th)?\s+(" + "|".join(_MONTHS) + r")\s+(\d{4})", t)
    if m:
        return f"{int(m.group(3)):04d}{_MONTHS[m.group(2)]:02d}{int(m.group(1)):02d}", "from the question/context"
    m = re.search(r"(" + "|".join(_MONTHS) + r")\s+(\d{1,2}),?\s+(\d{4})", t)
    if m:
        return f"{int(m.group(3)):04d}{_MONTHS[m.group(1)]:02d}{int(m.group(2)):02d}", "from the question/context"
    m = re.search(r"\b(20\d\d)-(\d\d)-(\d\d)\b", t) or re.search(r"\b(20\d\d)(\d\d)(\d\d)\b", t)
    if m:
        return "".join(m.groups()), "from the question/context"
    days = set()
    for f in feeds:
        c = f["calendar"]
        if c is not None and len(c):
            days |= {d for d in set(c.start_date) | set(c.end_date) if d}
    if len(days) == 1:
        return days.pop(), "the only date in calendar.txt"
    return None, "no date stated; all services shown"


def _active(f, date):
    import pandas as pd
    trips = f["trips"]
    if date is None:
        return set(trips.trip_id)
    wd = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"][pd.Timestamp(date).weekday()]
    act = set()
    c, cd = f["calendar"], f["calendar_dates"]
    if c is not None and len(c):
        act |= set(c.loc[(c[wd] == "1") & (c.start_date <= date) & (c.end_date >= date), "service_id"])
    if cd is not None and len(cd):
        act |= set(cd.loc[(cd.date == date) & (cd.exception_type == "1"), "service_id"])
        act -= set(cd.loc[(cd.date == date) & (cd.exception_type == "2"), "service_id"])
    return set(trips.loc[trips.service_id.isin(act), "trip_id"])


def _places(text: str, feeds) -> dict:
    """question phrase -> {(feed name, stop_id)}: exact normalised stop-name match for any 1-4 word n-gram, or the
    stop name containing a >= 2-word n-gram (e.g. 'Port Dickson' -> 'TERMINAL PORT DICKSON'). Longest phrases win."""
    words = re.findall(r"[A-Za-z]+|\d+", text)
    names, tok = {}, {}
    for fn, f in feeds.items():
        for sid, nm in zip(f["stops"].stop_id, f["stops"].stop_name):
            names.setdefault(_norm(nm), set()).add((fn, sid, nm))
            tok.setdefault(frozenset(_norm(w) for w in re.findall(r"[A-Za-z]+|\d+", nm)), set()).add((fn, sid, nm))
    found = {}
    for n in (4, 3, 2, 1):
        for i in range(len(words) - n + 1):
            ws = words[i:i + n]
            if ws[0].upper() in _STOPW or ws[-1].upper() in _STOPW:
                continue
            g = _norm(" ".join(ws))
            if len(g) < 4 or any(g in _norm(k) for k in found):
                continue
            hit = set(names.get(g, set()))
            if not hit and n >= 2:                      # same words, other order ('Port Dickson terminal')
                key = frozenset(_norm(w) for w in ws)
                hit = {x for k, v in tok.items() if k == key for x in v}
            if not hit and n >= 2 and len(g) >= 8:
                hit = {x for k, v in names.items() if g in k for x in v}
            if hit and len({x[2] for x in hit}) <= 6:
                found[" ".join(ws)] = hit
    return found


def _routes(text: str, feeds) -> set:
    out = set()
    for fn, f in feeds.items():
        r = f["routes"]
        if r is None:
            continue
        for rid, sn in zip(r.route_id, r.get("route_short_name", r.route_id)):
            for key in {rid, sn}:
                if key and len(key) <= 8 and re.search(r"(?<![A-Za-z0-9])" + re.escape(key) + r"(?![A-Za-z0-9])", text):
                    out.add((fn, rid))
    return out


_WN = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
       "twelve": 12, "fifteen": 15, "twenty": 20, "thirty": 30}


def _min_transfer(text: str) -> int:
    m = re.search(r"at least\s+(\d+|" + "|".join(_WN) + r")\s*(?:-\s*)?min", text.lower())
    if not m:
        m = re.search(r"(\d+|" + "|".join(_WN) + r")[\s-]*minutes?\s+(?:minimum\s+)?(?:transfer|interchange|connection)",
                      text.lower())
    if not m:
        return 0
    v = m.group(1)
    return int(v) if v.isdigit() else _WN[v]


def _sec(t: str) -> int:
    p = [int(x) for x in str(t).strip().split(":")] + [0, 0]
    return p[0] * 3600 + p[1] * 60 + p[2]


def _times(text: str) -> list:
    return sorted(int(h) * 60 + int(m) for h, m in re.findall(r"(?<![\d:])(\d{1,2}):(\d{2})(?![\d])", text) if int(h) <= 30)


def _window(rows, tw, max_rows):
    """rows sorted by a HH:MM:SS first field; keep all if few, else the question's time window (+-60 min), else
    the first and last rows."""
    if len(rows) <= max_rows:
        return rows
    if tw:
        lo, hi = tw[0] - 60, (tw[-1] if len(tw) > 1 else tw[0] + 180) + 60
        sel = [r for r in rows if lo <= _sec(r[0]) // 60 <= hi]
        if sel:
            sel = sel[:max_rows]
            i0, i1 = rows.index(sel[0]), rows.index(sel[-1])
            return ([rows[0], None] if i0 > 0 else []) + sel + ([None, rows[-1]] if i1 < len(rows) - 1 else [])
    return rows[:max_rows // 2] + [None] + rows[-max_rows // 2:]


def gtfs_brief(question: str, context: str = "", max_rows: int = 45) -> str:
    feeds = {}
    for sid, p in _kit.FILES.items():
        n = _kit.NAMES.get(sid, p)
        if n.lower().endswith(".zip"):
            try:
                if any(m.endswith("stop_times.txt") for m in zipfile.ZipFile(_kit._path(sid)).namelist()):
                    feeds[n] = _feed(_kit._path(sid))
            except Exception:
                continue
    if not feeds:
        return ""
    text = question + " " + context
    date, how = _date(text, feeds.values())
    places = _places(question, feeds)
    for k, v in _places(context, feeds).items():
        if not any(v == w for w in places.values()) and not any(_norm(k) in _norm(j) for j in places):
            places[k] = v
    routes = _routes(question, feeds)
    tw = _times(question)
    out = [f"GTFS BRIEF (code): service date {date or '-'} ({how}). Feeds: {', '.join(feeds)}."]
    if routes:
        out.append("Routes named in the question: " + ", ".join(f"{r} [{fn}]" for fn, r in sorted(routes)))
    if not places:
        out.append("No stop name matched a phrase of the question; search stops with "
                   "stops[stops.stop_name.str.contains('WORD', case=False)].")
        return "\n".join(out)
    for ph, hit in places.items():
        nm = sorted({x[2] for x in hit})
        out.append(f"'{ph}' -> stop_name {nm}: " + ", ".join(f"{sid} [{fn}]" for fn, sid, _ in sorted(hit))[:320])
    rows_by_feed = {}
    for fn, f in feeds.items():
        st = f["stop_times"]
        act = _active(f, date)
        st = st[st.trip_id.isin(act)].copy()
        st["seq"] = st.stop_sequence.astype(int)
        st = st.sort_values(["trip_id", "seq"])
        tr = f["trips"].set_index("trip_id")
        last = st.groupby("trip_id").tail(1).set_index("trip_id").stop_id
        sname = dict(zip(f["stops"].stop_id, f["stops"].stop_name))
        rows_by_feed[fn] = (st, tr, last, sname, len(act))
        out.append(f"[{fn}] active trips on the date: {len(act)} of {len(f['trips'])}")
    sa_, sa2, sb_, sc_, hl, hl_d = [], [], [], [], [], []   # printed in order: headlines, a2, c, b, a
    ql, cl = question.lower(), context.lower()

    def pos(ph):                                  # travel order = order of first mention (question, then context)
        i = ql.find(ph.lower())
        if i >= 0:
            return i
        j = cl.find(ph.lower().split()[0])
        return len(ql) + (j if j >= 0 else len(cl))
    # (a) departures from each place, per route / direction / final stop
    for ph, hit in places.items():
        lines = []
        for fn, (st, tr, last, sname, _) in rows_by_feed.items():
            ids = {sid for f2, sid, _ in hit if f2 == fn}
            d = st[st.stop_id.isin(ids)]
            d = d[d.trip_id.map(lambda t: last.get(t)) != d.stop_id]          # not the trip's final stop
            if "pickup_type" in d:
                d = d[d.pickup_type != "1"]
            if not len(d):
                continue
            d = d.assign(route=d.trip_id.map(tr.route_id), dirn=d.trip_id.map(tr.get("direction_id", tr.route_id)),
                         to=d.trip_id.map(lambda t: sname.get(last.get(t), last.get(t))))
            for (r, di, to), g in d.groupby(["route", "dirn", "to"]):
                tt = sorted(g.departure_time)
                lines.append(f"  [{fn}] route {r} dir {di} -> {to}: {len(tt)} departures, first {tt[0]}, last {tt[-1]}")
        sa_.append(f"Departures from '{ph}' on the date (route, direction_id, final stop of the trip):")
        sa_ += lines[:16] or ["  none"]
    # (a2) every departure of each route the question names, from each matched place
    for fn_r, rid in sorted(routes):
        if fn_r not in rows_by_feed:
            continue
        st, tr, last, sname, _ = rows_by_feed[fn_r]
        for ph_, hit in places.items():
            ids = {sid for f2, sid, _ in hit if f2 == fn_r}
            d = st[st.stop_id.isin(ids) & st.trip_id.isin(set(tr.index[tr.route_id == rid]))]
            d = d[d.trip_id.map(lambda t: last.get(t)) != d.stop_id]
            if not len(d):
                continue
            rows = sorted((r.departure_time, tr.direction_id.get(r.trip_id, "") if "direction_id" in tr else "",
                           sname.get(last.get(r.trip_id), ""), r.trip_id) for r in d.itertuples())
            sa2.append(f"Route {rid} departures from '{ph_}' on the date: {len(rows)} (dep | dir | final stop | trip)")
            sa2 += ["  ..." if r is None else f"  {r[0]} | {r[1]} | {r[2]} | {r[3]}" for r in _window(rows, tw, 30)]
    # (b) direct trips between ordered pairs of places
    ph = list(places)
    pair_rows = {}
    for a in ph:
        for b in ph:
            if a == b:
                continue
            rows = []
            for fn, (st, tr, last, sname, _) in rows_by_feed.items():
                ia = {sid for f2, sid, _ in places[a] if f2 == fn}
                ib = {sid for f2, sid, _ in places[b] if f2 == fn}
                if not ia or not ib:
                    continue
                sa = st[st.stop_id.isin(ia)].drop_duplicates("trip_id")
                sb = st[st.stop_id.isin(ib)].drop_duplicates("trip_id", keep="last")
                m = sa.merge(sb, on="trip_id", suffixes=("_a", "_b"))
                m = m[m.seq_a < m.seq_b]
                for r in m.itertuples():
                    rows.append((r.departure_time_a, r.arrival_time_b, tr.route_id.get(r.trip_id, "?"),
                                 tr.direction_id.get(r.trip_id, "") if "direction_id" in tr else "", r.trip_id, fn))
            if not rows:
                continue
            rows.sort()
            pair_rows[(a, b)] = rows
            for t0 in (tw if pos(a) < pos(b) else []):   # headline (travel order only): earliest direct trip
                ok = [r for r in rows if _sec(r[0]) >= t0 * 60]
                if ok:
                    e = min(ok, key=lambda r: (_sec(r[1]), _sec(r[0])))
                    same = [r for r in ok if r[1] == e[1]]
                    hl_d.append(f"EARLIEST DIRECT '{a}' -> '{b}' leaving at/after {t0 // 60:02d}:{t0 % 60:02d}: first departure "
                              f"{ok[0][2]} {ok[0][4]} at {ok[0][0]} (arr {ok[0][1]}); earliest arrival {e[1]} by "
                              + ", ".join(f"{r[2]} dep {r[0]}" for r in same[:4]))
            sb_.append(f"Direct trips '{a}' -> '{b}' on the date: {len(rows)} (dep {a} | arr {b} | route | dir | trip | feed)")
            show = _window(rows, tw, 24 if len(ph) > 2 else max_rows)
            sb_ += ["  ..." if r is None else f"  {r[0]} | {r[1]} | {r[2]} | {r[3]} | {r[4]} | {r[5]}" for r in show]
    # (c) two-leg itineraries a -> b -> c (transfer at any stop_id of place b), earliest second leg per first leg
    mt = _min_transfer(text)
    for a in ph:
        for b in ph:
            for c in ph:
                if len({a, b, c}) < 3 or (a, b) not in pair_rows or (b, c) not in pair_rows:
                    continue
                l2 = sorted(pair_rows[(b, c)])
                its = []
                for r1 in sorted(pair_rows[(a, b)]):
                    t = _sec(r1[1]) + mt * 60
                    r2 = next((r for r in l2 if _sec(r[0]) >= t), None)
                    if r2:
                        its.append((r1, r2))
                if not its:
                    continue
                for t0 in (tw if pos(a) < pos(c) else []):   # headline: earliest arrival, origin before destination
                    ok = [(r1, r2) for r1, r2 in its if _sec(r1[0]) >= t0 * 60]
                    if ok:
                        r1, r2 = min(ok, key=lambda x: (_sec(x[1][1]), _sec(x[0][0])))
                        hl.append(f"EARLIEST ARRIVAL '{a}' -> '{b}' -> '{c}' leaving at/after {t0 // 60:02d}:{t0 % 60:02d} "
                                  f"(transfer >= {mt} min): {r1[2]} {r1[4]} dep {r1[0]} arr {r1[1]}, then {r2[2]} "
                                  f"{r2[4]} dep {r2[0]} arr {r2[1]} -> arrive {r2[1]}")
                sc_.append(f"Two-leg itineraries '{a}' -> '{b}' -> '{c}' (transfer >= {mt} min; for each first-leg trip the "
                           f"earliest feasible second leg): {len(its)}")
                sc_ += ["  ..." if x is None else f"  {x[0][2]} {x[0][4]} dep {x[0][0]} arr {x[0][1]}  ->  {x[1][2]} {x[1][4]} "
                        f"dep {x[1][0]} arr {x[1][1]}" for x in _window([(r1[0],) + (r1, r2) for r1, r2 in its], tw, 20)
                        for x in ([None] if x is None else [x[1:]])]
    out += hl + hl_d[:4] + sa2 + sc_ + sb_ + sa_
    out.append("Two-leg journeys: earliest_arrival(feed, from_stop_id, to_stop_id, depart='HH:MM:SS', date='YYYYMMDD', "
               "min_transfer=<seconds>) with the stop_ids above (it takes ONE stop id or exact stop_name per end).")
    return "\n".join(out)


def brief(question: str, context: str = "") -> None:
    s = gtfs_brief(question, context)
    print(s[:7000] if s else "no GTFS feed in the pack")
