"""An all-numeric experiment table on a workbook sheet (ENB2012: X1-X8 features, Y1/Y2 responses, 768 rows on sheet
Φύλλο1) with an optional CSV copy: physical worksheet rows, the question's fixed feature values, means per value with
counts, minima with ties, spreads, hypothetical scores, weighted-score ties, identities, Pareto fronts, feature
groups, distinct values and pairs, workbook-vs-CSV joins and cells, sheet extent and missing cells (24 Test rows;
the flat-sheet fallback took X1 as a row label and the planner answered 'row 0.98').
"""
import itertools
import re

import pandas as pd

import tools


def _load(sids):
    """(workbook sid, sheet, DataFrame with _row = physical worksheet row) of the all-numeric table, and a CSV copy."""
    wb = csv = None
    for sid in sids:
        n = tools.name(sid).lower()
        if n.endswith((".xlsx", ".xls")) and wb is None:
            try:
                sheets = pd.read_excel(tools.path(sid), sheet_name=None, header=None)
            except Exception:
                continue
            for sh, x in sheets.items():
                if x.shape[0] < 20 or x.shape[1] < 3:
                    continue
                head = [str(v).strip() for v in x.iloc[0]]
                body = x.iloc[1:].apply(pd.to_numeric, errors="coerce")
                if all(re.fullmatch(r"[A-Za-z]\w{0,5}", h) for h in head) and body.notna().all().all():
                    d = body.copy(); d.columns = head; d["_row"] = range(2, len(d) + 2)
                    wb = (sid, sh, d.reset_index(drop=True), sheets)
                    break
    if wb:
        for sid in sids:
            if tools.name(sid).lower().endswith(".csv"):
                try:
                    c = tools.table(sid)
                except Exception:
                    continue
                if set(wb[2].columns) - {"_row"} <= set(c.columns):
                    csv = (sid, c)
    return wb, csv


def _num(s):
    return float(s.replace("−", "-"))


def _fixed(q, cols):
    """'X1 = 0.98 and X6 = 2' -> {X1: 0.98, X6: 2.0} (the features held at one value)."""
    out = {}
    for c, a, b in re.findall(r"\b(" + "|".join(map(re.escape, cols)) + r") (?:goes|changes|moves) from (−?-?\d+(?:\.\d+)?) to (−?-?\d+(?:\.\d+)?)", q):
        out.setdefault(c, []).extend([_num(a), _num(b)])
    for c, v in re.findall(r"\b(" + "|".join(map(re.escape, cols)) + r")\s*=\s*(−?-?\d+(?:\.\d+)?)", q):
        out.setdefault(c, []).append(_num(v))
    return {c: list(dict.fromkeys(v)) for c, v in out.items()}


def f(x, dec=2):
    return f"{x:,.{dec}f}" if isinstance(x, float) and not float(x).is_integer() else f"{x:g}"


def feature_facts(question, sids, dec=2):
    """-> [(fact line, sid, locator, quote)]"""
    wb, csv = _load(sids)
    if not wb:
        return []
    wsid, sheet, d, sheets = wb
    cols = [c for c in d.columns if c != "_row"]
    wn = tools.name(wsid)
    q = question
    out = []
    add = lambda line, sid, loc, quote, v="": out.append((line, sid, loc, str(quote)[:120]) + ((v,) if v else ()))
    resp = [c for c in cols if c.upper().startswith("Y")] or cols[-1:]
    feats = [c for c in cols if c not in resp]
    named = [c for c in cols if re.search(rf"\b{re.escape(c)}\b", q)]
    fx = _fixed(q, cols)
    single = {c: v[0] for c, v in fx.items() if len(v) == 1}
    multi = {c: v for c, v in fx.items() if len(v) > 1}
    sub = d
    for c, v in single.items():
        sub = sub[(sub[c] - v).abs() < 1e-9]
    row = lambda r: f"row {int(r['_row'])} (" + ", ".join(f"{c} {f(r[c])}" for c in cols) + ")"

    if re.search(r"which worksheet|nonempty|sheet extent|formatted|missing cells|blank rows|columns K", q, re.I):
        import openpyxl
        w = openpyxl.load_workbook(tools.path(wsid))
        ext = "; ".join(f"{ws.title} extent {ws.dimensions}" for ws in w.worksheets)
        raw = sheets[sheet]
        add(f"{wn}: {ext}; the data table on {sheet} is A1:{chr(64 + len(cols))}{len(d) + 1}: header row 1, {len(d)} nonempty samples, {len(cols)} data columns; "
            f"missing cells inside it {int(d[cols].isna().sum().sum())}; other sheets empty: {', '.join(k for k, v in sheets.items() if v.empty) or 'none'}.", wsid, f"{wn}, {sheet}", len(d))
    if (single or multi) and not re.search(r"Pareto|template|matched groups|every feature except", q, re.I):
        vary = [c for c in feats if c not in single and sub[c].nunique() > 1]
        if single:
            line = f"Rows with {', '.join(f'{c} = {f(v)}' for c, v in single.items())}: {len(sub)}"
            if len(sub) <= 8:
                line += ": " + "; ".join(row(r) for _, r in sub.iterrows())
            add(line + ".", wsid, f"{wn}, {sheet}, rows {', '.join(str(int(x)) for x in sub['_row'][:8])}", len(sub))
        for c in multi:
            parts = []
            for v in multi[c]:
                s2 = sub[(sub[c] - v).abs() < 1e-9]
                parts.append(f"{c} = {f(v)}: {len(s2)} rows" + "".join(f", mean {y} {s2[y].mean():.{dec}f}" for y in resp if y in named or not named) +
                             (f" ({', '.join(f'{k} values {sorted(s2[k].unique().tolist())}' for k in vary if k != c)})" if [k for k in vary if k != c] else ""))
            line = "; ".join(parts)
            ys = [y for y in resp if y in named] or resp[:1]
            if len(multi[c]) == 2:
                a = sub[(sub[c] - multi[c][0]).abs() < 1e-9]; b = sub[(sub[c] - multi[c][1]).abs() < 1e-9]
                for y in ys:
                    if len(a) and len(b):
                        line += f"; {y} from {c} = {f(multi[c][0])} to {f(multi[c][1])}: {b[y].mean() - a[y].mean():+.{dec}f}, {100 * (b[y].mean() - a[y].mean()) / a[y].mean():+.{dec}f}%"
            add(line + ".", wsid, f"{wn}, {sheet}, {c}", line[:60])
        for y in [y for y in resp if y in named]:
            if re.search(r"smallest|lowest|minimi|largest|highest|maximi", q, re.I) and len(sub):
                lo = re.search(r"smallest|lowest|minimi", q, re.I)
                v = sub[y].min() if lo else sub[y].max()
                ties = sub[(sub[y] - v).abs() < 1e-9]
                by = [c for c in feats if c in named and c not in single] or vary
                add(f"{'Smallest' if lo else 'Largest'} {y} among those rows: {f(v)} at " + "; ".join(f"row {int(r['_row'])}" + "".join(f", {c} {f(r[c])}" for c in by) for _, r in ties.iterrows())
                    + f" ({len(ties)} tie{'s' if len(ties) != 1 else ''}).", wsid, f"{wn}, {sheet}, {y}", f(v))
            if re.search(r"spread|range between|largest and smallest", q, re.I) and len(sub):
                add(f"{y} across those rows: max {f(sub[y].max())}, min {f(sub[y].min())}, spread {sub[y].max() - sub[y].min():.{dec}f}.", wsid, f"{wn}, {sheet}, {y}", f"{sub[y].max() - sub[y].min():.{dec}f}")
    sc = re.search(r"score S\s*=\s*([^.?]+?)(?:\.|\?| Which)", q)
    if sc and len(sub):
        e = sc.group(1).replace("×", "*").replace("−", "-")
        vals = sub.apply(lambda r: eval(re.sub(r"\b(" + "|".join(cols) + r")\b", lambda m: repr(float(r[m.group(1)])), e)), axis=1)
        lo = vals.min(); ties = sub[(vals - lo).abs() < 1e-9]
        by = [c for c in feats if c not in single and sub[c].nunique() > 1]
        add(f"S = {sc.group(1).strip()} on those {len(sub)} rows: " + "; ".join(f"row {int(r['_row'])}" + "".join(f" {c} {f(r[c])}" for c in by) + f" S {vals[i]:.{dec}f}" for i, r in sub.iterrows())
            + f"; minimum {lo:.{dec}f} at {len(ties)} row(s).", wsid, f"{wn}, {sheet}", f"{lo:.{dec}f}")
    rows = [int(x) for x in re.findall(r"\b(\d+)\b", " ".join(m.group(0) for m in re.finditer(r"worksheet rows? \d+(?:\s*(?:and|,)\s*\d+)*", q, re.I)))]
    picked = d[d["_row"].isin(rows)]
    for _, r in picked.iterrows():
        add(f"{wn} {sheet} {row(r)}.", wsid, f"{wn}, {sheet}, row {int(r['_row'])}", int(r["_row"]))
    if len(picked) == 2 and re.search(r"α|alpha", q) and len(resp) >= 2:
        a, b = picked.iloc[0], picked.iloc[1]; y1, y2 = resp[:2]
        d1, d2 = a[y1] - b[y1], a[y2] - b[y2]
        if d1 != d2:
            al = -d2 / (d1 - d2)
            line = f"{y1}/{y2} weighted score αY1 + (1 − α)Y2 for rows {int(a['_row'])} and {int(b['_row'])}: tie at α = {al:.4f}"
            if 0 <= al <= 1:
                lo_side = a if d2 < 0 else b
                hi_side = b if lo_side is a else a
                line += f"; below it row {int(lo_side['_row'])} scores lower, above it row {int(hi_side['_row'])}"
            add(line + ".", wsid, f"{wn}, {sheet}, rows {int(a['_row'])} and {int(b['_row'])}", f"{al:.4f}")
    if len(picked) == 1 and re.search(r"percentage of|below|above", q, re.I):
        r = picked.iloc[0]
        pc = re.search(r"\b(X\d+|Y\d+) as a percentage of (X\d+|Y\d+)", q)
        if pc:
            add(f"Row {int(r['_row'])}: {pc.group(1)} {f(r[pc.group(1)])} / {pc.group(2)} {f(r[pc.group(2)])} = {100 * r[pc.group(1)] / r[pc.group(2)]:.{dec}f}%.", wsid, f"{wn}, row {int(r['_row'])}", f"{100 * r[pc.group(1)] / r[pc.group(2)]:.{dec}f}%")
        sm = re.search(r"\b(X\d+) \+ (X\d+) below (X\d+)", q)
        if sm:
            a, b, c = sm.groups()
            add(f"Row {int(r['_row'])}: {a} + {b} = {f(r[a] + r[b])}; {c} - ({a} + {b}) = {f(r[c] - r[a] - r[b])}.", wsid, f"{wn}, row {int(r['_row'])}", f(r[c] - r[a] - r[b]))
    idn = re.search(r"\b(X\d+|Y\d+)\s*=\s*((?:[\d.]+\s*[×*]\s*)?(?:X\d+|Y\d+)(?:\s*[+\-]\s*(?:[\d.]+\s*[×*]\s*)?(?:X\d+|Y\d+))+)", q)
    if idn:
        e = idn.group(2).replace("×", "*")
        val = d.eval(e.replace(" ", "")) if False else eval(re.sub(r"\b(X\d+|Y\d+)\b", lambda m: f"d['{m.group(1)}']", e))
        bad = int(((d[idn.group(1)] - val).abs() > 1e-9).sum())
        add(f"Identity {idn.group(1)} = {idn.group(2)}: {bad} of {len(d)} rows violate it (max deviation {(d[idn.group(1)] - val).abs().max():.6g}).", wsid, f"{wn}, {sheet}", bad)
    cmp_ = re.search(r"\b(Y\d+) (?:is )?larger than (Y\d+)|\b(Y\d+) (?:is )?(?:greater|higher) than (Y\d+)", q)
    if cmp_:
        a, b = [g for g in cmp_.groups() if g][:2]
        n = int((d[a] > d[b]).sum())
        add(f"Rows with {a} > {b}: {n} of {len(d)} ({100 * n / len(d):.{dec}f}%); {a} = {b}: {int((d[a] == d[b]).sum())}.", wsid, f"{wn}, {sheet}", n)
    cap = re.search(r"\b(Y\d+|X\d+)\s*(≤|<=|≥|>=|<|>)\s*([\d.]+)", q)
    if cap and re.search(r"shortlist|requiring|which (?:workbook )?row", q, re.I):
        c, op, v = cap.group(1), {"≤": "<=", "≥": ">="}.get(cap.group(2), cap.group(2)), float(cap.group(3))
        s2 = d[eval(f"d[c] {op} v")]
        other = next((y for y in resp if y != c), None)
        if other and len(s2):
            lo = s2[other].min(); ties = s2[(s2[other] - lo).abs() < 1e-9]
            add(f"Rows with {c} {cap.group(2)} {f(v)}: {len(s2)}; smallest {other} {f(lo)} at " + "; ".join(row(r) for _, r in ties.iterrows()) + ".", wsid, f"{wn}, {sheet}", f(lo))
    if re.search(r"Pareto", q) and len(resp) >= 2:
        y1, y2 = resp[:2]
        P = []
        for i, r in d.iterrows():
            dom = ((d[y1] <= r[y1]) & (d[y2] <= r[y2]) & ((d[y1] < r[y1]) | (d[y2] < r[y2]))).any()
            if not dom:
                P.append(r)
        add(f"Pareto-optimal rows minimising {y1} and {y2}: {len(P)}: " + "; ".join(f"row {int(r['_row'])} ({y1} {f(r[y1])}, {y2} {f(r[y2])})" for r in P[:12]) + ".", wsid, f"{wn}, {sheet}", len(P))
    tm = re.search(r"\b(X\d+) to (X\d+)\b", q)
    if tm and re.search(r"group|template", q, re.I):
        a, b = feats.index(tm.group(1)), feats.index(tm.group(2))
        g = d.groupby(feats[a:b + 1]).size()
        add(f"Grouping by {', '.join(feats[a:b + 1])}: {len(g)} distinct templates; sizes " + ", ".join(f"{k} x {v}" for k, v in g.value_counts().sort_index().items()) + " (rows per template x templates).", wsid, f"{wn}, {sheet}", len(g))
    ex = re.search(r"every feature except (X\d+)", q)
    if ex:
        k = ex.group(1); keep = [c for c in feats if c != k]
        g = d.groupby(keep)[k].agg(["nunique", "size"])
        allv = d[k].nunique()
        add(f"Holding every feature except {k} fixed: {len(g)} matched groups; groups with all {allv} {k} values: {int((g['nunique'] == allv).sum())}; group sizes "
            + ", ".join(f"{s} x {n}" for s, n in g['size'].value_counts().sort_index().items()) + ".", wsid, f"{wn}, {sheet}", len(g),
            ("Yes" if (g['nunique'] == allv).all() else "No") if re.search(r"\bevery group (?:include|contain|ha)|\ball groups? (?:include|contain|ha)", q, re.I) else "")
        # "does every group include all four recorded orientations?" was led "No." with 192 of 192 complete (5681338e)
    if re.search(r"which .*codes? .*occur|codes actually occur|distinct pairs|pairs (?:are )?present|how many different", q, re.I):
        for c in named:
            if c in feats and not re.search(rf"{c}\s*=", q):
                add(f"{c} values in {wn}: {', '.join(f(v) for v in sorted(d[c].unique()))} ({d[c].nunique()} distinct; counts " + ", ".join(f"{f(k)} {v}" for k, v in d[c].value_counts().sort_index().items()) + ").", wsid, f"{wn}, {sheet}, {c}", d[c].nunique())
        pr = [c for c in named if c in feats]
        if len(pr) == 2 and re.search(r"pair", q, re.I):
            a, b = pr
            p = d.groupby([a, b]).size()
            zero = d[d[a] == 0][b].unique()
            add(f"Distinct ({a}, {b}) pairs: {len(p)} of {d[a].nunique() * d[b].nunique()} possible; {b} with {a} = 0: {', '.join(f(v) for v in sorted(zero))}; "
                f"{a} = 0 rows {int((d[a] == 0).sum())}.", wsid, f"{wn}, {sheet}, {a} {b}", len(p))
    each = re.search(r"for each \w+ value (X\d+), how many different (X\d+)", q, re.I)
    if each:
        a, b = each.groups()
        g = d.groupby(a)[b].nunique()
        add(f"Distinct {b} values per {a}: " + "; ".join(f"{f(k)}: {v}" for k, v in g.items()) + ".", wsid, f"{wn}, {sheet}", g.max())
    if csv and re.search(r"\bCSV\b|join|cell [A-Z]\d+|replacement", q, re.I):
        csid, c = csv
        cn = tools.name(csid)
        m = d.merge(c, on=feats, how="outer", suffixes=("_wb", "_csv"), indicator=True)
        both = m[m["_merge"] == "both"]
        line = f"Joining {wn} and {cn} on {', '.join(feats)}: {len(both)} matched rows ({int((m['_merge'] == 'left_only').sum())} only in the workbook, {int((m['_merge'] == 'right_only').sum())} only in the CSV)"
        for y in resp:
            dd = (both[f"{y}_wb"] - both[f"{y}_csv"]).abs()
            line += f"; {y} cells differing by more than 1e-10: {int((dd > 1e-10).sum())} (max {dd.max():.6g})"
        add(line + ".", csid, f"{cn} and {wn}", len(both))
        cell = re.search(r"cell ([A-Z])(\d+)", q)
        if cell:
            ci = ord(cell.group(1)) - 65; ri = int(cell.group(2))
            r = d[d["_row"] == ri]
            if len(r) and ci < len(cols):
                r = r.iloc[0]; col = cols[ci]
                mm = c.merge(r[feats].to_frame().T.astype(float), on=feats)
                add(f"{wn} {sheet} cell {cell.group(1)}{ri} = {col} {r[col]:.3f} (" + ", ".join(f"{k} {f(r[k])}" for k in feats) + f"); {cn} row(s) with the same features: "
                    + "; ".join(f"{col} {v:.3f}" for v in mm[col]) + (f"; difference {r[col] - mm[col].iloc[0]:+.3f}" if len(mm) else "") + ".", csid, f"{cn}, {col}", f"{r[col]:.3f}")
    return out
