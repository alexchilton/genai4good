"""GTFS routing facts, without the model: station pathways (fastest modelled route between an entrance and a platform)
and timetable journeys (earliest arrival within N legs and an M-minute transfer, a stated connection checked, departures
in a window, first and last departures between two places). The rules come from the question and its Context
("The step-free model permits modes 1, 5, 6 and 7", "At most two bus legs", "at least eight minutes ... within the
interchange group"), never from a constant per question.
"""
import heapq
import re

import pandas as pd

import tools

WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
         "eleven": 11, "twelve": 12, "fifteen": 15, "twenty": 20}
MODE = {1: "walkway", 2: "stairs", 3: "moving sidewalk", 4: "escalator", 5: "lift", 6: "fare gate", 7: "exit gate"}


def _num(x):
    x = str(x).lower()
    return int(x) if x.isdigit() else WORDS.get(x)


def _secs(t):
    h, m, *s = [int(float(p)) for p in str(t).split(":")]
    return 3600 * h + 60 * m + (s[0] if s else 0)


def _hms(s):
    s = int(round(s))
    return f"{s // 3600:02d}:{s % 3600 // 60:02d}" + (f":{s % 60:02d}" if s % 60 else "")


def _norm(s):
    return re.sub(r"[^A-Z0-9]", "", str(s).upper())


def _feeds(sids, want):
    """{member name: DataFrame} for the wanted members of every cited zip feed and loose GTFS text file, members of
    the same name stacked (a metropolitan stop_times.txt is millions of rows: loaded only for timetable questions)."""
    out = {}
    for s in sids:
        n = tools.name(s).lower()
        try:
            if n.endswith(".zip"):
                import zipfile
                for m in zipfile.ZipFile(tools.path(s)).namelist():
                    if m.split("/")[-1].lower() in want:
                        out.setdefault(m.split("/")[-1].lower(), []).append(tools.zip_table(s, m))
            elif n in want:
                out.setdefault(n, []).append(tools.table(s))
        except Exception:
            continue
    return {k: pd.concat(v, ignore_index=True) for k, v in out.items()}


# ---------------------------------------------------------------- station pathways

def _modes(question, context):
    q, c = question.lower(), context
    allowed = None
    if re.search(r"without stairs|step-?free|no stairs|stair-?free", q):
        m = re.search(r"step-free model permits modes? ([\d,\s and]+)", c, re.I)
        allowed = {int(x) for x in re.findall(r"\d+", m.group(1))} if m else {1, 3, 4, 5, 6, 7} - {4}
    if re.search(r"exclud\w* (?:all )?lift|without (?:the )?lifts?|no lifts?", q):
        allowed = (allowed or set(MODE)) - {5}
    return allowed


def pathway_facts(question, context, f):
    pw, st = f.get("pathways.txt"), f.get("stops.txt")
    if pw is None or st is None:
        return []
    st = st.copy()
    st["stop_id"] = st["stop_id"].astype(str)
    lt = pd.to_numeric(st.get("location_type"), errors="coerce").fillna(0).astype(int)
    name = dict(zip(st.stop_id, st.stop_name.astype(str)))
    allowed = _modes(question, context)
    edges = {}
    for r in pw.itertuples():
        m = int(r.pathway_mode)
        if allowed is not None and m not in allowed:
            continue
        a, b, t = str(r.from_stop_id), str(r.to_stop_id), float(r.traversal_time) if pd.notna(r.traversal_time) else None
        if t is None:
            continue
        edges.setdefault(a, []).append((b, t, m, r.pathway_id))
        if int(r.is_bidirectional) == 1:
            edges.setdefault(b, []).append((a, t, m, r.pathway_id))

    def dijkstra(src, dst):
        dist, prev, h = {src: 0.0}, {}, [(0.0, src)]
        while h:
            d, u = heapq.heappop(h)
            if u in dst:
                path, x = [], u
                while x in prev:
                    x, e = prev[x]
                    path.append(e)
                return d, u, path[::-1]
            if d > dist.get(u, 1e18):
                continue
            for v, t, m, pid in edges.get(u, []):
                if d + t < dist.get(v, 1e18):
                    dist[v] = d + t; prev[v] = (u, (m, t)); heapq.heappush(h, (d + t, v))
        return None

    q = question
    plat = re.search(r"platform\s*(\d+)", q, re.I)
    ctx_stop = re.search(r"platform\s*(\d+),\s*stop\s*([\w:]+)", context, re.I)
    targets = set()
    if plat and ctx_stop and ctx_stop.group(1) == plat.group(1):
        targets = {ctx_stop.group(2)}
    ent_named = [sid for sid, nm in name.items() if lt[st.stop_id == sid].iloc[0] == 2 and re.search(r"(?<![\w])" + re.escape(nm) + r"(?![\w])", q)] \
        if len(name) < 20000 else []
    station = None
    if targets:
        par = st.loc[st.stop_id.isin(targets), "parent_station"].dropna().astype(str)
        station = par.iloc[0] if len(par) else None
    elif ent_named:
        par = st.loc[st.stop_id.isin(ent_named), "parent_station"].dropna().astype(str)
        station = par.iloc[0] if len(par) else None
        if plat and station:                     # "platform 1" of the named entrance's station
            cand = st[(st.parent_station.astype(str) == station) & (st.get("platform_code").astype(str).str.strip() == plat.group(1))]
            targets = set(cand.stop_id)
    if not targets:
        street = [nm for sid, nm in name.items() if lt[st.stop_id == sid].iloc[0] == 2 and nm.lower() in q.lower()]
        return []
    sources = ent_named or list(st[(st.parent_station.astype(str) == station) & (lt == 2)].stop_id)
    rules = "step-free modes " + ",".join(map(str, sorted(allowed))) if allowed is not None else "all modes"
    out, res = [], []
    back = bool(re.search(r"coming back|return|each direction|both directions|out to .* and back", q, re.I))
    for s in sources:
        r = dijkstra(s, targets)
        if r:
            res.append((r[0], s, r))
        if back:
            rb = None
            for t in targets:
                x = dijkstra(t, {s})
                if x and (rb is None or x[0] < rb[0]):
                    rb = x
            if rb:
                out.append((f"From {name.get(next(iter(targets)), 'the platform')} back to {name[s]} ({s}), {rules}: {rb[0]:g} s "
                            f"({' + '.join(f'{MODE.get(m, m)} {t:g}s' for m, t in rb[2])}).", None, "pathways.txt", f"{s} {rb[0]:g}s"))
    res.sort()
    for d, s, r in res[:6]:
        out.append((f"From entrance {name[s]} ({s}) to {name.get(r[1], r[1])} ({r[1]}), {rules}: {d:g} s "
                    f"({' + '.join(f'{MODE.get(m, m)} {t:g}s' for m, t in r[2])}).", None, "pathways.txt", f"{s} -> {r[1]} {d:g}s"))
    if len(res) >= 2:
        out.insert(0, (f"Fastest entrance under {rules}: {name[res[0][1]]} ({res[0][1]}), {res[0][0]:g} s; next {name[res[1][1]]} "
                       f"({res[1][1]}), {res[1][0]:g} s.", None, "pathways.txt", ""))
    if not res and sources:
        out.append((f"No route from {', '.join(name[s] for s in sources[:4])} to {', '.join(targets)} under {rules}.", None, "pathways.txt", ""))
    dep = re.search(r"(\d{1,2}:\d{2}(?::\d{2})?) departure", q)
    buf = re.search(r"(\d+)[- ]second (?:boarding )?buffer", q)
    if dep and res:
        tot = res[0][0] + (int(buf.group(1)) if buf else 0)
        out.append((f"Time budget: route {res[0][0]:g} s" + (f" + buffer {buf.group(1)} s" if buf else "") + f" = {tot:g} s; latest start "
                    f"{_hms(_secs(dep.group(1)) - tot)} for the {dep.group(1)} departure.", None, "pathways.txt", ""))
    return out


# ---------------------------------------------------------------- timetables

def _rules(question, context):
    t = question + " " + context
    legs = re.search(r"at most (\w+) (?:bus |train )?legs?", t, re.I)
    gap = re.search(r"at least (\w+) minutes? between", t, re.I)
    chain = re.search(r":\s*([A-Z][A-Z0-9 /\-]+?(?:\s*→\s*[A-Z][A-Z0-9 /\-]+?)+)\.", context)
    groups = [[g.strip() for g in part.split("/")] for part in chain.group(1).split("→")] if chain else []
    return (_num(legs.group(1)) if legs else 2), (_num(gap.group(1)) if gap else 0), groups


def _stops_named(st, label):
    """stop_ids whose name matches a place: equal without spaces, or every word of one inside the other."""
    lab = _norm(label)
    toks = set(re.findall(r"[A-Z0-9]+", str(label).upper())) - {"THE", "TERMINAL", "STATION", "BUS", "STOP"}
    hits = []
    for sid, nm in zip(st.stop_id.astype(str), st.stop_name.astype(str)):
        n, nt = _norm(nm), set(re.findall(r"[A-Z0-9]+", nm.upper()))
        if n == lab or (toks and toks <= nt and len(toks) >= 1 and len(nt - toks) <= 1):
            hits.append(sid)
    return set(hits)


def timetable_facts(question, context, f):
    stt, trips, routes, st = f.get("stop_times.txt"), f.get("trips.txt"), f.get("routes.txt"), f.get("stops.txt")
    if stt is None or trips is None or st is None or "pathways.txt" in f and not re.search(r"\b\d{1,2}:\d{2}\b", question):
        return []
    legs, gap, groups = _rules(question, context)
    st = st.copy(); st["stop_id"] = st["stop_id"].astype(str)
    name = dict(zip(st.stop_id, st.stop_name.astype(str)))
    rname = {}
    if routes is not None:                       # 'N50 (TERMINAL1 - NILAI SENTRAL)': the code riders use is the route_id
        rname = dict(zip(routes.route_id.astype(str), routes.get("route_short_name", routes.route_id).astype(str)))   # here
    tr = trips.copy(); tr["trip_id"] = tr["trip_id"].astype(str)
    troute = dict(zip(tr.trip_id, tr.route_id.astype(str)))
    def label(t):
        r = troute.get(t, t)
        return f"{r} ({rname[r]})" if rname.get(r) and rname[r] != r else r
    s = stt.copy()
    s["trip_id"], s["stop_id"] = s.trip_id.astype(str), s.stop_id.astype(str)
    s["arr"], s["dep"] = s.arrival_time.map(_secs), s.departure_time.map(_secs)
    s["pu"] = pd.to_numeric(s.get("pickup_type", 0), errors="coerce").fillna(0).astype(int) != 1
    s["do"] = pd.to_numeric(s.get("drop_off_type", 0), errors="coerce").fillna(0).astype(int) != 1
    s = s.sort_values(["trip_id", "stop_sequence"])
    by_trip = {t: g[["stop_id", "arr", "dep", "pu", "do"]].values.tolist() for t, g in s.groupby("trip_id")}

    # places: the Context chain's groups, then names the question uses
    places = {}
    for g in groups:
        ids = set().union(*[_stops_named(st, x) for x in g]) if g else set()
        if ids:
            places[" / ".join(g)] = ids
    for m in re.finditer(r"\b(?:at|from|to|reach|reaching|leave|leaving|board at)\s+(?:the\s+)?([A-Z][\w]*(?:\s+[A-Z0-9][\w]*){0,3})", question):
        lab = m.group(1).strip()
        ids = _stops_named(st, lab)
        if ids and not any(ids <= v for v in places.values()):
            places[lab] = ids
    group_of = {sid: k for k, v in places.items() for sid in v}
    out = []

    def route(t):
        return troute.get(t, t)

    # a stated connection: "an N30A reaching Terminal One at 08:54 and an N50 leaving at 09:00"
    m = re.search(r"(\w+) (?:reaching|arriving at|arrives at)\s+(.+?) at (\d{1,2}:\d{2}).*?(\w+) (?:leaving|departing|leaves)(?: at)? (\d{1,2}:\d{2})", question, re.I)
    if m:
        g = (_secs(m.group(5)) - _secs(m.group(3))) / 60
        ok = g >= gap if gap else None
        out.append((f"Stated connection: {m.group(1)} arriving {m.group(3)}, {m.group(4)} leaving {m.group(5)}: {g:g} minutes between them; "
                    + (f"the rule needs at least {gap} minutes, so it {'meets' if ok else 'does not meet'} the rule." if gap else "no minimum stated."),
                    None, "stop_times.txt", f"{m.group(3)} -> {m.group(5)}"))
    times = [_secs(x) for x in re.findall(r"\b(\d{1,2}:\d{2})\b", question)]
    keys = list(places)
    if len(keys) >= 2 and times and not m:
        origin, dest = _ends(question, keys, places, st)
        t0 = times[0]
        only = set(re.findall(r"\b([A-Z]\d{2,3}[A-Z]?)\b", question)) if re.search(r"\bonly\b|direct", question, re.I) else set()
        best = earliest(by_trip, places[origin], places[dest], t0, legs, gap * 60, group_of, route, only)
        if best:
            arr, plan = best[0]
            desc = "; then ".join(f"{label(t)} departs {name.get(a, a)} {_hms(d)}, arrives {name.get(b, b)} {_hms(x)}" for t, a, d, b, x in plan)
            out.append((f"Earliest scheduled arrival at {dest} leaving {origin} from {_hms(t0)} (at most {legs} legs, at least {gap} min "
                        f"transfer): {_hms(arr)}: {desc}.", None, "stop_times.txt", f"arrive {_hms(arr)}"))
            for arr2, plan2 in best[1:3]:
                if arr2 == arr:
                    out.append((f"Tied itinerary, also arriving {_hms(arr2)}: " + "; then ".join(
                        f"{label(t)} departs {_hms(d)} arrives {_hms(x)}" for t, a, d, b, x in plan2) + ".", None, "stop_times.txt", ""))
            if only:
                for rt in sorted(only):
                    b1 = earliest(by_trip, places[origin], places[dest], t0, 1, 0, group_of, route, {rt})
                    if b1:
                        (a1, p1) = b1[0]
                        out.append((f"Direct {rt} only: departs {_hms(p1[0][2])}, arrives {_hms(a1)}.", None, "stop_times.txt", ""))
        else:
            out.append((f"No itinerary from {origin} to {dest} from {_hms(t0)} within {legs} legs and a {gap}-minute transfer.", None, "stop_times.txt", ""))
    if len(keys) >= 2 and re.search(r"first and last|how many .* depart|departures? (?:leave|from)", question, re.I):
        a, b = keys[0], keys[-1]
        rt = set(re.findall(r"\b([A-Z]\d{2,3}[A-Z]?)\b", question))
        deps = []
        for t, rows in by_trip.items():
            if rt and route(t) not in rt:
                continue
            ia = next((i for i, r in enumerate(rows) if r[0] in places[a] and r[3]), None)
            if ia is not None and any(r[0] in places[b] and r[4] for r in rows[ia + 1:]):
                deps.append(rows[ia][2])
        deps = sorted(set(deps))
        win = re.search(r"from (\d{1,2}:\d{2}) up to,? but not including,? (\d{1,2}:\d{2})", question)
        if win:
            lo, hi = _secs(win.group(1)), _secs(win.group(2))
            w = [d for d in deps if lo <= d < hi]
            out.append((f"Departures from {a} that later stop at {b}" + (f" on {', '.join(sorted(rt))}" if rt else "") +
                        f" from {win.group(1)} up to {win.group(2)}: {len(w)} ({', '.join(_hms(d) for d in w)}).", None, "stop_times.txt", ""))
        elif deps:
            out.append((f"Scheduled departures from {a} that later stop at {b}: first {_hms(deps[0])}, last {_hms(deps[-1])} ({len(deps)} in all).",
                        None, "stop_times.txt", ""))
    return out


def _where(question, ids, st):
    """Index in the question of the first word that names one of these stops (a word of the stop name that is not
    generic), or None."""
    words = set()
    for nm in st.loc[st.stop_id.isin(ids), "stop_name"].astype(str):
        words |= {w for w in re.findall(r"[A-Z0-9]+", nm.upper()) if w not in ("TERMINAL", "STATION", "BUS", "STOP", "THE", "VIA")}
    hits = [m.start() for w in words for m in re.finditer(r"(?<![\w])" + re.escape(w) + r"(?![\w])", question, re.I)]
    return min(hits) if hits else None


def _ends(question, keys, places, st):
    """(origin, destination) among the named places: the one right after leave / from / board at / I'm at is the
    origin, the one right after to / reach / arrival at / need is the destination, else the order of mention
    (129e782e: 'leave the Port Dickson terminal ... arrival at Nilai Sentral')."""
    pos = {k: _where(question, places[k], st) for k in keys}
    pos = {k: v for k, v in pos.items() if v is not None} or {k: i for i, k in enumerate(keys)}
    def after(pat):
        best = None
        for m in re.finditer(pat, question, re.I):
            for k, v in pos.items():
                if 0 <= v - m.end() <= 25 and (best is None or v - m.end() < best[0]):
                    best = (v - m.end(), k)
        return best[1] if best else None
    o = after(r"\b(?:leave|leaving|from|board at|boarding at|i'?m at|i am at|start at|depart(?:ing)? from)\b")
    d = after(r"\b(?:to|reach|reaching|arrival at|arrive at|arriving at|need|for)\b")
    order = sorted(pos, key=pos.get)
    o = o or order[0]
    d = d if d and d != o else next((k for k in reversed(order) if k != o), o)
    return o, d


def earliest(by_trip, origin, dest, t0, legs, gap_s, group_of, route, only=frozenset()):
    """[(arrival, [(trip, board stop, dep, alight stop, arr), ...])] best first: up to `legs` trips, each transfer at a
    stop of the same named group (or the same stop) with at least `gap_s` seconds, boarding only where pickup is
    allowed and alighting only where drop-off is allowed."""
    frontier = [(t0, None, [])]                  # (time ready, stop or None for the origin group, plan)
    found = []
    for leg in range(legs):
        nxt = []
        for ready, at, plan in frontier:
            board_set = origin if at is None else {s for s, g in group_of.items() if g == group_of.get(at)} | {at}
            for t, rows in by_trip.items():
                if only and route(t) not in only or any(p[0] == t for p in plan):
                    continue
                for i, (sid, arr, dep, pu, do) in enumerate(rows):
                    if sid in board_set and pu and dep >= ready:
                        for sid2, arr2, dep2, pu2, do2 in rows[i + 1:]:
                            if not do2:
                                continue
                            step = plan + [(t, sid, dep, sid2, arr2)]
                            if sid2 in dest:
                                found.append((arr2, step))
                            elif sid2 in group_of and leg + 1 < legs:
                                nxt.append((arr2 + gap_s, sid2, step))
                        break
        frontier = sorted(nxt)[:400]
    found.sort(key=lambda x: (x[0], x[1][0][2]))
    return found


def route_facts(question, context, sids):
    """-> [(fact line, sid, locator, quote)]."""
    if not any(tools.name(s).lower().endswith(".zip") or tools.name(s).lower() in ("stop_times.txt", "pathways.txt") for s in sids):
        return []
    timetable = bool(re.search(r"\b\d{1,2}:\d{2}\b|depart|arriv|connection|journey|itinerar", question, re.I))
    station = bool(re.search(r"platform|entrance|stairs|step-?free|lift|pathway|exit", question, re.I))
    want = {"stops.txt", "routes.txt"} | ({"pathways.txt"} if station else set()) | ({"stop_times.txt", "trips.txt"} if timetable and not station else set())
    f = _feeds(sids, want)
    src = next((s for s in sids if tools.name(s).lower() in ("pathways.txt", "stop_times.txt") or tools.name(s).lower().endswith(".zip")), None)
    out = []
    try:
        out += pathway_facts(question, context, f)
    except Exception:
        pass
    try:
        out += timetable_facts(question, context, f)
    except Exception:
        pass
    return [(x, sid or src, loc, q) for x, sid, loc, q in out]
