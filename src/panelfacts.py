"""A daily and an hourly table of the same series (one row per date; one row per date and hour label): coverage, the
dates the question names, code columns against calendar years, totals per year and month, daily-vs-hourly
reconciliation, column identities, extremes, means per flag, and code categories (Capital Bikeshare day.csv/hour.csv:
24 Test rows; the planner looked up 'casual = 29' for '29 February 2012' and called one day's cnt the annual total).
"""
import re

import pandas as pd

from common import MONTHS
import tools

DATE = re.compile(r"\b(\d{1,2})(?:\s*[–-]\s*(\d{1,2}))?\s+(" + "|".join(MONTHS) + r")\s+((?:19|20)\d\d)\b", re.I)
HOLIDAY = {"christmas day": (12, 25), "new year's day": (1, 1), "new year’s day": (1, 1)}
HOUR_COL = re.compile(r"^(?:hr|hour|hour_of_day)$", re.I)


def _date_col(d):
    for c in d.columns:
        if not pd.api.types.is_numeric_dtype(d[c]):
            p = pd.to_datetime(d[c], errors="coerce", format="mixed")
            if p.notna().mean() > 0.95:
                return c, p.dt.normalize()
    return None, None


def _load(sids):
    """(daily, hourly) tables; dates are parsed only once some cited CSV has an hour-label column."""
    tabs = []
    for sid in sids:
        if tools.name(sid).lower().endswith(".csv"):
            try:
                tabs.append((sid, tools.table(sid)))
            except Exception:
                pass
    hcol = lambda d: next((c for c in d.columns if HOUR_COL.match(str(c)) and pd.api.types.is_integer_dtype(d[c]) and d[c].between(0, 23).all()), None)
    if not any(hcol(d) is not None for _, d in tabs):
        return None, None
    day = hour = None
    for sid, d in tabs:
        dc, dates = _date_col(d)
        if dc is None:
            continue
        d = d.assign(_date=dates)
        hc = hcol(d)
        if hc is not None:
            hour = (sid, d, dc, hc)
        elif d["_date"].is_unique:
            day = (sid, d, dc)
    return day, hour


def _named_cols(question, cols):
    """Columns the question names: the exact name, or a word of 4+ letters that starts the name ('weather' -> weathersit,
    'working days' -> workingday)."""
    q = question.lower()
    words = re.findall(r"[a-z]{4,}", q)
    flat = re.sub(r"[^a-z]", "", q)
    out = []
    for c in cols:
        n = str(c).lower()
        if re.search(rf"\b{re.escape(n)}\b", q) or (len(n) >= 4 and (n in flat or any(n.startswith(w) and len(w) >= 5 for w in words))):
            out.append(c)
    return out


def _measures(d, exclude):
    """Count columns: integers with many values that are not a row key (instant)."""
    return [c for c in d.columns if c not in exclude and pd.api.types.is_integer_dtype(d[c]) and d[c].nunique() > 50 and not d[c].is_unique]


def _dates(question):
    out = []
    for a, b, mon, yr in DATE.findall(question):
        for day in range(int(a), int(b or a) + 1):
            try:
                out.append(pd.Timestamp(int(yr), MONTHS[mon.lower()], day))
            except ValueError:
                out.append(f"{day} {mon} {yr}")           # 29 February 2011: not a calendar date
    for name, (m, dd) in HOLIDAY.items():
        for yr in re.findall(rf"{re.escape(name)}\s+((?:19|20)\d\d)", question, re.I):
            out.append(pd.Timestamp(int(yr), m, dd))
    return out


def f(x, dec=2):
    return f"{x:,.0f}" if float(x).is_integer() else f"{x:,.{dec}f}"


def panel_facts(question, sids, dec=2):
    """-> [(fact line, sid, locator, quote)]"""
    day, hour = _load(sids)
    if not hour:
        return []
    hs, h, hdc, hc = hour
    hn = tools.name(hs)
    q = question
    out = []
    # a check this module settles carries its Yes/No (verdict.final_verdict takes it over the guide's cannot_determine ->
    # "No" prior: 634441d4 "Does cnt always equal casual plus registered?" was led "No." beside "0 of 731" and "0 of 17,379")
    add = lambda line, sid, loc, quote, v="": out.append((line, sid, loc, str(quote)[:120]) + ((v,) if v else ()))
    ms = _measures(h, {hc})
    named = _named_cols(q, h.columns)
    meas = sorted(ms, key=lambda c: -h[c].mean())[:1]      # the total (cnt), never a part of it (casual)
    dates_all = pd.date_range(h["_date"].min(), h["_date"].max())
    per = h.groupby("_date")[hc].apply(set)
    absent = {dt: sorted(set(range(24)) - per.get(dt, set())) for dt in dates_all}
    n_abs = sum(len(v) for v in absent.values())
    dn = tools.name(day[0]) if day else ""

    if re.search(r"period|coverage|absent|missing|all 24|every date|blank|how many (?:hourly |daily )?(?:records|rows)|catalogue|actually in", q, re.I):
        blanks = int(h.drop(columns="_date").isna().sum().sum() + (h.drop(columns="_date").astype(str).apply(lambda s: s.str.strip()) == "").sum().sum())
        add(f"{hn}: {len(h):,} rows over {h['_date'].nunique():,} dates from {dates_all[0]:%Y-%m-%d} to {dates_all[-1]:%Y-%m-%d}; every date with all 24 hour labels "
            f"would be {len(dates_all) * 24:,} rows; absent date-hour pairs {n_abs:,} on {sum(1 for v in absent.values() if v):,} dates; "
            f"dates with no hourly row {sum(1 for v in absent.values() if len(v) == 24):,}; blank cells {blanks:,}.", hs, f"{hn}, {hdc} and {hc}", f"{len(h)} rows",
            ("No" if n_abs else "Yes") if re.search(r"all 24|every date", q, re.I) else "")
        cat = re.search(r"(\d{1,3}(?:,\d{3})+|\d{4,})\s+(?:hourly|daily)?\s*(?:records|rows)", q)
        if cat:
            c = float(cat.group(1).replace(",", ""))
            tgt = h if re.search(r"hour", q[cat.end() - 20:cat.end() + 40], re.I) or not day else day[1]
            add(f"The stated {f(c)} against the {len(tgt):,} rows in the file: difference {f(c - len(tgt))}.", hs, hn, f"{len(tgt)} rows")
        if day:
            d = day[1]
            add(f"{dn}: {len(d):,} rows, one per date, {d['_date'].min():%Y-%m-%d} to {d['_date'].max():%Y-%m-%d}.", day[0], f"{dn}, {day[2]}", f"{len(d)} rows")

    for dt in _dates(q):
        if isinstance(dt, str):
            add(f"{dt} is not a calendar date.", hs, hn, dt); continue
        rows = h[h["_date"] == dt]
        lab = f"{dt.day} {dt:%B %Y}"
        if rows.empty:
            add(f"{lab}: 0 rows in {hn}" + (f"; {'in' if (day[1]['_date'] == dt).any() else 'not in'} {dn}." if day else "."), hs, hn, "0 rows"); continue
        hrs = sorted(rows[hc])
        ab = absent.get(dt, [])   # 0e000229: "absent hour labels: 4" was read as four labels missing
        line = (f"{lab} in {hn}: {len(rows)} rows, first hour label {hrs[0]}, last hour label {hrs[-1]}; "
                + (f"{len(ab)} of the 24 hour labels absent: hour label{'s' if len(ab) > 1 else ''} {', '.join(map(str, ab))}" if ab else "no hour label absent"))
        if ms:
            line += "; " + ", ".join(f"{c} total {f(rows[c].sum())}" for c in ms)
        add(line + ".", hs, f"{hn}, {hdc} = {dt:%Y-%m-%d}", f"{len(rows)} rows", "No" if re.search(r"\bdrop\w*\b.{0,30}altogether", q, re.I) else "")
        if day:
            dr = day[1][day[1]["_date"] == dt]
            if not dr.empty:
                r = dr.iloc[0]
                show = [c for c in day[1].columns if c not in ("_date", day[2])]
                add(f"{lab} in {dn}: " + ", ".join(f"{c} {r[c]}" for c in show) + ".", day[0], f"{dn}, {day[2]} = {dt:%Y-%m-%d}", r[day[2]])
        for c in [c for c in named if pd.api.types.is_float_dtype(h[c])] if re.search(r"\bmean|average", q, re.I) else []:
            v = rows[c]; dv = day[1].loc[day[1]["_date"] == dt, c] if day and c in day[1] else pd.Series(dtype=float)
            add(f"{lab}, {c}: mean over the {len(v)} recorded hours {v.mean():.6f}; with 0 for each absent hour, divided by 24: {v.sum() / 24:.6f}"
                + (f"; {dn} value {dv.iloc[0]:.6f}" if len(dv) else "") + ".", hs, f"{hn}, {c}", f"{v.mean():.6f}")

    rates = [(float(v), c) for v, w in re.findall(r"(\d+(?:\.\d+)?)\s+(?:[a-z]+\s+)?per\s+([a-z]+)", q, re.I)
             for c in _named_cols(w, ms)]
    nd = [dt for dt in _dates(q) if not isinstance(dt, str)]
    if rates and nd:
        rows = h[h["_date"].isin(nd)]
        parts = [(v, c, rows[c].sum()) for v, c in rates]
        tot = sum(v * n for v, c, n in parts)
        line = "Rates on the named dates' " + hn + " rows: " + "; ".join(f"{c} {f(n)} x {v:g} = {f(v * n)}" for v, c, n in parts)
        fee = re.search(r"plus\s+(\d+(?:\.\d+)?)\s+(?:[a-z]+\s+)?for each (?:of (?:those|these|the) )?dates? with at least one", q, re.I)
        if fee and meas:
            k = int((rows.groupby("_date")[meas[0]].sum() > 0).sum())
            line += f"; {k} of the {len(nd)} dates have at least one {meas[0]}: {k} x {float(fee.group(1)):g} = {f(k * float(fee.group(1)))}"
            tot += k * float(fee.group(1))
        add(line + f"; total {f(tot)}.", hs, f"{hn}, {', '.join(c for _, c, _ in parts)}", f(tot))
    src = day if day else (hs, h, hdc)
    s, d, sdc = src
    sn = tools.name(s)
    for c in _named_cols(q, d.columns):
        if pd.api.types.is_integer_dtype(d[c]) and d[c].nunique() <= 4 and re.search(r"\bcodes?\b|\bmap|stand for|what does \w+ (?:\d+ )?mean", q, re.I):
            g = d.groupby(c)["_date"].agg(["min", "max", "count"])
            add(f"{c} codes in {sn}: " + "; ".join(f"{c} {k}: {r['min']:%Y-%m-%d} to {r['max']:%Y-%m-%d} ({r['count']:,} rows)" for k, r in g.iterrows()) + ".",
                s, f"{sn}, {c}", "; ".join(map(str, g.index)))
    ms_d = [c for c in _measures(d, {hc}) if c in ms] or ms
    md = next((c for c in meas if c in d), ms_d[-1] if ms_d else None)
    if md and re.search(r"annual|per year|each year|grow|from (?:19|20)\d\d to", q, re.I):
        y = d.groupby(d["_date"].dt.year)[md].sum()
        line = f"{md} per calendar year in {sn}: " + "; ".join(f"{k} {f(v)}" for k, v in y.items())
        if len(y) == 2:
            a, b = y.iloc[0], y.iloc[1]
            line += f"; change {f(b - a)}, {100 * (b - a) / a:.{dec}f}% of {y.index[0]}"
        add(line + ".", s, f"{sn}, {md} by year", f(y.iloc[-1]))
    if md and re.search(r"\bmonth", q, re.I):
        yrs = [int(x) for x in re.findall(r"\b((?:19|20)\d\d)\b", q)] or sorted(d["_date"].dt.year.unique())
        for yr in yrs:
            g = d[d["_date"].dt.year == yr].groupby(d["_date"].dt.month)[md].sum()
            if len(g):
                add(f"{md} per calendar month of {yr} in {sn}: highest {pd.Timestamp(yr, g.idxmax(), 1):%B} {f(g.max())}, lowest "
                    f"{pd.Timestamp(yr, g.idxmin(), 1):%B} {f(g.min())}.", s, f"{sn}, {md} by month", f(g.max()))
    if day and md and md in h and re.search(r"reconcil|daily (?:rental |cnt )?totals?\b.{0,60}\bhourly|hourly\b.{0,60}\bdaily (?:rental |cnt )?totals?", q, re.I):
        hd = h.groupby("_date")[md].sum()
        dd = day[1].set_index("_date")[md]
        diff = (dd - hd.reindex(dd.index).fillna(0)) != 0
        add(f"{md} total: {dn} {f(dd.sum())}, {hn} {f(h[md].sum())}; dates whose {dn} {md} differs from the sum of their {hn} rows: {int(diff.sum()):,}.",
            hs, f"{dn} and {hn}, {md}", f"{int(diff.sum())} dates")
    if re.search(r"equal|\bplus\b|sum of", q, re.I):
        nm = sorted([x for x in named if x in ms], key=lambda x: -h[x].mean())
        for c in nm[:1]:
            others = nm[1:]
            if len(others) == 2:
                pairs = [(sid, t, int((t[c] != t[others[0]] + t[others[1]]).sum())) for sid, t in ([(day[0], day[1])] if day else []) + [(hs, h)]]
                v = ("Yes" if all(b == 0 for _, _, b in pairs) else "No") if re.search(r"\balways\b|\bevery\b|\bdoes\b.{0,40}\bequal", q, re.I) else ""
                for sid, t, bad in pairs:
                    add(f"{tools.name(sid)}: rows where {c} is not {others[0]} + {others[1]}: {bad:,} of {len(t):,}"
                        + (f" ({c} equals {others[0]} + {others[1]} on every row)" if bad == 0 else "") + ".", sid, f"{tools.name(sid)}, {c}", f"{bad} rows", v)
                break
    if md and re.search(r"highest|lowest|(?<!at )\bleast\b|peak|busiest|quietest", q, re.I) and not re.search(r"\bhour (?:label )?(?:has|with)|which hour|\bmonth|\bmean|average", q, re.I):
        for which in (["lowest"] if re.search(r"lowest|(?<!at )\bleast\b|quietest", q, re.I) else ["highest"]):
            i = d[md].idxmin() if which == "lowest" else d[md].idxmax()
            r = d.loc[i]
            parts = [f"{c} {f(r[c])} ({100 * r[c] / r[md]:.{dec}f}% of {md})" for c in ms_d if c != md and r[md]]
            nh = int((h["_date"] == r["_date"]).sum())
            add(f"{which.capitalize()} {md} in {sn}: {r['_date']:%Y-%m-%d} with {f(r[md])}" + (f"; {', '.join(parts)}" if parts else "")
                + f"; {nh} rows in {hn} that date (absent hour labels: {', '.join(map(str, absent.get(r['_date'], []))) or 'none'}).", s, f"{sn}, {md}", f(r[md]))
    flags = [c for c in _named_cols(q, h.columns) if pd.api.types.is_integer_dtype(h[c]) and set(h[c].unique()) <= {0, 1}]
    if md and flags and re.search(r"\bmean|average", q, re.I):
        fl = flags[0]
        if day and fl in day[1] and not re.search(r"\bhour", q, re.I):
            g = day[1].groupby(fl)[md].agg(["mean", "count"])
            add(f"Mean daily {md} in {dn} by {fl}: " + "; ".join(f"{fl} {k}: {r['mean']:.{dec}f} over {int(r['count']):,} dates" for k, r in g.iterrows()) + ".",
                day[0], f"{dn}, {md} by {fl}", f"{g['mean'].iloc[-1]:.{dec}f}")
        hrq = re.search(r"\bhour (?:label )?(\d{1,2})\b", q, re.I)
        if hrq:
            hr = int(hrq.group(1))
            for k in (1, 0) if re.search(r"working day|workingday", q, re.I) else sorted(h[fl].unique()):
                rows = h[(h[hc] == hr) & (h[fl] == k)]
                ndates = (day[1][fl] == k).sum() if day and fl in day[1] else h.loc[h[fl] == k, "_date"].nunique()
                add(f"Hour {hr}, {fl} {k}: {len(rows):,} recorded rows, mean {md} {rows[md].mean():.{dec}f}; over all {ndates:,} dates with {fl} {k} "
                    f"(0 for an absent hour) {rows[md].sum() / ndates:.{dec}f}.", hs, f"{hn}, {hc} = {hr}, {fl} = {k}", f"{rows[md].mean():.{dec}f}")
                if not re.search(r"other days|non-working", q, re.I):
                    break
        elif re.search(r"\bhour", q, re.I):
            for k, g in h.groupby(fl):
                mh = g.groupby(hc)[md].mean()
                add(f"{fl} {k} in {hn}: highest mean {md} at hour label {mh.idxmax()}, {mh.max():.{dec}f} over {int((g[hc] == mh.idxmax()).sum()):,} recorded rows.",
                    hs, f"{hn}, {md} by {hc}, {fl} = {k}", f"{mh.max():.{dec}f}")
    for mt in re.finditer(r"\b([a-z]{4,})(?:\s+(?:category|code|class|value|situation))?\s+(\d{1,2})\b", q, re.I):
        cols = [c for c in _named_cols(mt.group(1), h.columns) if c != hc and pd.api.types.is_integer_dtype(h[c]) and h[c].nunique() <= 12]
        if cols and md and re.search(r"examples|how many|\bmean|average|number of|\brows", q, re.I):
            c, v = cols[0], int(mt.group(2))
            for sid, t in [(hs, h)] + ([(day[0], day[1])] if day and c in day[1] else []):
                rows = t[t[c] == v]
                none_q = re.search(r"\bno (?:rentals|rides|trips|records)\b|\bzero\b", q, re.I)   # 25f916dc: "does category 4 mean no rentals"
                add(f"{tools.name(sid)}: {len(rows):,} rows with {c} = {v}" + (f", mean {md} {rows[md].mean():.{dec}f}; dates: "
                    + ", ".join(sorted({f'{x:%Y-%m-%d}' for x in rows['_date']})[:6]) if len(rows) else "") + ".", sid, f"{tools.name(sid)}, {c} = {v}", f"{len(rows)} rows",
                    "No" if none_q and len(rows) and rows[md].sum() > 0 else "")
            break
    key = next((c for c in _named_cols(q, h.columns) if h[c].is_unique), None)
    if key and re.search(r"\bjoin|\bkey\b|refer", q, re.I):
        n = re.search(rf"{key}\s+(\d+)", q)
        v = int(n.group(1)) if n else 1
        jv = "No" if day and key in day[1] and re.search(r"\bjoin", q, re.I) else ""   # befcb93c: instant is each file's own row index
        for sid, t, extra in ([(day[0], day[1], [])] if day and key in day[1] else []) + [(hs, h, [hc])]:
            r = t[t[key] == v]
            if len(r):
                add(f"{tools.name(sid)}: {key} {v} is " + ", ".join(f"{c} {r.iloc[0][c]}" for c in [ (day[2] if sid != hs else hdc)] + extra)
                    + (f" ({key} is this file's own record index, so the same {key} names different records in the two files)" if jv else "") + ".",
                    sid, f"{tools.name(sid)}, {key} = {v}", v, jv)
    pos = re.search(r"\b(first|last) hourly (?:row|record)", q, re.I)
    if pos:
        r = h.iloc[0] if pos.group(1).lower() == "first" else h.iloc[-1]
        cols = [c for c in named if c not in (hc, "_date")] or [c for c in h.columns if c != "_date"]
        add(f"{pos.group(1).capitalize()} row of {hn} ({hdc} {r[hdc]}, {hc} {r[hc]}): " + ", ".join(f"{c} {r[c]}" for c in cols) + ".", hs, f"{hn}, row {r.name + 2}", r[hdc])
    return out
