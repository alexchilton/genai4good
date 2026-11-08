"""Workbook time series with one row per period label (eThekwini electricity: 'Year' 1978/1979 ... 2018/2019, kVA,
kWh sold and purchased, growth and loss stored as fractions; FBE claims '08/09' ... '17/18'): populated records and
the sheet extent, the periods the question names, changes between two periods (percent and percentage points),
consecutive values, a period range combined, the loss formula, extremes, filters, per-account ratios, P = S x pf,
cross-workbook period matches and blank cells (24 Test rows; v13 called the first row the maximum and gave kWh as GWh).
"""
import re

import pandas as pd

import tools

LABEL = re.compile(r"^(?:\d{4}/\d{4}|\d{2}/\d{2}|\d{4}-\d{2,4}|FY\s?\d{2,4})$")
GENERIC = {"percent", "number", "average", "monthly", "system", "energy", "growth"}


def _tables(sids):
    out = []
    for sid in sids:
        if not tools.name(sid).lower().endswith((".xlsx", ".xls")):
            continue
        try:
            sheets = pd.read_excel(tools.path(sid), sheet_name=None, header=None)
        except Exception:
            continue
        for sh, x in sheets.items():
            if x.shape[0] < 4 or x.shape[1] < 2:
                continue
            labels = x.iloc[1:, 0].map(lambda v: str(v).strip())
            ok = labels.map(lambda s: bool(LABEL.match(s)))
            if ok.sum() >= 3:
                head = [str(v).strip() for v in x.iloc[0]]
                d = x.iloc[1:][ok.values].copy(); d.columns = head
                d.index = labels[ok.values].values
                d = d.drop(columns=head[0])
                d = d.apply(pd.to_numeric, errors="coerce")
                d["_row"] = [int(i + 1) for i in range(1, len(x)) if ok.iloc[i - 1]]
                out.append((sid, sh, head[0], d, x.shape))
    return out


def _stems(s):
    return {w[:6] for w in re.findall(r"[a-z]+", s.lower()) if len(w) >= 4 and w not in GENERIC}


def _cols(d):
    """{column: what it measures}: a growth column without a base word takes the base of the column before it."""
    cols = [c for c in d.columns if c != "_row"]
    alias = {}
    for i, c in enumerate(cols):
        if re.search(r"growth", c, re.I) and i and not (_stems(c) - {"kwh"}):
            alias[c] = f"{c} [of {cols[i - 1]}]"
        else:
            alias[c] = c
    return cols, alias


def _frac(c):
    return bool(re.search(r"percent|%|factor", c, re.I))


def _show(c, v, dec=2):
    if pd.isna(v):
        return "blank"
    if _frac(c) and abs(v) <= 2:
        return f"{v:.6g} (= {100 * v:.{dec}f}%)"
    if re.search(r"kwh", c, re.I):
        return f"{v:,.2f} kWh (= {v / 1e6:,.2f} GWh)"
    return f"{v:,.{dec}f}" if v != int(v) else f"{int(v):,}"


def _named(q, cols, alias):
    qs = _stems(q.replace("accounts", "customers").replace("peak", "maximum kva").replace("sales", "sold").replace("purchases", "purchased"))
    out = []
    for c in cols:
        st = _stems(alias[c].split(" [of ")[0]) - {"kwh"}
        if st and len(st & qs) >= max(1, len(st) / 2):
            out.append(c)
    return out


def period_facts(question, sids, dec=2):
    """-> [(fact line, sid, locator, quote)]"""
    tabs = _tables(sids)
    if not tabs:
        return []
    q = question
    out = []
    add = lambda line, sid, loc, quote: out.append((line, sid, loc, str(quote)[:120]))
    for sid, sh, lab, d, shape in tabs:
        fn = tools.name(sid)
        cols, alias = _cols(d)
        per = list(d.index)
        here = [p for p in per if re.search(rf"(?<![\d/]){re.escape(p)}(?![\d/])", q)]
        rng = re.search(r"(\S+/\S+) through (\S+/\S+)", q)
        named = _named(q, cols, alias)
        if re.search(r"growth|percentage (?:is )?published", q, re.I):    # a growth column belongs to the base it follows
            named += [c for c in cols if alias[c].endswith("]") and alias[c].split(" [of ")[1][:-1] in named and c not in named]
        main = named or cols
        if re.search(r"how many (?:period )?records|period labels|populated|longer than|first and last", q, re.I):
            add(f"{fn} sheet {sh}: {len(d)} populated period records, first {per[0]}, last {per[-1]} (worksheet rows {d['_row'].iloc[0]}-{d['_row'].iloc[-1]}; "
                f"the sheet extent is {shape[0]} rows x {shape[1]} columns); columns: " + "; ".join(alias[c] for c in cols) + ".", sid, f"{fn}, {sh}", len(d))
        for p in here:
            r = d.loc[p]
            add(f"{fn} {lab} {p} (row {int(r['_row'])}): " + "; ".join(f"{alias[c]} {_show(c, r[c], dec)}" for c in (cols if len(main) > 3 or len(here) == 1 and not named else main)) + ".",
                sid, f"{fn}, {sh}, {lab} {p}", p)
        if len(here) == 2 and re.search(r"change|compare|grow|direction|from .* to", q, re.I):
            a, b = sorted(here, key=per.index)
            for c in main:
                va, vb = d.loc[a, c], d.loc[b, c]
                if pd.isna(va) or pd.isna(vb):
                    continue
                if _frac(c):
                    add(f"{alias[c]}: {a} {100 * va:.{dec}f}%, {b} {100 * vb:.{dec}f}%; change {100 * (vb - va):+.{dec}f} percentage points.", sid, f"{fn}, {c}", f"{100 * (vb - va):.{dec}f}")
                else:
                    add(f"{alias[c]}: {a} {_show(c, va)}, {b} {_show(c, vb)}; change {vb - va:+,.2f}, {100 * (vb - va) / va:+.{dec}f}% of {a}.", sid, f"{fn}, {c}", f"{100 * (vb - va) / va:.{dec}f}%")
        if len(here) == 1 and re.search(r"consecutive|unchanged|preceding|previous", q, re.I):
            i = per.index(here[0])
            for c in main:
                pr = [(per[j], d.iloc[j][c]) for j in (i - 1, i, i + 1) if 0 <= j < len(per)]
                add(f"{alias[c]} around {here[0]}: " + "; ".join(f"{p} {_show(c, v)}" for p, v in pr)
                    + "".join(f"; change {pr[k][0]} to {pr[k + 1][0]} {pr[k + 1][1] - pr[k][1]:+,.2f}" for k in range(len(pr) - 1) if not (pd.isna(pr[k][1]) or pd.isna(pr[k + 1][1]))) + ".",
                    sid, f"{fn}, {c}", here[0])
        sold = next((c for c in cols if re.search(r"sold", c, re.I) and not _frac(c)), None)
        bought = next((c for c in cols if re.search(r"purchas", c, re.I) and not _frac(c)), None)
        loss = next((c for c in cols if re.search(r"loss", c, re.I)), None)
        if sold and bought:
            sel = here
            if rng and rng.group(1) in per and rng.group(2) in per:
                sel = per[per.index(rng.group(1)):per.index(rng.group(2)) + 1]
                tb, ts = d.loc[sel, bought].sum(), d.loc[sel, sold].sum()
                line = (f"{rng.group(1)} through {rng.group(2)} ({len(sel)} periods): purchased {tb:,.2f} kWh, sold {ts:,.2f} kWh; (purchased - sold) / purchased = {100 * (tb - ts) / tb:.{dec}f}%")
                if loss:
                    line += f"; simple average of the reported {loss}: {100 * d.loc[sel, loss].mean():.{dec}f}%"
                add(line + ".", sid, f"{fn}, {bought} and {sold}", f"{100 * (tb - ts) / tb:.{dec}f}%")
            elif sel and re.search(r"not sold|loss|purchased−sold|purchased-sold|gap", q, re.I):
                for p in sel:
                    b, s_ = d.loc[p, bought], d.loc[p, sold]
                    add(f"{p}: purchased {b:,.2f} kWh - sold {s_:,.2f} kWh = {b - s_:,.2f} kWh = {(b - s_) / 1e6:,.2f} GWh not sold; 100 x (purchased - sold) / purchased = {100 * (b - s_) / b:.{dec}f}%"
                        + (f"; published {loss} {_show(loss, d.loc[p, loss])}" if loss else "") + ".", sid, f"{fn}, {p}", f"{100 * (b - s_) / b:.{dec}f}%")
        if re.search(r"highest|largest|lowest|smallest", q, re.I) and not here and named:
            lo = re.search(r"lowest|smallest|minimum", q, re.I) and not re.search(r"maximum kva", q, re.I)
            for c in named[:2]:
                s = d[c].dropna()
                p = s.idxmin() if lo else s.idxmax()
                add(f"{'Lowest' if lo else 'Highest'} {alias[c]} in {fn}: {p} with {_show(c, s[p])}.", sid, f"{fn}, {c}, {p}", p)
        conds = re.findall(r"(\w[\w ]*?) strictly above ([\d.]+)%|at least ([\d,]+) ([a-z ]+?)(?:[.?,]|$)|(\w[\w ]*?) (?:above|over|greater than) ([\d.]+)%", q, re.I)
        if conds and re.search(r"keep|qualify|screen|which period", q, re.I):
            mask = pd.Series(True, index=d.index); desc = []
            for a1, v1, v2, w2, a3, v3 in conds:
                if v1 or v3:
                    c = next(iter(_named(a1 or a3, cols, alias)), None)
                    if c:
                        mask &= d[c] > float(v1 or v3) / (100 if _frac(c) else 1); desc.append(f"{alias[c]} > {v1 or v3}%")
                if v2:
                    c = next(iter(_named(w2, cols, alias)), None)
                    if c:
                        mask &= d[c] >= float(v2.replace(",", "")); desc.append(f"{alias[c]} >= {v2}")
            if desc:
                ok = list(d.index[mask])
                add(f"Periods with {' and '.join(desc)}: {len(ok)}" + (": " + ", ".join(ok) if ok else "") + ".", sid, f"{fn}, {sh}", len(ok))
        cust = next((c for c in cols if re.search(r"customer|account", c, re.I)), None)
        if here and sold and cust and re.search(r"per (?:reported )?customer|per account", q, re.I):
            for p in here:
                add(f"{p}: {sold} {d.loc[p, sold]:,.2f} / {cust} {d.loc[p, cust]:,.0f} = {d.loc[p, sold] / d.loc[p, cust]:,.{dec}f} kWh per account.", sid, f"{fn}, {p}", f"{d.loc[p, sold] / d.loc[p, cust]:.{dec}f}")
        pf = next((c for c in cols if re.search(r"power factor", c, re.I)), None)
        kva = next((c for c in cols if re.search(r"kva", c, re.I) and not _frac(c)), None)
        if here and pf and kva and re.search(r"P\(kW\)", q):
            for p in [p for p in here if not pd.isna(d.loc[p, pf])]:
                add(f"{p}: {kva} {d.loc[p, kva]:,.0f} x {pf} {d.loc[p, pf]} = {d.loc[p, kva] * d.loc[p, pf]:,.{dec}f} kW.", sid, f"{fn}, {p}", f"{d.loc[p, kva] * d.loc[p, pf]:.{dec}f}")
        if here and re.search(r"blank|zero|missing", q, re.I):
            for p in here:
                bl = [alias[c] for c in cols if pd.isna(d.loc[p, c])]
                add(f"{p}: blank cells: {', '.join(bl) or 'none'}.", sid, f"{fn}, {p}", len(bl))
    # a period in one workbook matched to the same period in another ('17/18' and '2017/2018')
    if len(tabs) >= 2 and re.search(r"match|divided by|per customer|coverage", q, re.I):
        short = next(((s, d) for s, _, _, d, _ in tabs if all(len(p) == 5 for p in d.index)), None)
        long_ = next(((s, d) for s, _, _, d, _ in tabs if all(len(p) == 9 for p in d.index)), None)
        if short and long_:
            for p in [p for p in short[1].index if p in q]:
                lp = f"20{p[:2]}/20{p[3:]}"
                if lp in long_[1].index:
                    v = short[1].loc[p].drop("_row").dropna().iloc[0]
                    cust = next((c for c in long_[1].columns if re.search(r"customer|account", c, re.I)), None)
                    if cust:
                        n = long_[1].loc[lp, cust]
                        add(f"{p} ({tools.name(short[0])}) matched to {lp} ({tools.name(long_[0])}): {v:,.2f} / {cust} {n:,.0f} = {100 * v / n:.{dec}f}%.", short[0], f"{tools.name(short[0])}, {p}", f"{100 * v / n:.{dec}f}%")
    return out
