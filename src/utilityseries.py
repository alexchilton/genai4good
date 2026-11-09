"""The eThekwini utility workbooks (24 of 600 Test questions): electricity-use-ethekwini.xlsx (one row per financial year
'1978/1979' ... '2018/2019': maximum kVA, energy sold and purchased in kWh, growth and loss shares stored as fractions,
power factor, load factor, number of customers) and annual-free-basic-electricity-claims.xlsx ('08/09' ... '17/18',
'Average FBE claims per year'). v31 mixed the two files ('1978/1979 with 125,304 claims'), read a stored fraction as a
percent ('0.05%, or 5.00%'), and called 7.93% 'the same as' 7.92%; every figure here is computed from the cells."""
import functools
import re

import tools

COLS = {  # question words -> the electricity sheet's column
    "Number of customers": r"customer|account",
    "Energy (kWh) sold": r"\bsold\b|\bsales\b|energy sold",
    "Energy (kWh) purchased": r"purchas",
    "Maximum kVA": r"\bkva\b|\bpeak\b|maximum demand",
    "Percent loss (%)": r"\bloss",
    "Power factor at system peak (%)": r"power factor",
    "Average monthly load factor (%)": r"load factor",
}
FRACTION = {"Percent growth", "Percent energy growth (%)", "Percent growth (%)", "Percent loss (%)",
            "Power factor at system peak (%)", "Average monthly load factor (%)"}


@functools.lru_cache(maxsize=4)
def _sheet(sid):
    import openpyxl
    ws = openpyxl.load_workbook(tools.path(sid), data_only=True).worksheets[0]
    rows = [r for r in ws.iter_rows(values_only=True)]
    head = [h for h in rows[0] if h is not None]
    data = [dict(zip(head, r)) for r in rows[1:] if r and r[0] is not None]
    return head, data, ws.max_row


def _fmt(col, v, dec=2):
    if v is None:
        return "blank"
    if col in FRACTION:
        return f"{100 * v:,.{dec}f}% (stored as the fraction {v:.4g})"
    if "kWh" in col:
        return f"{v:,.2f} kWh = {v / 1e6:,.{dec}f} GWh"
    return f"{v:,.{dec}f}" if isinstance(v, float) and v != int(v) else f"{int(v):,}"


def _pct(a, b, dec=2):
    return f"{100 * (b - a) / a:+,.{dec}f}%" if a else "n/a"


def utility_facts(question, context, sids, dec=2):
    """-> [(fact line, sid, locator, quote[, verdict])]."""
    el = [s for s in sids if tools.name(s).endswith("electricity-use-ethekwini.xlsx")]
    fb = [s for s in sids if tools.name(s).endswith("annual-free-basic-electricity-claims.xlsx")]
    if not el and not fb:
        return []
    q = question.lower()
    out = []
    E = _sheet(el[0]) if el else None
    F = _sheet(fb[0]) if fb else None
    en = tools.name(el[0]) if el else ""
    fn = tools.name(fb[0]) if fb else ""
    if E:
        head, data, mr = E
        out.append((f"{en}: {len(data)} populated period records, first '{data[0][head[0]]}', last '{data[-1][head[0]]}' (the sheet's used range "
                    f"runs to row {mr}; the rows below the data are empty). Growth, loss, power-factor and load-factor columns store fractions "
                    f"(0.0648 = 6.48%); energy columns are kWh.", el[0], f"{en}, Sheet1", f"{len(data)} records"))
    if F:
        fh, fd, fmr = F
        out.append((f"{fn}: {len(fd)} period records, '{fd[0][fh[0]]}' to '{fd[-1][fh[0]]}'; the value column '{fh[1]}' is a yearly average of "
                    f"claims (fractional values such as 64,385.72 for 10/11 are averages), not a count of unique households.",
                    fb[0], f"{fn}, Sheet1", f"{len(fd)} records"))

    cols = [c for c, rx in COLS.items() if re.search(rx, q)]
    long_ = re.findall(r"\b(19\d\d|20\d\d)/(19\d\d|20\d\d)\b", question)
    short = re.findall(r"(?<![\d/])(\d\d)/(\d\d)(?![\d/])", question)
    if E:
        head, data, _ = E
        by = {str(r[head[0]]): r for r in data}
        named = [f"{a}/{b}" for a, b in long_ if f"{a}/{b}" in by]
        if not named and short and not F:
            named = [f"20{a}/20{b}" for a, b in short if f"20{a}/20{b}" in by]
        for p in list(dict.fromkeys(named))[:3]:
            r = by[p]
            shown = [c for c in head[1:] if not cols or c in cols]   # the asked columns only: a 10-column row buried them
            out.append((f"{en}, {p}: " + "; ".join(f"{c} {_fmt(c, r.get(c), dec)}" for c in shown) + ".", el[0], f"{en}, {p}",
                        f"{p} " + " ".join(str(r.get(c)) for c in head[1:4])))
            S, P_ = r.get("Energy (kWh) sold"), r.get("Energy (kWh) purchased")
            if S and P_ and re.search(r"loss|not sold|purchased.{0,30}sold|gap", q):
                calc = 100 * (P_ - S) / P_
                pub = r.get("Percent loss (%)")
                out.append((f"{en}, {p}: purchased minus sold = {(P_ - S) / 1e6:,.{dec}f} GWh; 100 x (purchased - sold) / purchased = {calc:.{dec}f}%; "
                            f"the published Percent loss is {100 * pub:.{dec}f}%" + (" (they differ; the source figure stands)" if pub is not None and
                            round(calc, dec) != round(100 * pub, dec) else "") + ".", el[0], f"{en}, {p}, loss", f"{calc:.2f}% vs {100 * (pub or 0):.2f}%"))
            if re.search(r"per (?:reported )?customer|per account|household", q) and S and r.get("Number of customers"):
                out.append((f"{en}, {p}: energy sold per customer account = {S:,.0f} / {r['Number of customers']:,} = {S / r['Number of customers']:,.{dec}f} kWh. "
                            f"A customer account is not a household (accounts include businesses and industry), so it is not average household use.",
                            el[0], f"{en}, {p}", f"{S / r['Number of customers']:.2f} kWh", "No" if re.search(r"household", q) else ""))
            if re.search(r"power factor", q) and re.search(r"p\s*\(kw\)|kw\)|peak-power|peak power", q) and r.get("Maximum kVA"):
                pf = r.get("Power factor at system peak (%)")
                if pf:
                    out.append((f"{en}, {p}: P = S x power factor = {r['Maximum kVA']:,.2f} kVA x {pf:.4f} = {r['Maximum kVA'] * pf:,.{dec}f} kW "
                                f"(the recorded power factor {100 * pf:.2f}% as the fraction {pf}).", el[0], f"{en}, {p}", f"{r['Maximum kVA'] * pf:.2f} kW"))
        named = list(dict.fromkeys(named))
        rel = re.search(r"(?:relative to|compared (?:with|to)|than)\s+(\d{4}/\d{4})|(\d{4}/\d{4}) as the base", question)
        base = rel and (rel.group(1) or rel.group(2))
        if len(named) >= 2 and base in named[:2] and base != named[0]:
            named[0], named[1] = named[1], named[0]   # ab945b47: "in 2018/2019 relative to 2017/2018" has 2017/2018 as the base
        if len(named) >= 2:
            a, b = by[named[0]], by[named[1]]
            show = cols or ["Number of customers", "Energy (kWh) sold", "Energy (kWh) purchased", "Maximum kVA"]
            parts = []
            for c in show:
                x, y = a.get(c), b.get(c)
                if x is None or y is None:
                    parts.append(f"{c}: blank in one period")
                elif c in FRACTION:
                    parts.append(f"{c} {100 * x:.{dec}f}% -> {100 * y:.{dec}f}% = {100 * (y - x):+.{dec}f} percentage points")
                else:
                    unit = " GWh" if "kWh" in c else ""
                    k = 1e6 if "kWh" in c else 1
                    parts.append(f"{c} {x / k:,.{dec}f}{unit} -> {y / k:,.{dec}f}{unit}: change {(y - x) / k:+,.{dec}f}{unit} = {_pct(x, y, dec)} of {named[0]}")
            out.append((f"{en}, {named[0]} -> {named[1]} ({named[0]} as the base): " + "; ".join(parts) + ".", el[0],
                        f"{en}, {named[0]} vs {named[1]}", "; ".join(parts)[:120]))
        span = re.search(r"\b(19\d\d/\d{4}|20\d\d/\d{4})\s+(?:through|to)\s+(19\d\d/\d{4}|20\d\d/\d{4})", question)
        if span and span.group(1) in by and span.group(2) in by and re.search(r"loss", q) and re.search(r"combined|total|together|pooled", q):
            keys = list(by)
            sel = [by[k] for k in keys[keys.index(span.group(1)):keys.index(span.group(2)) + 1]]
            P_, S = sum(r["Energy (kWh) purchased"] for r in sel), sum(r["Energy (kWh) sold"] for r in sel)
            pooled = 100 * (P_ - S) / P_
            avg = sum(100 * r["Percent loss (%)"] for r in sel) / len(sel)
            out.append((f"{en}, {span.group(1)} through {span.group(2)} ({len(sel)} periods): total purchased {P_ / 1e6:,.{dec}f} GWh, total sold "
                        f"{S / 1e6:,.{dec}f} GWh; pooled loss 100 x (purchased - sold) / purchased = {pooled:.{dec}f}%; the simple average of the "
                        f"{len(sel)} reported loss percentages = {avg:.{dec}f}%; difference {pooled - avg:+.{dec}f} percentage points"
                        + (" (not the same)" if round(pooled, dec) != round(avg, dec) else "") + ".", el[0], f"{en}, {span.group(1)}-{span.group(2)}",
                        f"{pooled:.2f}% vs {avg:.2f}%"))
        if re.search(r"largest|highest|\bmost\b|smallest|lowest", q) and cols and not re.search(r"\bfbe\b|claims", q):
            for c in cols[:2]:
                vals = [(r[head[0]], r.get(c)) for r in data if r.get(c) is not None]
                hi, lo = max(vals, key=lambda t: t[1]), min(vals, key=lambda t: t[1])
                want = lo if re.search(r"smallest|lowest|minimum", q) else hi
                out.append((f"{en}: {'lowest' if want is lo else 'highest'} {c} is {_fmt(c, want[1], dec)} in {want[0]}.", el[0], f"{en}, {c}",
                            f"{want[0]} {want[1]}"))
        th = re.search(r"loss (?:strictly )?(above|over|below|under|at least)\s+(\d+(?:\.\d+)?)\s*%", q)
        ca = re.search(r"at least ([\d,]+) customer", q)
        if th or ca:
            sel = data
            if th:
                v = float(th.group(2)) / 100
                op = th.group(1)
                sel = [r for r in sel if r.get("Percent loss (%)") is not None and (r["Percent loss (%)"] > v if op in ("above", "over") else
                       r["Percent loss (%)"] < v if op in ("below", "under") else r["Percent loss (%)"] >= v)]
            if ca:
                n = int(ca.group(1).replace(",", ""))
                sel = [r for r in sel if (r.get("Number of customers") or 0) >= n]
            out.append((f"{en}: periods passing the rule" + (f" (loss {th.group(1)} {th.group(2)}%)" if th else "") + (f" (at least {ca.group(1)} customer accounts)" if ca else "")
                        + ": " + ("; ".join(f"{r[head[0]]} (loss {100 * r['Percent loss (%)']:.2f}%, {r['Number of customers']:,} accounts)" for r in sel) or "none") + ".",
                        el[0], f"{en}, screening rule", ", ".join(str(r[head[0]]) for r in sel)))
        if re.search(r"blank|empty", q):
            blanks = [(r[head[0]], [c for c in head[1:] if r.get(c) is None]) for r in data]
            blanks = [(p, c) for p, c in blanks if c]
            out.append((f"{en}: blank cells (not zero): " + "; ".join(f"{p}: {', '.join(c)}" for p, c in blanks) + ".", el[0], f"{en}, blanks",
                        f"{len(blanks)} periods with blanks"))
        if re.search(r"zero peak growth|unchanged", q):
            for p in named[:1]:
                keys = list(by)
                i = keys.index(p)
                if i:
                    a, b = by[keys[i - 1]], by[p]
                    out.append((f"{en}: Maximum kVA {keys[i - 1]} {a['Maximum kVA']:,} -> {p} {b['Maximum kVA']:,}: change {b['Maximum kVA'] - a['Maximum kVA']:+,} kVA; "
                                f"the stored Percent growth for {p} is {b.get('Percent growth')!r} (a rounded growth of 0 is not an unchanged peak).",
                                el[0], f"{en}, {p} Maximum kVA", f"{a['Maximum kVA']} -> {b['Maximum kVA']}"))
    if F:
        fh, fd, _ = F
        fby = {str(r[fh[0]]): r[fh[1]] for r in fd}
        fn_named = [f"{a}/{b}" for a, b in short if f"{a}/{b}" in fby]
        for p in list(dict.fromkeys(fn_named))[:2]:
            out.append((f"{fn}, {p}: {fh[1]} {fby[p]:,.{dec}f}.", fb[0], f"{fn}, {p}", f"{p} {fby[p]}"))
        if len(fn_named) >= 2:
            a, b = fby[fn_named[0]], fby[fn_named[1]]
            out.append((f"{fn}: {fn_named[0]} {a:,.{dec}f} -> {fn_named[1]} {b:,.{dec}f}: change {b - a:+,.{dec}f} = {_pct(a, b, dec)} of {fn_named[0]}.",
                        fb[0], f"{fn}, {fn_named[0]} vs {fn_named[1]}", f"{b - a:.2f}"))
        if re.search(r"largest|highest|smallest|lowest", q) and re.search(r"fbe|claims", q):
            hi = max(fby.items(), key=lambda t: t[1])
            out.append((f"{fn}: the largest {fh[1]} is {hi[1]:,.{dec}f} in '{hi[0]}' (this workbook covers 08/09 to 17/18 only).", fb[0], f"{fn}, {hi[0]}", f"{hi[0]} {hi[1]}"))
        if E and fn_named:
            head, data, _ = E
            by = {str(r[head[0]]): r for r in data}
            for p in fn_named[:1]:
                lp = f"20{p[:2]}/20{p[3:]}"
                if lp in by and by[lp].get("Number of customers"):
                    c = by[lp]["Number of customers"]
                    out.append((f"{fn} {p} matched to {en} {lp}: {fh[1]} {fby[p]:,.{dec}f} / {c:,} customer accounts = {100 * fby[p] / c:.{dec}f}%. "
                                f"An average of claims over accounts is an indicator, not the share of households receiving free basic electricity.",
                                fb[0], f"{fn} {p} / {en} {lp}", f"{100 * fby[p] / c:.2f}%"))
    return out
