"""Period ranges on any table with a period axis, no model call. A question that names an inclusive range of periods
('from 2020 to 2025', '2014/2015 through 2018/2019', 'January through April in 2010 and 2011') gets the range's totals
from Python, for tables of either shape:
  long   one row per period (a year column such as 'annee' / 'Year', or period labels '2014/2015', '08/09'):
         per numeric column the sum over the rows in the range, and the rows it covers;
         a running-total column (each row minus the row before equals another column, found from the data, not the names)
         is not summed: its change over the range is given and reconciled with the increments after the first period
  wide   periods as column headers and other labels as rows (months x years): the subtotal of the rows in a label range
         for each period the question names, and the percentage change from the first named period
The single-row and two-period lookups stay with the table operations; only ranges of three or more periods, or a
question asking for totals over a range, produce a line here. periodseries keeps the workbook period sheets it reads.
"""
import re

import pandas as pd

import ops
import tools

YEAR = r"(?:19|20)\d\d"
PER = rf"({YEAR}(?:\s*/\s*(?:{YEAR}|\d\d))?)"
RANGE = re.compile(rf"(?:\bfrom\s+|\bbetween\s+(?:the\s+)?)?{PER}\s*(?:entr(?:y|ies)\s+)?(?:to|through|thru|until|till|–|—|-)\s*{PER}"
                   rf"|\bbetween\s+(?:the\s+)?{PER}\s+and\s+(?:the\s+)?{PER}", re.I)
MONTHS = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"]
MON = r"(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sept?(?:ember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)"
MRANGE = re.compile(rf"\b{MON}\s*(?:to|through|thru|until|till|–|—|-)\s*{MON}\b", re.I)
TOTAL_Q = re.compile(r"\btotal|\bsum\b|\bcombined\b|\bsubtotal|\bacross\b|\baltogether\b|\bin all\b|\bcumulative|\bintervening\b|\breconcil", re.I)
RUNNING_Q = re.compile(r"\bcumulative|\brunning total|\bto date\b|\bsince\b|\bintervening\b|\breconcil|\badded (?:up )?every\b", re.I)


def _start(v):
    """A period's start year: 2020, '2020', '2014/2015', '2014-15', '08/09' -> 2008; None for anything else."""
    if isinstance(v, (int, float)) and not pd.isna(v) and float(v).is_integer() and 1900 <= v <= 2100:
        return int(v)
    s = str(v).strip()
    m = re.fullmatch(rf"({YEAR})(?:\.0)?(?:\s*[/-]\s*(?:{YEAR}|\d\d))?", s)
    if m:
        return int(m.group(1))
    m = re.fullmatch(r"(\d\d)/(\d\d)", s)
    if m and (int(m.group(2)) - int(m.group(1))) % 100 == 1:
        return 2000 + int(m.group(1)) if int(m.group(1)) < 70 else 1900 + int(m.group(1))
    return None


def _month(v):
    s = str(v).strip().lower()
    for i, m in enumerate(MONTHS):
        if s[:3] == m and s.isalpha():           # 'Febuary' as the file spells it
            return i + 1
    return None


def _fmt(x, dec):
    if pd.isna(x):
        return "blank"
    if float(x).is_integer():
        return f"{int(x):,}"
    return f"{x:,.{dec}f}"


def _pct(a, b, dec):
    return f"{100 * (b - a) / a:+.{dec}f}%" if a else "undefined (base 0)"


def _period_col(df):
    """The column whose values are all periods, at least 3 distinct and increasing as stored; None if none."""
    for c in df.columns:
        ks = [_start(v) for v in df[c]]
        if len(ks) >= 3 and all(k is not None for k in ks) and len(set(ks)) == len(ks) and ks == sorted(ks):
            return c
    return None


def _running(df, pc, num):
    """{running-total column: increment column}: A[i] - A[i-1] == B[i] on every row after the first, for numeric A != B."""
    out = {}
    for a in num:
        for b in num:
            if a == b or df[a].isna().any() or df[b].isna().any():
                continue
            d = df[a].diff().iloc[1:]
            if len(d) >= 2 and (d - df[b].iloc[1:]).abs().max() < 1e-6 * max(1.0, df[a].abs().max()) and df[a].iloc[0] == df[b].iloc[0]:
                out[a] = b
                break
    return out


def _long_facts(t, question, ranges, dec):
    df = t.df.reset_index(drop=True)
    pc = _period_col(df)
    if pc is None:
        return []
    num = [c for c in df.columns if c != pc and pd.api.types.is_numeric_dtype(df[c]) and df[c].notna().any()]
    if not num:
        return []
    starts = [_start(v) for v in df[pc]]
    run = _running(df, pc, num)
    loc0 = f"{tools.name(t.sid)}{', ' + t.where if t.where else ''}"
    out = []
    for a, b in ranges:
        rows = [i for i, k in enumerate(starts) if a <= k <= b]
        if not rows or (len(rows) < 3 and not TOTAL_Q.search(question)):
            continue
        lab = lambda i: str(df[pc].iloc[i])
        sub = df.iloc[rows]
        span = f"{pc} {lab(rows[0])} to {lab(rows[-1])} inclusive ({len(rows)} rows"
        span += ")" if starts[rows[0]] == a and starts[rows[-1]] == b else f"; the table has no row for part of {a}-{b})"
        sums = [f"{c} {_fmt(sub[c].sum(), dec)}" for c in num if c not in run]
        if sums:
            out.append((f"{loc0}: totals over {span}: " + "; ".join(sums) + ".", t.sid, f"{loc0}, {pc} {lab(rows[0])}-{lab(rows[-1])}",
                        "; ".join(sums)[:120]))
        for c, inc in run.items():
            first, last = rows[0], rows[-1]
            after = rows[1:]
            line = f"{loc0}: {c} is the running total of {inc} (each row's {c} minus the row before equals its {inc}); "
            if first == 0:                       # the range starts the series: its last entry is the range's total
                line += f"{c} at {lab(last)} {_fmt(df[c].iloc[last], dec)} = {inc} summed from {lab(first)} to {lab(last)}"
                after = []
            else:
                line += (f"{c} at {lab(first)} {_fmt(df[c].iloc[first], dec)}, at {lab(last)} {_fmt(df[c].iloc[last], dec)}, "
                         f"change {_fmt(df[c].iloc[last] - df[c].iloc[first], dec)}")
            if after:
                line += (f" = the {inc} entries after {lab(first)} up to {lab(last)} ("
                         + " + ".join(f"{lab(i)} {_fmt(df[inc].iloc[i], dec)}" for i in after) + ")")
            line += (f"; its last entry {_fmt(df[c].iloc[last], dec)} is the total from {lab(0)} to {lab(last)}; adding every {c} entry "
                     f"({_fmt(sub[c].sum(), dec)}) counts earlier periods again.")
            out.append((line, t.sid, f"{loc0}, {c} {lab(first)}-{lab(last)}", f"{c} {lab(first)} {df[c].iloc[first]} {lab(last)} {df[c].iloc[last]}"))
    if not ranges and RUNNING_Q.search(question):   # 'someone added every cumulative entry': the relation without a range
        for c, inc in run.items():
            last = len(df) - 1
            out.append((f"{loc0}: {c} is the running total of {inc} (each row's {c} minus the row before equals its {inc}); its last entry "
                        f"({df[pc].iloc[last]}) {_fmt(df[c].iloc[last], dec)} is the total from {df[pc].iloc[0]} to {df[pc].iloc[last]}; "
                        f"the sum of every {c} entry ({_fmt(df[c].sum(), dec)}) counts earlier periods again; {inc} sums to {_fmt(df[inc].sum(), dec)}.",
                        t.sid, f"{loc0}, {c}", f"{c} last {df[c].iloc[last]}"))
    return out


def _wide_facts(t, question, dec):
    """Periods as headers: month (or other label) range subtotals for each period the question names."""
    df = t.df
    pcols = [c for c in df.columns if _start(c) is not None and pd.api.types.is_numeric_dtype(df[c])]
    if len(pcols) < 2:
        return []
    lc = next((c for c in df.columns if c not in pcols and df[c].map(_month).notna().sum() >= 3), None)
    mr = MRANGE.search(question)
    if lc is None or not mr:
        return []
    m1, m2 = _month(mr.group(1)), _month(mr.group(2))
    if not m1 or not m2 or m2 < m1:
        return []
    named = [c for c in pcols if re.search(rf"(?<!\d){_start(c)}(?!\d)", question)]
    if not named:
        return []
    base_m = re.search(rf"\b(?:relative to|compared (?:with|to)|from|against|baseline)\s+(?:the\s+)?({YEAR})", question, re.I)
    base = next((c for c in named if base_m and _start(c) == int(base_m.group(1))), named[0])
    rows = df[df[lc].map(lambda v: (_month(v) or 0)).between(m1, m2)]
    if rows.empty:
        return []
    loc0 = f"{tools.name(t.sid)}{', ' + t.where if t.where else ''}"
    labs = f"{rows[lc].iloc[0]} to {rows[lc].iloc[-1]} ({len(rows)} rows)"
    subs = {c: rows[c].sum() for c in named}
    parts = [f"{c} {_fmt(v, dec)}" + ("" if rows[c].notna().all() else f" ({rows[c].isna().sum()} blank)") for c, v in subs.items()]
    line = f"{loc0}: subtotal of {labs} per period column: " + "; ".join(parts)
    others = [c for c in named if c != base]
    if others:
        line += "; change from " + base + ": " + "; ".join(f"{c} {_fmt(subs[c] - subs[base], dec)} ({_pct(subs[base], subs[c], dec)})" for c in others)
    return [(line + ".", t.sid, f"{loc0}, rows {labs}, columns {', '.join(map(str, named))}", "; ".join(parts)[:120])]


def range_facts(question, context, sids, dec=2):
    dec = 2 if dec is None else dec
    ranges = []
    for m in RANGE.finditer(question):
        g = [x for x in m.groups() if x]
        a, b = _start(g[0]), _start(g[1])
        if a is not None and b is not None and b > a:
            ranges.append((a, b))
    if not ranges and not MRANGE.search(question) and not RUNNING_Q.search(question):
        return []
    out, seen = [], set()
    for t in ops.case_tables(sids, question=question):
        key = (tuple(t.df.columns), t.df.shape, tuple(map(str, t.df.iloc[:, 0].tolist()[:5])))
        if key in seen:                          # records.json and records.csv hold the same rows
            continue
        seen.add(key)
        if t.where and "row_label" in t.df.columns and tools.name(t.sid).lower().endswith((".xlsx", ".xls")):
            continue                             # workbook period sheets: periodseries
        try:
            out += _long_facts(t, question, ranges, dec) + _wide_facts(t, question, dec)
        except Exception:
            continue
    return out[:4]
