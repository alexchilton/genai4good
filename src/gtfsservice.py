"""GTFS service days and named trips: active services and trips on a date (calendar flags, then calendar_dates
exceptions), the trips the question or Context names (flags, block, first and last stop times, times past 24:00, UTC),
stops by location_type, a stop's parent record, trip and route counts (routes.txt feed: 32 Test rows; 'how many trips
are active on 4 November' was answered from the whole trip table, Boxing Day with 'the data does not give').
"""
import datetime as dt
import re
from functools import lru_cache

import pandas as pd

from common import MONTHS
import tools

HOLIDAYS = {"boxing day": (12, 26), "christmas day": (12, 25), "new year's day": (1, 1), "new year’s day": (1, 1)}
DAYS = "monday tuesday wednesday thursday friday saturday sunday".split()
LOC = {0: "stop/platform", 1: "station", 2: "entrance/exit", 3: "generic node", 4: "boarding area"}
BIKES = {0: "no information", 1: "allowed", 2: "not allowed"}
WHEEL = {0: "no information", 1: "accessible", 2: "not accessible"}


def _files(sids):
    return {tools.name(s).lower(): s for s in sids if tools.name(s).lower().endswith(".txt")}


@lru_cache(maxsize=32)
def _read(sid, usecols=None):
    return pd.read_csv(tools.path(sid), dtype=str, keep_default_na=False, encoding="utf-8-sig", usecols=list(usecols) if usecols else None)


def _dates(text, year):
    out = []
    for d, mon, y in re.findall(r"\b(\d{1,2})\s+(" + "|".join(MONTHS) + r")(?:\s+((?:19|20)\d\d))?\b", text, re.I):
        out.append(dt.date(int(y or year), MONTHS[mon.lower()], int(d)))
    for name, (m, d) in HOLIDAYS.items():
        if re.search(re.escape(name), text, re.I):
            out.append(dt.date(year, m, d))
    return list(dict.fromkeys(out))


def _secs(t):
    h, m, s = (int(x) for x in t.split(":"))
    return h * 3600 + m * 60 + s


def service_facts(question, context, sids):
    """-> [(fact line, sid, locator, quote)]"""
    f = _files(sids)
    if not {"trips.txt", "calendar.txt"} <= set(f):
        return []
    q = question
    out = []
    add = lambda line, name, loc, quote, v="": out.append((line, f[name], f"{name}, {loc}", str(quote)[:120]) + ((v,) if v else ()))
    yr = re.search(r"\b(20\d\d)\b", context)
    year = int(yr.group(1)) if yr else dt.date.today().year
    cal = _read(f["calendar.txt"])
    cd = _read(f["calendar_dates.txt"]) if "calendar_dates.txt" in f else pd.DataFrame(columns=["service_id", "date", "exception_type"])
    trips = _read(f["trips.txt"])
    ask_day = re.search(r"\bactive|service day|which service|remains? after|exception|ordinary|boxing|christmas|sunday|monday|weekday", q, re.I)
    days = _dates(q, year) or (_dates(re.search(r"service day[^.]*", context).group(0), year) if re.search(r"service day", context) and ask_day else [])
    for day in days if ask_day else []:
        ds = day.strftime("%Y%m%d"); wd = DAYS[day.weekday()]
        flag = set(cal[(cal[wd] == "1") & (cal["start_date"] <= ds) & (cal["end_date"] >= ds)]["service_id"])
        ex = cd[cd["date"] == ds]
        added, removed = set(ex[ex["exception_type"] == "1"]["service_id"]), set(ex[ex["exception_type"] == "2"]["service_id"])
        active = (flag | added) - removed
        ta =trips[trips["service_id"].isin(active)]; tf = trips[trips["service_id"].isin(flag)]
        line = (f"{day.day} {day:%B %Y} is a {wd.capitalize()}. Services by the calendar.txt {wd} flag and date range: {', '.join(sorted(flag)) or 'none'} "
                f"({len(tf):,} trips, ignoring exceptions); calendar_dates.txt exceptions that day: added {', '.join(sorted(added)) or 'none'}, removed "
                f"{', '.join(sorted(removed)) or 'none'}; active after exceptions: {', '.join(sorted(active)) or 'none'} with {len(ta):,} trips "
                f"({ta['trip_id'].nunique():,} distinct trip IDs)")
        if len(active) <= 6:
            line += "; trips per active service: " + ", ".join(f"{s} {int((ta['service_id'] == s).sum()):,}" for s in sorted(active))
        add(line + ".", "calendar_dates.txt" if "calendar_dates.txt" in f else "calendar.txt", f"date {ds}", f"{len(ta)} trips")
        if re.search(r"bicycle|bike", q, re.I) and "bikes_allowed" in trips:
            add(f"bikes_allowed = 2 (not allowed): {int((ta['bikes_allowed'] == '2').sum()):,} of the {len(ta):,} trips active on {day.day} {day:%B %Y}; "
                f"{int((trips['bikes_allowed'] == '2').sum()):,} of all {len(trips):,} trips.txt records.", "trips.txt", "bikes_allowed", int((ta['bikes_allowed'] == '2').sum()))
    if re.search(r"how many trip|trip table|trip ids", q, re.I):
        add(f"trips.txt: {len(trips):,} records, {trips['trip_id'].nunique():,} distinct trip IDs, {trips['service_id'].nunique()} service IDs.", "trips.txt", "trip_id", len(trips))
    if re.search(r"end date|start date|calendar\.txt", q, re.I):
        add(f"calendar.txt: {len(cal)} services; latest end_date {cal['end_date'].max()}, earliest start_date {cal['start_date'].min()}; per service: "
            + "; ".join(f"{r.service_id} {r.start_date}-{r.end_date} " + "".join(d[:2] for d in DAYS if r[d] == "1") for _, r in cal.iterrows()) + ".", "calendar.txt", "end_date", cal["end_date"].max())

    ids = set(trips["trip_id"])
    tok = lambda text: [t for t in dict.fromkeys(x.rstrip(".") for x in re.findall(r"[\w.-]*\d[\w.-]*", text)) if t in ids]
    named = tok(q)
    if not named:                                   # the Context's labelled cases ('Replacement trip: ...', 'Through pair: ...')
        cases = re.findall(r"([A-Z][\w -]{2,30}?):\s*([^:]+?)(?=(?:\s+[A-Z][\w -]{2,30}?:)|$)", context)
        hit = [v for k, v in cases if set(re.findall(r"[a-z]{4,}", k.lower())) & set(re.findall(r"[a-z]{4,}", q.lower()))]
        named = tok(" ".join(hit)) if hit else tok(context)
    if named and re.search(r"trip|journey|arrival|depart|board|bicycle|bike|wheelchair|27:|utc|calendar date|clock|through|service day|sunday|end-to-end|remain", q, re.I):
        st = _read(f["stop_times.txt"], ("trip_id", "arrival_time", "departure_time", "stop_id", "stop_sequence")) if "stop_times.txt" in f else None
        stops = _read(f["stops.txt"]) if "stops.txt" in f else None
        sname = dict(zip(stops["stop_id"], stops["stop_name"])) if stops is not None else {}
        tz = None
        if "agency.txt" in f:
            ag = _read(f["agency.txt"]); tz = ag["agency_timezone"].iloc[0] if len(ag) else None
        sd = _dates(re.search(r"service day[^.]*", context).group(0), year) if re.search(r"service day", context) else []
        routes = _read(f["routes.txt"]) if "routes.txt" in f else None
        for t in named:
            r = trips[trips["trip_id"] == t].iloc[0]
            v = ""
            line = f"Trip {t}: route_id {r['route_id']}"
            if routes is not None:
                rr = routes[routes["route_id"] == r["route_id"]]
                if len(rr):
                    line += f" ({rr.iloc[0]['route_long_name'] or rr.iloc[0]['route_short_name']}, route_type {rr.iloc[0]['route_type']})"
            line += f", service_id {r['service_id']}, block_id {r.get('block_id') or 'blank'}"
            if "bikes_allowed" in r:
                line += f", bikes_allowed {r['bikes_allowed'] or 'blank'} ({BIKES.get(int(r['bikes_allowed']), '?') if r['bikes_allowed'] else 'no value'})"
            if "wheelchair_accessible" in r:
                line += f", wheelchair_accessible {r['wheelchair_accessible'] or 'blank'} ({WHEEL.get(int(r['wheelchair_accessible']), '?') if r['wheelchair_accessible'] else 'no value'})"
            if st is not None:
                s = st[st["trip_id"] == t].assign(seq=lambda x: x["stop_sequence"].astype(int)).sort_values("seq")
                if len(s):
                    a, b = s.iloc[0], s.iloc[-1]
                    dur = _secs(b["arrival_time"]) - _secs(a["departure_time"])
                    line += (f"; first stop {sname.get(a['stop_id'], a['stop_id'])} departs {a['departure_time']}, last stop {sname.get(b['stop_id'], b['stop_id'])} "
                             f"arrives {b['arrival_time']}; end-to-end {dur:,} s ({len(s)} stop times)")
                    h = _secs(b["arrival_time"])
                    if h >= 86400:
                        line += f"; {b['arrival_time']} is past 24:00: the next calendar date after the service day, local clock {h // 3600 - 24:02d}:{h % 3600 // 60:02d}:{h % 60:02d}"
                    if sd and tz:
                        from zoneinfo import ZoneInfo
                        base = dt.datetime.combine(sd[0], dt.time(12), ZoneInfo(tz)) - dt.timedelta(hours=12)   # GTFS: noon minus 12 h
                        loc = (base + dt.timedelta(seconds=h)).astimezone(ZoneInfo(tz))
                        line += f"; on service day {sd[0].day} {sd[0]:%B %Y} that arrival is {loc:%Y-%m-%d %H:%M:%S} {loc.tzname()} ({tz}) = {loc.astimezone(dt.timezone.utc):%Y-%m-%d %H:%M:%S} UTC"
                    if sd and re.search(r"sunday|service day|active on", q, re.I):
                        day = sd[0]; ds = day.strftime("%Y%m%d"); wd = DAYS[day.weekday()]
                        c = cal[cal["service_id"] == r["service_id"]]
                        ex = cd[(cd["date"] == ds) & (cd["service_id"] == r["service_id"])]
                        on = (len(c) and c.iloc[0][wd] == "1" and c.iloc[0]["start_date"] <= ds <= c.iloc[0]["end_date"])
                        on = (on or (ex["exception_type"] == "1").any()) and not (ex["exception_type"] == "2").any()
                        line += f"; service {r['service_id']} on {day.day} {day:%B %Y} ({wd.capitalize()}): {'active' if on else 'not active'}"
                        if len(named) == 1 and re.search(r"\bis (?:this|the|that) trip active\b", q, re.I):
                            v = "Yes" if on else "No"            # eda74293: active on Saturday, led "No."
                    if len(named) == 1 and re.search(r"\b(?:fall|land|arrive)s? on the (?:following|next) (?:calendar )?(?:date|day)\b", q, re.I):
                        v = "Yes" if h >= 86400 else "No"        # f592d5ac: arrives 24:51:00, led "No."
            add(line + ".", "trips.txt", f"trip_id = {t}", t, v)
        if len(named) >= 2 and st is not None:
            m = re.search(r"at ([A-Z][\w' ]+?)(?:\.|$)", context[context.find(named[1]):])
            a = st[st["trip_id"] == named[0]]; b = st[st["trip_id"] == named[1]]
            stn = m.group(1).strip() if m else None
            if stn and stops is not None:
                at = set(stops[stops["stop_name"].str.contains(stn, case=False, regex=False)]["stop_id"])
                ka = a[a["stop_id"].isin(at)]; kb = b[b["stop_id"].isin(at)]
                if len(ka) and len(kb):
                    gap = _secs(kb.iloc[0]["departure_time"]) - _secs(ka.iloc[-1]["arrival_time"])
                    ba, bb = (trips.loc[trips["trip_id"] == x, "block_id"].iloc[0] for x in named[:2])
                    add(f"Through pair at {stn}: {named[0]} arrives {ka.iloc[-1]['arrival_time']}, {named[1]} departs {kb.iloc[0]['departure_time']}; gap {gap:,} s; "
                        f"block_id {ba or 'blank'} and {bb or 'blank'} ({'the same block' if ba and ba == bb else 'different or blank blocks'}).", "stop_times.txt", stn, gap)
    if "stops.txt" in f and re.search(r"location_type|break down stops|stations, entrances|boarding platforms|stop/platform", q, re.I):
        stops = _read(f["stops.txt"])
        lt = stops["location_type"].replace("", "0").astype(int).value_counts().sort_index()
        add(f"stops.txt: {len(stops):,} rows by location_type (blank counted as 0): " + "; ".join(f"{k} {LOC.get(k, '?')} {v:,}" for k, v in lt.items()) + ".", "stops.txt", "location_type", len(stops))
    if "stops.txt" in f and re.search(r"parent", q, re.I):
        stops = _read(f["stops.txt"])
        by = stops.set_index("stop_id")
        for row in stops[stops["parent_station"] != ""].itertuples():
            p = by.loc[row.parent_station] if row.parent_station in by.index else None
            if p is None or row.stop_name.lower() not in q.lower():
                continue
            pw = p["stop_name"].split()[0]
            if pw.lower() in q.lower() and (row.stop_name.lower() + "") != pw.lower():
                add(f"{p['stop_name']} {row.stop_name} ({row.stop_id}): wheelchair_boarding {row.wheelchair_boarding or 'blank'}, location_type {row.location_type or 'blank'}; "
                    f"its parent {row.parent_station} ({p['stop_name']}): wheelchair_boarding {p['wheelchair_boarding'] or 'blank'}, location_type {p['location_type'] or 'blank'}.",
                    "stops.txt", f"stop_id = {row.stop_id}", row.stop_id)
                break
    if "routes.txt" in f and re.search(r"route_type|replacement", q, re.I):
        routes = _read(f["routes.txt"])
        rep = routes[routes.apply(lambda r: bool(re.search(r"replacement", " ".join(r.astype(str)), re.I)), axis=1)]
        add(f"routes.txt: {len(routes)} routes; by route_type " + ", ".join(f"{k} {v}" for k, v in routes["route_type"].value_counts().sort_index().items())
            + f"; routes whose names say replacement: {len(rep)}, by route_type " + (", ".join(f"{k} {v}" for k, v in rep["route_type"].value_counts().sort_index().items()) or "none")
            + ".", "routes.txt", "route_type", len(rep))
    return out
