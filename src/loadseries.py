"""A quarter-hour (or other fixed-interval) load panel: a timestamp column and one power column per client
(ElectricityLoadDiagrams: MT_003 ... MT_370 in kW per 15 min, kWh = kW / 4 per the publisher): rows per year and per
date label, the dates and clients the question names (energy, means with and without zeros, zero labels, peaks),
simultaneous totals against the separate maxima, caps and the energy above them, two-rate tariffs, first and last
positive labels, values at a label, project shortlists under a budget (24 Test rows; v13 gave 370.10 GWh for a day).
"""
import datetime as dt
import itertools
import re

import pandas as pd

import tools

MONTHS = {m: i for i, m in enumerate("january february march april may june july august september october november december".split(), 1)}


def _panel(sids):
    for sid in sids:
        if not tools.name(sid).lower().endswith(".csv"):
            continue
        try:
            d = tools.table(sid)
        except Exception:
            continue
        if len(d) < 500:
            continue
        tc = next((c for c in d.columns if re.search(r"time|date", str(c), re.I) and not pd.api.types.is_numeric_dtype(d[c])), None)
        num = [c for c in d.columns if pd.api.types.is_numeric_dtype(d[c])]
        if tc is None or len(num) < 3:
            continue
        ts = pd.to_datetime(d[tc], errors="coerce")
        if ts.notna().mean() < 0.99:
            continue
        step = ts.diff().median()
        if not (pd.Timedelta(0) < step < pd.Timedelta(days=1)) or not ts.is_monotonic_increasing:   # a load panel: increasing sub-daily labels
            continue
        return sid, d.assign(_ts=ts), tc, num, step
    return None


def _dates(q):
    out = [dt.date(int(y), MONTHS[m.lower()], int(dd)) for dd, m, y in re.findall(r"\b(\d{1,2}) (" + "|".join(MONTHS) + r") ((?:19|20)\d\d)\b", q, re.I)]
    out += [dt.date(int(y), int(m), int(dd)) for y, m, dd in re.findall(r"\b((?:19|20)\d\d)-(\d\d)-(\d\d)\b(?! \d\d:)", q)]
    return list(dict.fromkeys(out))


def load_facts(question, context, sids, dec=2):
    """-> [(fact line, sid, locator, quote)]"""
    p = _panel(sids)
    if not p:
        return []
    sid, d, tc, num, step = p
    fn = tools.name(sid)
    q = question
    h = step / pd.Timedelta(hours=1)               # 0.25 for quarter-hours: kWh = kW x 0.25 = kW / 4
    per_day = int(round(24 / h))
    out = []
    add = lambda line, loc, quote: out.append((line, sid, f"{fn}, {loc}", str(quote)[:120]))
    cl = [c for c in num if re.search(rf"\b{re.escape(c)}\b", q)]
    days = _dates(q)
    date = d["_ts"].dt.date
    lab = lambda i: str(d.loc[i, tc])
    unit = "kW"
    E = lambda s: s.sum() * h

    if re.search(r"how many (?:client )?series|how many rows|first and last timestamp|year of|timestamp\?|96 readings|every date label|row carr|rows carry", q, re.I):
        yr = d["_ts"].dt.year.value_counts().sort_index()
        cnt = date.value_counts()
        odd = cnt[cnt != per_day]
        add(f"{fn}: {len(d):,} rows, {len(num)} client columns ({', '.join(num)}); labels every {int(step / pd.Timedelta(minutes=1))} min, {per_day} per full day; "
            f"first label {lab(d.index[0])}, last label {lab(d.index[-1])}; rows per year: " + ", ".join(f"{k} {v:,}" for k, v in yr.items())
            + f"; date labels with other than {per_day} rows: " + (", ".join(f"{k} ({v})" for k, v in odd.sort_index().items()) if len(odd) <= 6 else f"{len(odd)}") + ".", tc, len(d))
    m = re.search(r"(\d+)\s+(?:points|clients)", " ".join(tools.path(s).read_text(errors="ignore")[:4000] for s in sids if tools.name(s).lower().endswith(".json")))
    if m and re.search(r"how many (?:client )?series|original dataset", q, re.I):
        add(f"The publisher metadata describes {m.group(1)} points/clients; {fn} has {len(num)} client columns.", "metadata", m.group(1))
    for day in days:
        rows = d[date == day]
        if not len(rows):
            add(f"No rows labelled {day:%Y-%m-%d} in {fn}.", tc, 0); continue
        for c in cl:
            s = rows[c]
            z = rows[s == 0]
            nz = s[s != 0]
            line = (f"{c} on rows labelled {day.day} {day:%B %Y} ({len(rows)} rows): sum of reported {unit} {s.sum():,.{dec}f}; energy = sum x {h:g} h = {E(s):,.{dec}f} kWh; "
                    f"mean of all {len(s)} values {s.mean():,.{dec}f} {unit}; mean without the {len(z)} zeros {nz.mean() if len(nz) else float('nan'):,.{dec}f} {unit}; "
                    f"max {s.max():,.{dec}f} {unit} at {lab(s.idxmax())}")
            if len(z):
                zl = [lab(i)[11:16] for i in z.index]
                line += f"; zero labels ({len(z)}): {', '.join(zl) if len(zl) <= 12 else zl[0] + ' to ' + zl[-1]}"
                inside = sum("01:00" <= t < "02:00" for t in zl)
                line += f"; {inside} of them at labels from 01:00 up to but not including 02:00, {len(z) - inside} outside"
            add(line + ".", f"{c}, {day:%Y-%m-%d}", f"{E(s):.{dec}f}")
        if len(cl) >= 2:
            tot = rows[cl].sum(axis=1)
            add(f"{' + '.join(cl)} on {day.day} {day:%B %Y}: highest simultaneous total {tot.max():,.{dec}f} {unit} at {lab(tot.idxmax())}; sum of the separate maxima "
                f"{sum(rows[c].max() for c in cl):,.{dec}f} {unit} (" + ", ".join(f"{c} {rows[c].max():,.{dec}f}" for c in cl) + f"); combined energy {E(tot):,.{dec}f} kWh.", f"{day:%Y-%m-%d}", f"{tot.max():.{dec}f}")
            cap = re.search(r"([\d,]+(?:\.\d+)?)\s*kW cap|cap .*? at ([\d,]+(?:\.\d+)?)\s*kW", q)
            if cap:
                C = float((cap.group(1) or cap.group(2)).replace(",", ""))
                ex = (tot - C).clip(lower=0)
                add(f"Cap {C:,.0f} {unit} on that combined total: {int((ex > 0).sum())} labels above it; largest excess {ex.max():,.{dec}f} {unit} at {lab(ex.idxmax())}; "
                    f"energy above the cap = sum of excesses x {h:g} h = {E(ex):,.{dec}f} kWh.", f"{day:%Y-%m-%d}", f"{E(ex):.{dec}f}")
            proj = re.findall(r"(MT_\d+) can save ([\d.]+)% at (?:a cost of )?€\s?([\d,]+)", q)
            bud = re.search(r"budget is €\s?([\d,]+)", q)
            if proj and bud:
                B = float(bud.group(1).replace(",", ""))
                base = {c: E(rows[c]) for c, _, _ in proj}
                best = None
                for k in range(len(proj) + 1):
                    for sub in itertools.combinations(proj, k):
                        cost = sum(float(x[2].replace(",", "")) for x in sub)
                        if cost <= B:
                            sav = sum(base[x[0]] * float(x[1]) / 100 for x in sub)
                            if best is None or sav > best[0]:
                                best = (sav, sub, cost)
                add("Project savings on that day's energy: " + "; ".join(f"{c} {base[c]:,.{dec}f} kWh x {pc}% = {base[c] * float(pc) / 100:,.{dec}f} kWh for €{co}" for c, pc, co in [(a, b, c_.rstrip(",")) for a, b, c_ in proj])
                    + f"; best subset within €{B:,.0f}: {' + '.join(x[0] for x in best[1]) or 'none'}, saving {best[0]:,.{dec}f} kWh at €{best[2]:,.0f}.", f"{day:%Y-%m-%d}", f"{best[0]:.{dec}f}")
        tar = re.search(r"€\s?([\d.]+)/kWh for labels before (\d\d:\d\d) and €\s?([\d.]+)/kWh", q)
        if tar and cl:
            c = cl[0]; s = rows[c]
            t0 = dt.datetime.strptime(tar.group(2), "%H:%M").time()
            early = rows["_ts"].dt.time < t0
            e1, e2 = E(s[early]), E(s[~early])
            a, b = float(tar.group(1)), float(tar.group(3))
            add(f"{c} on {day:%Y-%m-%d}: labels before {tar.group(2)}: {int(early.sum())} rows, {e1:,.{dec}f} kWh x €{a} = €{e1 * a:,.{dec}f}; remaining {int((~early).sum())} rows, "
                f"{e2:,.{dec}f} kWh x €{b} = €{e2 * b:,.{dec}f}; total €{e1 * a + e2 * b:,.{dec}f}.", f"{c}, {day:%Y-%m-%d}", f"{e1 * a + e2 * b:.{dec}f}")
    if len(days) == 2 and cl and re.search(r"compare|change|less|decline", q, re.I):
        c = cl[0]
        d0, d1 = sorted(days)
        a, b = (E(d.loc[date == x, c]) for x in (d0, d1))
        if a:
            add(f"{c} energy: {d0:%Y-%m-%d} {a:,.{dec}f} kWh, {d1:%Y-%m-%d} {b:,.{dec}f} kWh; change {b - a:+,.{dec}f} kWh, {100 * (b - a) / a:+.{dec}f}% of the {d0:%Y-%m-%d} value.", c, f"{100 * (b - a) / a:.{dec}f}%")
    for t in re.findall(r"\b((?:19|20)\d\d-\d\d-\d\d \d\d:\d\d)\b", q):
        r = d[d[tc].str.startswith(t)]
        if len(r):
            add(f"Label {r.iloc[0][tc]}: " + ", ".join(f"{c} {r.iloc[0][c]:,.{dec}f} {unit}" for c in (cl or num)) + ".", f"label {t}", t)
    if cl and re.search(r"first positive|last positive|all zero|ends with zeros|closure|operating", q, re.I):
        for c in cl:
            pos = d.index[d[c] > 0]
            yrs = d.groupby(d["_ts"].dt.year)[c].agg(lambda s: (s != 0).sum())
            add(f"{c}: first positive value at {lab(pos[0]) if len(pos) else 'none'}, last positive at {lab(pos[-1]) if len(pos) else 'none'}; nonzero rows per year: "
                + ", ".join(f"{k} {v:,}" for k, v in yrs.items()) + (f"; {len(d) - 1 - pos[-1]:,} zero rows after the last positive" if len(pos) else "") + ".", c, lab(pos[0]) if len(pos) else "")
    if re.search(r"no missing|missing values|blank", q, re.I):
        add(f"{fn}: blank cells {int(d[num].isna().sum().sum())}; zero cells per client: " + ", ".join(f"{c} {int((d[c] == 0).sum()):,}" for c in num) + ".", "all clients", int(d[num].isna().sum().sum()))
    if re.search(r"looks like [\d,]+|six-figure|decimal", q, re.I):
        raw = tools.path(sid).read_text(errors="ignore").splitlines()[:2]
        add(f"Raw first lines of {fn}: '{raw[0][:120]}' / '{raw[1][:160]}'; the separator is ';' and the decimal mark ',', so the first {cl[0] if cl else num[0]} value reads "
            f"{d.iloc[0][cl[0] if cl else num[0]]:,.6f} {unit}.", "line 2", raw[1][:60])
    return out
