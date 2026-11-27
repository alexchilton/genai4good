"""Snapshot tables whose methods note defines an annualised energy proxy as floor area x intensity (Dublin certificates:
'multiply the listed floor area in m2 by the listed heating and/or electricity intensity', 'a common cohort means names
present in all three snapshots', 'a floor-area-weighted electricity mean is sum(area x electricity)/sum(area)').
The planner never multiplied two columns: five labelled Test rows had no proxy at all (81ab7dfe, b7a5258c, 8720ea1f,
e1ade73c, 6a0c9fc4). Python computes, per snapshot year: the proxy of each building the question names, the proxy summed
over every row and over the common cohort, the largest proxy, and the simple and area-weighted intensity means.
"""
import re

import pandas as pd

import tools

DEFINES = re.compile(r"annuali[sz]ed energy proxy", re.I)


def _note(sids):
    for s in sids:
        if tools.name(s).lower().endswith((".md", ".txt")):
            t = tools.text(s)
            if DEFINES.search(t):
                return t
    return None


def _col(df, *words):
    return next((c for c in df.columns if all(w in str(c).lower() for w in words)), None)


def _fmt(x):
    return f"{x:,.2f}"


def proxy_facts(question, context, sids, dec=2):
    note = _note(sids)
    if note is None or not re.search(r"proxy|annuali[sz]ed|weighted|average|\bmean\b|cohort|reduction|\bcut\b", question, re.I):
        return []
    snaps = {}
    for s in sids:
        n = tools.name(s)
        y = re.findall(r"(?<!\d)((?:19|20)\d\d)(?!\d)", n)
        if n.lower().endswith(".csv") and len(y) == 1:
            try:
                df = tools.table(s)
            except Exception:
                continue
            if _col(df, "building") and _col(df, "m²") or _col(df, "m2"):
                snaps[y[0]] = (s, n, df)
    if len(snaps) < 1:
        return []
    want = [k for k, w in (("heating", r"heat"), ("electricity", r"electric")) if re.search(w, question, re.I)] or ["heating", "electricity"]
    label = " + ".join(want)
    out = []
    names_q = set()
    for y, (s, n, df) in snaps.items():
        b = _col(df, "building")
        names_q |= {x for x in df[b].astype(str) if len(x) > 3 and x.lower() in question.lower()}
    common = set.intersection(*(set(df[_col(df, "building")].astype(str)) for _, _, df in snaps.values())) if len(snaps) >= 2 else set()
    for y in sorted(snaps):
        s, n, df = snaps[y]
        b, a = _col(df, "building"), _col(df, "m²") or _col(df, "m2")
        cols = {k: _col(df, k[:4]) for k in want}
        if any(c is None for c in cols.values()):
            continue
        num = lambda c: pd.to_numeric(df[c].astype(str).str.replace(",", ""), errors="coerce")
        area = num(a); proxy = area * sum(num(c) for c in cols.values())
        for nm in sorted(names_q):
            i = df.index[df[b].astype(str) == nm]
            if len(i) == 1:
                k = i[0]
                out.append((f"{n}: {nm} annualised {label} proxy = {_fmt(area[k])} m2 x ({' + '.join(_fmt(num(c)[k]) for c in cols.values())}) "
                            f"kWh/m2/yr = {_fmt(proxy[k])} kWh/yr.", s, f"{n}, row Building = {nm}", f"{nm} proxy {proxy[k]:.2f}"))
        out.append((f"{n}: annualised {label} proxy summed over every row ({len(df)} rows) = {_fmt(proxy.sum())} kWh/yr"
                    + (f"; over the common cohort present in all {len(snaps)} snapshots ({len(common)} names) = "
                       f"{_fmt(proxy[df[b].astype(str).isin(common)].sum())} kWh/yr" if common else "") + ".",
                    s, f"{n}, all rows", f"proxy sum {proxy.sum():.2f}"))
        top = proxy.idxmax()
        out.append((f"{n}: largest annualised {label} proxy: {df.loc[top, b]}, {_fmt(proxy[top])} kWh/yr (10% of it: {_fmt(0.1 * proxy[top])})."
                    + "".join(f" Highest {k} intensity: {df.loc[num(c).idxmax(), b]}, {_fmt(num(c).max())} kWh/m2/yr." for k, c in cols.items()),
                    s, f"{n}, all rows", f"largest proxy {df.loc[top, b]}"))
        for k, c in cols.items():
            if re.search(r"weighted|average|mean", question, re.I):
                for who, m in (("every row", pd.Series(True, index=df.index)), ("the common cohort", df[b].astype(str).isin(common))):
                    if who == "the common cohort" and not common:
                        continue
                    x, w = num(c)[m], area[m]
                    out.append((f"{n}: {k} intensity over {who} ({int(m.sum())} rows): simple mean {_fmt(x.mean())}, floor-area-weighted mean "
                                f"{_fmt((x * w).sum() / w.sum())} kWh/m2/yr.", s, f"{n}, column {c}", f"{k} means {x.mean():.2f}"))
    ys = sorted(snaps)
    if len(ys) >= 2:                                   # changes between the earliest and latest year the question names
        qy = [y for y in ys if y in question] or ys
        y0, y1 = qy[0], qy[-1]
        if y0 != y1:
            sums = {}
            for y in (y0, y1):
                s, n, df = snaps[y]
                b, a = _col(df, "building"), _col(df, "m²") or _col(df, "m2")
                num = lambda c: pd.to_numeric(df[c].astype(str).str.replace(",", ""), errors="coerce")
                p = num(a) * sum(num(_col(df, k[:4])) for k in want)
                sums[y] = (p.sum(), p[df[b].astype(str).isin(common)].sum() if common else None,
                           {nm: p[df.index[df[b].astype(str) == nm][0]] for nm in names_q if (df[b].astype(str) == nm).sum() == 1})
            pc = lambda x0, x1: f"{100 * (x1 - x0) / x0:+.2f}%"
            line = f"Annualised {label} proxy {y0} -> {y1}: every row {_fmt(sums[y0][0])} -> {_fmt(sums[y1][0])} ({pc(sums[y0][0], sums[y1][0])})"
            if common:
                line += f"; common cohort {_fmt(sums[y0][1])} -> {_fmt(sums[y1][1])} ({pc(sums[y0][1], sums[y1][1])})"
            for nm in sorted(set(sums[y0][2]) & set(sums[y1][2])):
                line += f"; {nm} {_fmt(sums[y0][2][nm])} -> {_fmt(sums[y1][2][nm])} ({pc(sums[y0][2][nm], sums[y1][2][nm])})"
            out.insert(0, (line + ".", snaps[y1][0], f"{snaps[y0][1]} and {snaps[y1][1]}", f"proxy {y0}->{y1}"))
    return out
