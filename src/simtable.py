"""One large CSV of simulation rows with a data-dictionary workbook (Urban Building Energy Stock: 812,636 rows, a ReadMe
sheet of names, roles, units and ranges): CSV-line addressing, the dictionary's units and ranges against the data,
header mismatches, a Context shortlist (filters, then a ranking), group counts and means, per-line arithmetic and a
question's own formula over column names (24 Test rows; v13 answered 'does not give' or applied no filter).
"""
import re

import pandas as pd

import tools
from common import words

GENERIC = {"energy", "usage", "value", "file"}
OPS = {"≥": ">=", "≤": "<=", ">=": ">=", "<=": "<=", ">": ">", "<": "<", "=": "=="}


def _dictionary(sids, header):
    """{csv column: {type, name, unit, description}} from a cited workbook sheet whose first column lists the CSV header."""
    for sid in sids:
        if not tools.name(sid).lower().endswith((".xlsx", ".xls")):
            continue
        try:
            sheets = pd.read_excel(tools.path(sid), sheet_name=None, header=None)
        except Exception:
            continue
        for sh, x in sheets.items():
            if x.shape[1] < 3:
                continue
            names = [str(v).strip() for v in x.iloc[:, 0]]
            if sum(n in header for n in names) >= max(5, len(header) // 3):
                out, rows = {}, {}
                for _, r in x.iloc[1:].iterrows():
                    n = str(r[0]).strip()
                    rows[n] = {"type": str(r[1]).strip(), "name": str(r[2]).strip(), "unit": str(r[3]).strip(),
                               "description": str(r[4]).strip() if x.shape[1] > 4 else ""}
                return sid, sh, rows
    return None, None, {}


def _words(s):
    return words(s.replace("_", " "), chars="a-z", min_len=1, stop=GENERIC, ordered=True)


def _named(q, cols, dic):
    """Columns the question names: the exact header, its acronym (EUI), or all its distinctive words (two of three)."""
    ql = q.lower()
    qw = set(re.findall(r"[a-z]+", ql.replace("-", " ")))
    stem = lambda w: w[:6]
    qs = {stem(w) for w in qw}
    out = []
    for c in cols:
        if re.search(rf"(?<![\w]){re.escape(c)}(?![\w])", q):
            out.append(c); continue
        parts = [p for p in re.split(r"[_\-\s]+", c) if p]
        acro = "".join(p[0] for p in parts if p.lower() not in GENERIC or True).upper()
        if len(acro) >= 3 and re.search(rf"\b{acro}\b", q):
            out.append(c); continue
        if any(p.isupper() and len(p) >= 3 and re.search(rf"\b{p}\b", q) for p in parts):     # 'the HVAC parameter'
            out.append(c); continue
        ws = [w for w in _words(c) if len(w) >= 3]
        hit = sum(stem(w) in qs for w in ws)
        if ws and (hit == len(ws) or (len(ws) >= 3 and hit >= len(ws) - 1)):
            out.append(c)
    exact = [c for c in out if c in q]
    return sorted(set(out), key=lambda c: (c not in exact, q.lower().find(_words(c)[0]) if _words(c) else 0))


def _lines(q):
    out = []
    for a, b in re.findall(r"CSV lines? (\d+)(?:\s*(?:and|to|,)\s*(\d+))?", q, re.I):
        out += [int(a)] + ([int(b)] if b else [])
    if re.search(r"\bfirst (?:data )?(?:record|row)\b", q, re.I):
        out.append(2)
    if re.search(r"\blast (?:data )?(?:record|row)\b", q, re.I):
        out.append(-1)
    return list(dict.fromkeys(out))


def _fmt(v, dec=2):
    if isinstance(v, float):
        return f"{v:,.{dec}f}" if abs(v) >= 0.01 or v == 0 else f"{v:.6g}"
    return str(v)


def _conditions(text, d, cols):
    """'Historical weather, Terraced type, renewable usage Yes, HVAC_Efficiency ≥ 3.5' -> [(label, mask)]."""
    out = []
    for part in re.split(r",\s*|;\s*|\band\b", text):
        part = part.strip(" .")
        if not part:
            continue
        m = re.search(r"([A-Za-z][\w\-]*(?:[ _][A-Za-z][\w\-]*)*)\s*(≥|≤|>=|<=|>|<|=)\s*(-?[\d.]+)", part)
        if m:
            c = next((c for c in cols if c.lower() == m.group(1).strip().lower()), None) or next(iter(_named(m.group(1), cols, {})), None)
            if c is not None and pd.api.types.is_numeric_dtype(d[c]):
                v = float(m.group(3)); op = OPS[m.group(2)]
                out.append((f"{c} {m.group(2)} {m.group(3)}", eval(f"d[c] {op} v")))
                continue
        best = None
        for c in cols:
            if pd.api.types.is_numeric_dtype(d[c]) or d[c].nunique() > 30:
                continue
            for val in d[c].dropna().unique():
                sv = str(val)
                if re.search(rf"\b{re.escape(sv)}\b", part, re.I):
                    score = len(sv) + 10 * sum(w in part.lower() for w in _words(c))
                    if best is None or score > best[0]:
                        best = (score, c, val)
        if best:
            out.append((f"{best[1]} = {best[2]}", d[best[1]] == best[2]))
    return out


def sim_facts(question, context, sids, dec=2):
    """-> [(fact line, sid, locator, quote)]"""
    csv = None
    for sid in sids:
        if tools.name(sid).lower().endswith(".csv"):
            try:
                d = tools.table(sid)
            except Exception:
                continue
            if len(d) >= 5000 and d.shape[1] >= 10:
                csv = (sid, d)
                break
    if not csv:
        return []
    sid, d = csv
    cols = list(d.columns)
    wsid, wsheet, dic = _dictionary(sids, set(cols))
    if not dic:
        return []
    q = question
    fn = tools.name(sid); wn = tools.name(wsid)
    out = []
    add = lambda line, s, loc, quote, v="": out.append((line, s, loc, str(quote)[:120]) + ((v,) if v else ()))
    named = _named(q, cols, dic)
    lines = _lines(q)

    if re.search(r"how many (?:data )?(?:rows|records)|actually in|more than a million|row count", q, re.I) and not re.search(r"shortlist|meet", q, re.I):
        add(f"{fn}: {len(d):,} data rows (CSV lines 2 to {len(d) + 1:,}; line 1 is the header), {len(cols)} columns.", sid, f"{fn}, all rows", len(d))
    for c in named if re.search(r"\bunit\b|workbook|dictionary|according to|label|range|mean\b.*\?|people|documented|support|should i add|together", q, re.I) else []:
        if c in dic:
            e = dic[c]
            add(f"{wn} sheet {wsheet}, {c}: role {e['type']}, name '{e['name']}', unit '{e['unit']}'; {e['description'][:220]}", wsid, f"{wn}, {wsheet}, {c}", e["unit"])
    if re.search(r"header|mismatch|lookup fails|import expects|not in the csv|missing from", q, re.I):
        only_w = [n for n in dic if n not in cols]; only_c = [c for c in cols if c not in dic]
        add(f"Names in {wn} but not in the {fn} header: {', '.join(only_w) or 'none'}; header columns not in {wn}: {', '.join(only_c) or 'none'}.", wsid, f"{wn}, {wsheet}", ", ".join(only_w))
    for c in named:
        rg = re.match(r"^\s*(-?[\d.]+)\s*(?:to|-|–)\s*(-?[\d.]+)\s*$", dic.get(c, {}).get("unit", ""))
        if rg and pd.api.types.is_numeric_dtype(d[c]) and re.search(r"range|minimum|maximum|bound|below|above", q, re.I):
            lo, hi = float(rg.group(1)), float(rg.group(2))
            add(f"{c}: documented range {rg.group(1)} to {rg.group(2)} ({wn}); in {fn} min {_fmt(float(d[c].min()))}, max {_fmt(float(d[c].max()))}; "
                f"{int((d[c] < lo).sum()):,} rows below {rg.group(1)}, {int((d[c] > hi).sum()):,} rows above {rg.group(2)}.", sid, f"{fn}, {c}", f"{d[c].min()} {d[c].max()}")
    if re.search(r"different values|distinct values|unique key|as if it were .* id", q, re.I):
        for c in named[:2]:
            add(f"{c} in {fn}: {d[c].nunique():,} distinct values over {len(d):,} rows; {'unique' if d[c].is_unique else 'not unique'} "
                f"(most frequent {d[c].value_counts().index[0]} x {d[c].value_counts().iloc[0]:,}).", sid, f"{fn}, {c}", d[c].nunique())
    fl = re.search(r"first letter of (\w+)", q, re.I)
    if fl and named:
        b = next((c for c in cols if c.lower() == fl.group(1).lower()), None)
        a = next((c for c in named if c != b), None)
        if a and b:
            bad = int((d[a].astype(str) != d[b].astype(str).str[0]).sum())
            add(f"Rows where {a} differs from the first letter of {b}: {bad:,} of {len(d):,}.", sid, f"{fn}, {a} vs {b}", bad)

    # the Context's (or question's) shortlist, then its ranking
    sl = re.search(r"Shortlist:\s*([^.]*(?:\.\d[^.]*)*)\.", context)
    if sl and re.search(r"shortlist", q, re.I):
        conds = _conditions(sl.group(1), d, cols)
        mask = pd.Series(True, index=d.index)
        for _, m in conds:
            mask &= m
        s = d[mask]
        add(f"Shortlist ({'; '.join(l for l, _ in conds)}): {len(s):,} rows of {len(d):,}.", sid, f"{fn}, shortlist", len(s))
        rk = re.search(r"Rank by (?:full-precision )?([\w\-]+) (ascending|descending)", context, re.I)
        if rk and rk.group(1) in cols and len(s):
            c = rk.group(1); asc = rk.group(2).lower() == "ascending"
            s = s.assign(_line=s.index + 2).sort_values([c, "_line"], ascending=[asc, True])
            top = s.head(3)
            add(f"Shortlist ranked by {c} {rk.group(2)}, then CSV line: " + "; ".join(f"{i + 1}. line {r._line} {c} {r[c]:.6f}" for i, (_, r) in enumerate(top.iterrows())) + ".",
                sid, f"{fn}, CSV line {top.iloc[0]._line}", f"{top.iloc[0][c]}")
            n = re.search(r"\b(\d+)\s+shortlisted", q)
            if n and int(n.group(1)) <= len(s):
                k = int(n.group(1))
                r2 = s.assign(_r=s[c].round(2)).sort_values(["_r", "_line"], ascending=[asc, True])
                a, b = s.iloc[k - 1], r2.iloc[k - 1]
                add(f"Record {k} at full precision: line {a._line} ({c} {a[c]:.6f}); record {k} after rounding {c} to two decimals with CSV line as tie-break: line {b._line} "
                    f"({c} {b[c]:.6f}, rounded {b[c]:.2f}); {'the same record' if a._line == b._line else 'different records'}.", sid, f"{fn}, CSV lines {a._line} and {b._line}", f"{a._line} {b._line}")
            ub = re.search(r"upper ([\w\-]+|HVAC) bound of ([\d.]+)", q, re.I)
            if ub:
                c2 = next(iter(_named(ub.group(1), cols, dic)), None) or next((c for c in cols if ub.group(1).lower() in c.lower()), None)
                if c2:
                    v = float(ub.group(2)); ex = int((s[c2] > v).sum())
                    add(f"An upper bound {c2} <= {ub.group(2)} on the {len(s):,} shortlisted rows excludes {ex:,} and keeps {len(s) - ex:,}.", sid, f"{fn}, {c2}", ex)

    within = re.search(r"\bwithin (\w+)(?: \w+)? only", q, re.I)
    sub = d
    if within:
        cs = _conditions(within.group(1), d, cols)
        if cs:
            sub = d[cs[0][1]]
    cat = [c for c in named if not pd.api.types.is_numeric_dtype(d[c]) and d[c].nunique() <= 30]
    num = [c for c in named if pd.api.types.is_numeric_dtype(d[c])]
    if not num and re.search(r"\bEUIs?\b", q):
        num = [c for c in cols if c == "Energy_Use_Intensity"]
    if cat and re.search(r"\bmean|average|row counts|separate|how many", q, re.I) and not lines:
        c = cat[0]
        g = sub.groupby(c)
        line = f"By {c}" + (f" (within {within.group(1)} only, {len(sub):,} rows)" if within else "") + ": " + "; ".join(
            f"{k} {len(v):,} rows" + (f", mean {num[0]} {v[num[0]].mean():.{dec}f}" if num else "") for k, v in g)
        if num and g.ngroups == 2:
            ms = g[num[0]].mean()
            line += f"; {ms.index[1]} minus {ms.index[0]}: {ms.iloc[1] - ms.iloc[0]:+.{dec}f}; equal weighting of the two means {ms.mean():.{dec}f}; all-row mean {sub[num[0]].mean():.{dec}f}"
        add(line + ".", sid, f"{fn}, {c}", g.ngroups)
    elif num and re.search(r"weather-group|group mean", q, re.I) and "Weather_File" in cols:
        g = d.groupby("Weather_File")[num[0]].mean()
        add(f"Mean {num[0]} by Weather_File: " + "; ".join(f"{k} {v:.{dec}f}" for k, v in g.items()) + f"; equal weighting of those means {g.mean():.{dec}f}; all-row mean {d[num[0]].mean():.{dec}f} over {len(d):,} rows.",
            sid, f"{fn}, {num[0]}", f"{d[num[0]].mean():.{dec}f}")

    # named CSV lines: their values, then arithmetic over them
    rows = {}
    for ln in lines:
        i = len(d) - 1 if ln == -1 else ln - 2
        if 0 <= i < len(d):
            rows[i + 2] = d.iloc[i]
    show = named or cols
    for ln, r in rows.items():
        add(f"CSV line {ln} of {fn}: " + ", ".join(f"{c} {_fmt(r[c], 6) if isinstance(r[c], float) else r[c]}" for c in show) + ".", sid, f"{fn}, CSV line {ln}", ln)
    if len(rows) == 2 and re.search(r"percent|change|differ|attribute", q, re.I):
        (la, ra), (lb, rb) = sorted(rows.items())
        m = re.search(r"from (?:CSV )?line (\d+) to (?:CSV )?line (\d+)", q, re.I)
        src, dst = (int(m.group(1)), int(m.group(2))) if m else (la, lb)
        for c in num[:2] or [c for c in cols if c == "Energy_Use_Intensity"]:
            v0, v1 = rows[src][c], rows[dst][c]
            add(f"{c} from line {src} ({v0:.6f}) to line {dst} ({v1:.6f}): change {v1 - v0:+.6f}, {100 * (v1 - v0) / v0:+.{dec}f}%.", sid, f"{fn}, CSV lines {src} and {dst}", f"{100 * (v1 - v0) / v0:.{dec}f}%")
        diff = [c for c in cols if dic.get(c, {}).get("type", "").lower() == "input" and ra[c] != rb[c]]
        add(f"Input columns that differ between lines {la} and {lb}: " + (", ".join(f"{c} {ra[c]} vs {rb[c]}" for c in diff) or "none") + ".", sid, f"{fn}, CSV lines {la} and {lb}", len(diff))
    if rows:
        r = next(iter(rows.values())); ln = next(iter(rows))
        _arithmetic(q, r, ln, cols, dic, fn, sid, add, dec, rows)
    return out


def _arithmetic(q, r, ln, cols, dic, fn, sid, add, dec, allrows):
    unit = lambda c: dic.get(c, {}).get("unit", "")
    # a formula written with column names: (A/B × C + D × E)/F
    expr = re.search(r"[(\[]?[A-Z][\w\-]*(?:\s*[×x*/+\-−]\s*[(\[]?[\w\-.]+[)\]]?)+[)\]]?(?:\s*[×x*/]\s*[(\[]?[A-Z][\w\-]*[)\]]?)*", q.replace("(", " ( ").replace(")", " ) "))
    raw = re.sub(r"\s+", " ", q[q.find("Calculate"):] if "Calculate" in q else "")
    cand = re.search(r"\(?\s*[A-Z][\w\-]*\s*[/×*+\-−].*?(?=\.\s|\?|$)", raw)
    if cand:
        e = cand.group(0)
        used = [c for c in sorted(cols, key=len, reverse=True) if c in e]
        if len(used) >= 2:
            py = e.replace("×", "*").replace("−", "-")
            for c in used:
                py = py.replace(c, f"__{cols.index(c)}__")
            try:
                val = eval(re.sub(r"__(\d+)__", lambda m: repr(float(r[cols[int(m.group(1))]])), py))
                add(f"CSV line {ln}: {e.strip()} = {val:.6f}" + (f"; reported Energy_Use_Intensity {r['Energy_Use_Intensity']:.6f}, rounded {val:.2f} vs {r['Energy_Use_Intensity']:.2f} "
                    f"({'match' if round(val, 2) == round(r['Energy_Use_Intensity'], 2) else 'no match'})" if "Energy_Use_Intensity" in cols and "Energy_Use_Intensity" not in used else "") + ".",
                    sid, f"{fn}, CSV line {ln}", f"{val:.6f}",
                    ("Yes" if round(val, 2) == round(r['Energy_Use_Intensity'], 2) else "No")
                    if "Energy_Use_Intensity" in cols and "Energy_Use_Intensity" not in used and re.search(r"\bdoes (?:it|this|that|the \w+) (?:match|reproduce|agree)", q, re.I) else "")
                # "Does it match the reported Energy_Use_Intensity to two decimals?" was led "No." on a match (26d00e48)
            except Exception:
                pass
    # 'add A and B ... from C' / 'A plus B minus C reproduce D'
    m = re.search(r"\badd ([\w\-]+) and ([\w\-]+)\b.*?(?:from|against) the reported ([\w\-]+)", q, re.I)
    if m and all(x in cols for x in m.groups()):
        a, b, c = m.groups(); s = r[a] + r[b]
        add(f"CSV line {ln}: {a} {r[a]} + {b} {r[b]} = {s:.{dec}f}; reported {c} {r[c]}; gap {s - r[c]:+.{dec}f}.", sid, f"{fn}, CSV line {ln}", f"{s:.{dec}f}")
    m = re.search(r"(\w+) plus (\w+)(?: minus ([\w ]+?))? (?:reproduce|equal|match|give)s? ([\w\-]+)", q, re.I)
    if m and m.group(4) in cols:
        tgt = m.group(4); u = unit(tgt)
        pick = lambda w: next((c for c in cols if w.lower() in c.lower() and unit(c) == u and c != tgt), None)
        a, b = pick(m.group(1)), pick(m.group(2)); c = pick(m.group(3).split()[0]) if m.group(3) else None
        if a and b:
            s = r[a] + r[b] - (r[c] if c else 0)
            add(f"CSV line {ln}: {a} {r[a]} + {b} {r[b]}" + (f" - {c} {r[c]}" if c else "") + f" = {s:.{dec}f}; reported {tgt} {r[tgt]}; gap {r[tgt] - s:+.{dec}f}.", sid, f"{fn}, CSV line {ln}", f"{s:.{dec}f}")
    # a per-area value applied to a hypothetical area, hours and days
    area = re.search(r"([\d.]+)\s*m²\s*(\w+)", q)
    if area:
        A = float(area.group(1)); thing = area.group(2)
        hours = re.search(r"([\d,]+)\s*hours", q); days = re.search(r"([\d,]+)\s*days", q)
        for c in _named(q, cols, dic):
            u = unit(c)
            if not re.search(r"/m²|%", u) or c not in r:
                continue
            v = float(r[c])
            if "%" in u:
                gs = [(l2, float(r2[c]) / 100 * A, float(r2[c])) for l2, r2 in allrows.items()]
                line = "; ".join(f"CSV line {l2}: {c} {v2:g} {u} of {A:g} m² {thing} = {g:.{dec}f} m²" for l2, g, v2 in gs)
                if len(gs) == 2:
                    line += f"; increase from line {gs[0][0]} to line {gs[1][0]}: {gs[1][1] - gs[0][1]:+.{dec}f} m²"
                add(line + ".", sid, f"{fn}, CSV line {ln}, {c}", f"{gs[0][1]:.{dec}f}")
                continue
            per = v * A
            unit_per = u.replace("/m²", "").replace("liter", "L")
            line = f"CSV line {ln}: {c} {v:g} {u} x {A:g} m² = {per:.{dec}f} {unit_per}"
            if hours and unit_per.strip().upper() == "W":
                h = float(hours.group(1).replace(",", ""))
                line += f"; x {h:g} h = {per * h:,.{dec}f} Wh = {per * h / 1000:,.{dec}f} kWh a year"
            if days and "day" in unit_per:
                n = float(days.group(1).replace(",", ""))
                line += f"; x {n:g} days = {per * n:,.{dec}f} L a year"
                cp = re.search(r"([\d.]+)\s*kJ/\(kg·K\)", q); dt = re.search(r"([\d.]+)\s*K (?:temperature )?rise", q); eff = re.search(r"efficiency (?:of )?(\d+(?:\.\d+)?)", q)
                if cp and dt:
                    kwh = per * n * float(cp.group(1)) * float(dt.group(1)) / 3600
                    line += f"; useful heat {per * n:,.{dec}f} kg x {cp.group(1)} kJ/(kg·K) x {dt.group(1)} K / 3600 = {kwh:,.{dec}f} kWh"
                    if eff:
                        line += f"; input at efficiency {eff.group(1)}: {kwh / float(eff.group(1)):,.{dec}f} kWh"
            add(line + ".", sid, f"{fn}, CSV line {ln}, {c}", f"{per:.{dec}f}")
