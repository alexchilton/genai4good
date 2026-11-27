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

def _step_free(context):
    m = re.search(r"step-free model permits modes? ([\d,\s and]+)", context, re.I)
    return {int(x) for x in re.findall(r"\d+", m.group(1))} if m else {1, 3, 5, 6, 7}


UNRESTRICTED_Q = re.compile(r"without (?:any )?mode restrictions?|unrestricted|all modes|any mode|stairs allowed|including stairs", re.I)
STEPFREE_Q = re.compile(r"without stairs|step-?free|no stairs|stair-?free", re.I)


def _models(question, context):
    """[(None or allowed modes)] the question asks for, in its order. The Context's 'Use the step-free model unless stated
    otherwise' makes step-free the default (Bonbeach: the return over the stairs gave 36 s for the step-free 162 s,
    f0432119); 'first without mode restrictions and then using our model without stairs' asks for both (efe36c44)."""
    q = question
    hits = [(m.start(), None) for m in UNRESTRICTED_Q.finditer(q)] + [(m.start(), "sf") for m in STEPFREE_Q.finditer(q)]
    kinds = list(dict.fromkeys(k for _, k in sorted(hits)))
    if not kinds:
        kinds = ["sf"] if re.search(r"step-free model unless stated otherwise", context, re.I) else [None]
    out = []
    for k in kinds:
        allowed = _step_free(context) if k == "sf" else None
        if re.search(r"exclud\w* (?:all )?lift|without (?:the )?lifts?|no lifts?", q, re.I):
            allowed = (allowed or set(MODE)) - {5}
        out.append(allowed)
    return out


def _modes(question, context):
    return _models(question, context)[0]


def pathway_facts(question, context, f, allowed="auto", all_bidirectional=False):
    pw, st = f.get("pathways.txt"), f.get("stops.txt")
    if pw is None or st is None:
        return []
    st = st.copy()
    st["stop_id"] = st["stop_id"].astype(str)
    lt = pd.to_numeric(st.get("location_type"), errors="coerce").fillna(0).astype(int)
    name = dict(zip(st.stop_id, st.stop_name.astype(str)))
    if allowed == "auto":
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
        if int(r.is_bidirectional) == 1 or all_bidirectional:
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
                    dist[v] = d + t; prev[v] = (u, (m, t, u, v)); heapq.heappush(h, (d + t, v))
        return None

    def legs(path):                              # each leg with its two stops: 'which leg is the lift' has one leg to
        return "; ".join(f"leg {i} {MODE.get(m, m)} {name.get(u, u)} ({u}) to {name.get(v, v)} ({v}) {t:g} s"   # cite, not
                         for i, (m, t, u, v) in enumerate(path, 1))   # a 162 s total (235dcbfa answered the total)

    q = question
    plat = re.search(r"platform\s*(\d+)", q, re.I)
    ctx_stop = re.search(r"platform\s*(\d+),\s*stop\s*([\w:]+)", context, re.I)
    targets = set()
    if plat and ctx_stop and ctx_stop.group(1) == plat.group(1):
        targets = {ctx_stop.group(2)}
    pair = re.search(r"entrance\s+([\w:]+)\s+to\s+platform\s*(\d+),\s*stop\s*([\w:]+)", context, re.I)
    if not plat and pair and len(re.findall(r"platform\s*\d+,\s*stop", context, re.I)) == 1:
        targets = {pair.group(3)}                # the Context's one entrance -> platform pair when the question names
                                                 # no platform ("the latest start at the Williams St entrance", b97306eb)
    ctx_pl = re.findall(r"platform\s*\d+,\s*stop\s*([\w:]+)", context, re.I)
    if not targets and not plat and len(ctx_pl) == 1:    # 'the correct modelled return' names no platform; the Context's one
        targets = {ctx_pl[0]}                            # 'Bonbeach: platform 2, stop 11229' does (e0f35594, 235dcbfa)
    ent_named = [sid for sid, nm in name.items() if lt[st.stop_id == sid].iloc[0] == 2 and re.search(r"(?<![\w])" + re.escape(nm) + r"(?![\w])", q)] \
        if len(name) < 20000 else []
    ctx_ent = [x for x in re.findall(r"\bentrance\s+([\w:]+)", context, re.I) if x in name]
    if not ent_named:                                    # 'Station St entrance vic:rail:BON_EN3' in the Context
        ent_named = ctx_ent[:1]
    elif len(ent_named) > 1 and set(ctx_ent) & set(ent_named):   # four Bonbeach entrances are all 'Station St'; the Context
        ent_named = [x for x in ent_named if x in ctx_ent]       # names BON_EN3 (f0432119 took the lift entrance LI2)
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
    if station and ent_named:                    # "La Trobe St" names entrances at three stations; keep the target's
        par_of = dict(zip(st.stop_id, st.parent_station.astype(str)))
        ent_named = [x for x in ent_named if par_of.get(x) == station] or ent_named
    if pair and pair.group(1) in ent_named and pair.group(3) in targets:
        ent_named = [pair.group(1)]              # two stops are called "Williams St"; the Context names the entrance id
    sources = ent_named or list(st[(st.parent_station.astype(str) == station) & (lt == 2)].stop_id)
    rules = ("step-free modes " + ",".join(map(str, sorted(allowed))) if allowed is not None else "all modes") + (
        ", every pathway made bidirectional (hypothetical)" if all_bidirectional else "")
    out, res, backs = [], [], []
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
                backs.append((rb[0], s))
                out.append((f"From {name.get(next(iter(targets)), 'the platform')} ({next(iter(targets))}) to entrance {name[s]} ({s}), {rules}: {rb[0]:g} s "
                            f"({legs(rb[2])}).", None, "pathways.txt", f"{s} {rb[0]:g}s"))
    res.sort()
    for d, s, r in res[:6]:
        out.append((f"From entrance {name[s]} ({s}) to {name.get(r[1], r[1])} ({r[1]}), {rules}: {d:g} s "
                    f"({legs(r[2])}).", None, "pathways.txt", f"{s} -> {r[1]} {d:g}s"))
    if len(res) >= 2:
        out.insert(0, (f"Fastest entrance under {rules}: {name[res[0][1]]} ({res[0][1]}), {res[0][0]:g} s; next {name[res[1][1]]} "
                       f"({res[1][1]}), {res[1][0]:g} s.", None, "pathways.txt", ""))
    if back and res and backs:                   # "the same route time out and back?": the two minima side by side
        (d_in, s_in), (d_out, s_out) = min((d, s) for d, s, _ in res), min(backs)
        same = abs(d_in - d_out) < 1e-9
        out.insert(0, (f"Minimum from the platform to {name[s_out]}: {d_out:g} s (via {s_out}); minimum from {name[s_in]} to the platform: "
                       f"{d_in:g} s (via {s_in}); the two directions {'take the same time' if same else 'differ by %g s' % abs(d_in - d_out)}.",
                       None, "pathways.txt", f"{d_out:g}s / {d_in:g}s", ("Yes" if same else "No") if re.search(r"\bsame\b", q, re.I) else ""))
    route_q = bool(re.search(r"\b(?:is there|does|do|can|could)\b[^?]*\broute\b", q, re.I))
    if not res and sources:                      # a route-existence question is settled by the search, not the guide (5affc88c)
        names = list(dict.fromkeys(name[s] for s in sources))
        out.append((f"No route from {', '.join(names[:4])} ({len(sources)} entrance stop{'s' if len(sources) > 1 else ''}) to "
                     f"{', '.join(name.get(t, t) + ' (' + t + ')' for t in sorted(targets))} under {rules}; a stop's accessibility flag is "
                     f"not a modelled route.", None, "pathways.txt", "", "No" if route_q else ""))
    elif res and route_q and not back:
        out[0] = out[0][:4] + ("Yes",)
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
                    None, "stop_times.txt", f"{m.group(3)} -> {m.group(5)}", "" if ok is None else ("Yes" if ok else "No")))
    times = [_secs(x) for x in re.findall(r"\b(\d{1,2}:\d{2})\b", question)]
    keys = list(places)
    # a stated delay: "only the 07:30 N50 reaches Nilai Sentral three minutes late ... Can I still reach KLIA2 by 08:45?"
    # (6bf68aff: read as a journey from Nilai Sentral at 07:30, "no itinerary", led "No." where the 07:30 N52 still makes it)
    dl = re.search(r"\b(\d{1,2}:\d{2}) ([A-Z]\d{2,3}[A-Z]?) (?:reaches|arrives at|gets to) (.+?) (\w+) minutes? late\b", question)
    by = re.search(r"\bby (\d{1,2}:\d{2})\b", question)
    if dl and groups and len(keys) >= 2 and not m:
        t_d, rt_d, n_d = _secs(dl.group(1)), dl.group(2), _num(dl.group(4))
        at = next((k for k in keys if _stops_named(st, dl.group(3)) & places[k]), None)
        origin, dest = keys[0], keys[-1]
        late = {}
        for t, rows in by_trip.items():
            if route(t) != rt_d or not any(r[0] in places[origin] and r[2] == t_d for r in rows):
                continue
            hit = False
            late[t] = []
            for r in rows:
                hit = hit or (at is not None and r[0] in places[at])
                late[t].append([r[0], r[1] + 60 * n_d * hit, r[2] + 60 * n_d * hit, r[3], r[4]])
        if late and n_d:
            sched = earliest(by_trip, places[origin], places[dest], t_d, legs, gap * 60, group_of, route)
            delayed = earliest({**by_trip, **late}, places[origin], places[dest], t_d, legs, gap * 60, group_of, route)
            def show(best):
                arr, plan = best
                return f"{_hms(arr)}: " + "; then ".join(f"{label(t)} departs {name.get(a, a)} {_hms(d)}, arrives {name.get(b, b)} {_hms(x)}" for t, a, d, b, x in plan)
            line = (f"With the {dl.group(1)} {rt_d} arriving {at or dl.group(3)} {n_d} minutes late (only that trip delayed; at most {legs} legs, "
                    f"at least {gap} min transfer), leaving {origin} from {dl.group(1)}: ")
            if sched:
                line += f"on schedule the earliest arrival at {dest} is {show(sched[0])}. "
            v = ""
            if delayed:
                ok = [b for b in delayed if not by or b[0] <= _secs(by.group(1))]
                line += f"With the delay the earliest arrival is {show(delayed[0])}"
                if by:
                    line += f" ({'by' if ok else 'after'} {by.group(1)})"
                    v = f"~reachable:{int(bool(ok))}@{dest.split(' / ')[0]}|{dest}"
                own = [b for b in delayed if b[1][0][0] in late]
                if own and own[0] is not delayed[0]:
                    line += f"; staying with the delayed {rt_d} arrives {show(own[0])}"
            else:
                line += f"with the delay no itinerary reaches {dest}"
                v = f"~reachable:0@{dest.split(' / ')[0]}|{dest}" if by else ""
            out.append((line + ".", None, "stop_times.txt", "delay", v) if v else (line + ".", None, "stop_times.txt", "delay"))
            m = dl                                   # the generic search below would start from the delayed stop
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
    rt = set(re.findall(r"\b([A-Z]\d{2,3}[A-Z]?)\b", question))
    if len(keys) == 1 and rt and re.search(r"how many|departures?|first and last", question, re.I):
        a = keys[0]                              # one named stop and a route: its departures where the trip goes on
        bound = re.search(r"\b([\w-]+)-bound\b|\btowards?\s+([A-Z][\w]*)", question)   # (524c7138 "airport-bound N57")
        word = (bound.group(1) or bound.group(2)).lower() if bound else ""
        pat = re.compile(AIRPORT if word == "airport" else re.escape(word), re.I) if word else None
        deps, onward = [], set()
        for t, rows in by_trip.items():
            if route(t) not in rt:
                continue
            ia = next((i for i, r in enumerate(rows) if r[0] in places[a] and r[3]), None)
            later = rows[ia + 1:] if ia is not None else []
            if not any(r[4] for r in later):
                continue                         # the trip ends here: it goes the other way
            names = {name.get(r[0], r[0]) for r in later}
            if pat and not any(pat.search(n) for n in names):
                continue
            deps.append(rows[ia][2]); onward |= {name.get(later[-1][0], later[-1][0])}
        deps = sorted(set(deps))
        times = re.findall(r"\b(\d{1,2}:\d{2})\b", question)
        excl = re.search(r"not including|before|until", question, re.I)
        if len(times) >= 2 and deps:
            lo, hi = _secs(times[0]), _secs(times[1])
            w = [d for d in deps if lo <= d and (d < hi if excl else d <= hi)]
            out.append((f"Departures from {a} on {', '.join(sorted(rt))} that continue to {', '.join(sorted(onward))}, from {times[0]} "
                        f"{'up to but not including' if excl else 'to'} {times[1]}: {len(w)}" + (f" ({', '.join(_hms(d) for d in w)})" if w else "") + ".",
                        None, "stop_times.txt", f"{len(w)} departures"))
        elif deps:
            out.append((f"Departures from {a} on {', '.join(sorted(rt))} that continue to {', '.join(sorted(onward))}: first {_hms(deps[0])}, "
                        f"last {_hms(deps[-1])} ({len(deps)} in all).", None, "stop_times.txt", ""))
    return out


AIRPORT = r"airport|\bKLIA|international|\bintl\b|\baeroporto|\bflughafen"   # an "airport-bound" trip names its airport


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


RADIUS_Q = re.compile(r"within\s+(\d+(?:\.\d+)?)\s*(?:m|metres|meters)\b", re.I)
NEAREST_Q = re.compile(r"\b(?:closest|nearest)\b[^?]*\bentrances?\b|\bentrances?\b[^?]*\b(?:closest|nearest)\b", re.I)


def spatial_facts(question, context, f):
    """Straight-line facts on stops.txt, WGS84 ellipsoidal (pyproj Geod), boundary included, blank location_type = 0:
    the entrances (location_type 2) of the centre stop's parent station by distance ('Which entrance is closest to platform
    9 in a straight line', 983581ce: sEN4 119.62 m), and the records within a radius in all roles, the stop/platform ones,
    and their station keys (parent_station, else the stop's own id) ('Within 100 metres of Flagstaff platform 1', cdfaa432:
    13 / 5 / 1). The planner had no distance operation for either."""
    st = f.get("stops.txt")
    near, rad = NEAREST_Q.search(question), RADIUS_Q.search(question)
    if re.search(r"(?:rather than|not|instead of) (?:the )?(?:closest|nearest)", question, re.I):
        near = None                              # 'the fastest route ... rather than the closest entrance on a map' (a7b050e8)
    if st is None or not (near or rad):
        return []
    m = (re.search(r"radius centre:\s*stop\s*([\w:]+)", context, re.I) or re.search(r"platform\s*\d+,\s*stop\s*([\w:]+)", context, re.I))
    if not m:
        return []
    from pyproj import Geod
    st = st.copy(); st["stop_id"] = st["stop_id"].astype(str)
    c = st[st.stop_id == m.group(1)]
    if len(c) != 1:
        return []
    c = c.iloc[0]
    lat, lon = pd.to_numeric(st.stop_lat, errors="coerce"), pd.to_numeric(st.stop_lon, errors="coerce")
    ok = lat.notna() & lon.notna()
    g = Geod(ellps="WGS84")
    d = pd.Series(float("nan"), index=st.index)
    d[ok] = g.inv([float(c.stop_lon)] * int(ok.sum()), [float(c.stop_lat)] * int(ok.sum()), lon[ok].tolist(), lat[ok].tolist())[2]
    lt = pd.to_numeric(st.get("location_type"), errors="coerce").fillna(0).astype(int)
    par = st.get("parent_station").astype("string").str.strip()
    nm = st.stop_name.astype(str)
    out = []
    if near:
        ps = str(c.parent_station) if pd.notna(c.parent_station) else None
        e = st[(lt == 2) & (par == ps)].assign(dist_m=d).sort_values("dist_m") if ps else st.iloc[0:0]
        if len(e):
            out.append((f"Entrances (location_type 2) of {ps} by straight-line WGS84 distance to stop {c.stop_id} ({c.stop_name}): "
                        + "; ".join(f"{r.stop_id} {r.stop_name} {r.dist_m:.2f} m" for r in e.head(4).itertuples()) + f" ({len(e)} entrances).",
                        None, "stops.txt", f"{e.iloc[0].stop_id} {e.iloc[0].dist_m:.2f} m"))
    if rad:
        R = float(rad.group(1)); w = d <= R + 1e-9
        sp = w & (lt == 0)
        keys = set(par[sp].where(par[sp].notna() & (par[sp] != ""), st.stop_id[sp]))
        out.append((f"Within {R:g} m of stop {c.stop_id} (WGS84, boundary included): {int(w.sum())} stops.txt records in all roles; "
                    f"stop/platform records (location_type 0 or blank) {int(sp.sum())} ({', '.join(st.stop_id[sp].tolist()[:12])}); "
                    f"station keys after collapsing those by parent_station: {len(keys)} ({', '.join(sorted(map(str, keys))[:6])}).",
                    None, "stops.txt", f"{int(w.sum())} / {int(sp.sum())} / {len(keys)}"))
    return out


def route_facts(question, context, sids):
    """-> [(fact line, sid, locator, quote[, verdict])]: a verdict "Yes"/"No" when the line settles the question's check."""
    if not any(tools.name(s).lower().endswith(".zip") or tools.name(s).lower() in ("stop_times.txt", "pathways.txt") for s in sids):
        return []
    timetable = bool(re.search(r"\b\d{1,2}:\d{2}\b|depart|arriv|connection|journey|itinerar", question, re.I))
    station = bool(re.search(r"platform|entrance|stairs|step-?free|lift|pathway|exit", question, re.I))
    want = {"stops.txt", "routes.txt"} | ({"pathways.txt"} if station else set()) | ({"stop_times.txt", "trips.txt"} if timetable and not station else set())
    f = _feeds(sids, want)
    src = next((s for s in sids if tools.name(s).lower() in ("pathways.txt", "stop_times.txt") or tools.name(s).lower().endswith(".zip")), None)
    out = []
    try:
        for allowed in _models(question, context):          # each model the question asks for
            out += pathway_facts(question, context, f, allowed)
        if re.search(r"\b(?:every|all) pathways? (?:made |set )?bidirectional|made every pathway bidirectional", question, re.I):
            out += pathway_facts(question, context, f, _modes(question, context), all_bidirectional=True)   # e0f35594
    except Exception:
        pass
    try:
        out += spatial_facts(question, context, f)
    except Exception:
        pass
    try:
        out += timetable_facts(question, context, f)
    except Exception:
        pass
    return [(x, sid or src, loc, q, *v) for x, sid, loc, q, *v in out]
