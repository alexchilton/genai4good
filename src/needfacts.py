"""Official-statistics workbooks with side-by-side year tables per sheet (NEED headline tables: 'Table 5a: Number of
dwellings', '5b: Mean', '5c: Median' by property type, floor area ...; England and Wales and Scotland workbooks):
the named categories' dwellings, mean and median for a year and fuel, differences and ratios, a count-weighted
combined mean (and why medians do not combine), sample totals in TWh, mean against median, gas against electricity
samples, nation against nation, subtotal structure, a hypothetical saving, and the cover sheet's period and rounding
notes (12 Test rows; v14 gave the same 9,433.8 kWh as both mean and median).
"""
import re
from functools import lru_cache

import pandas as pd

import tools

KIND = {"a": "dwellings", "b": "mean", "c": "median"}
SKIP = {"all", "the", "and", "more", "less", "over", "under", "wales", "england", "scotland", "north", "south", "east", "west"}


@lru_cache(maxsize=8)
def _book(sid):
    """{(sheet title, kind): DataFrame year x category} plus the cover-sheet text."""
    x = pd.read_excel(tools.path(sid), sheet_name=None, header=None)
    out, cover = {}, ""
    for sh, v in x.items():
        if sh.lower().startswith(("cover", "notes", "contents")):
            cover += " ".join(str(a) for a in v.iloc[:, 0].dropna()) + " "
            continue
        title = str(v.iloc[0, 0])
        hr = next((i for i in range(min(15, len(v))) if str(v.iloc[i, 0]).strip() == "Year"), None)
        if hr is None:
            continue
        starts = [j for j in range(v.shape[1]) if str(v.iloc[hr, j]).strip() == "Year"]
        for k, j0 in enumerate(starts):
            j1 = starts[k + 1] - 1 if k + 1 < len(starts) else v.shape[1]
            cols = [str(c).strip() for c in v.iloc[hr, j0 + 1:j1]]
            keep = [i for i, c in enumerate(cols) if c and c != "nan"]
            lab = " ".join(str(a) for a in v.iloc[max(0, hr - 3):hr, j0].dropna())
            m = re.search(r"Table \d+(?:\.\d+)?([abc])", lab)
            kind = KIND.get(m.group(1)) if m else ("mean" if re.search(r"mean", lab, re.I) else "median" if re.search(r"median", lab, re.I) else "dwellings")
            body = v.iloc[hr + 1:, j0:j1]
            body = body[body.iloc[:, 0].astype(str).str.match(r"^\d{4}")]
            d = pd.DataFrame({cols[i]: pd.to_numeric(body.iloc[:, 1 + i], errors="coerce").values for i in keep}, index=body.iloc[:, 0].astype(str).str[:4].values)
            out[(title, kind)] = d
    return out, cover


def _words(s):
    return {w[:5] for w in re.findall(r"[a-z]+", s.lower()) if len(w) >= 3 and w not in SKIP}


def need_facts(question, context, sids, dec=1):
    """-> [(fact line, sid, locator, quote)]"""
    books, stems = [], {tools.name(s).rsplit(".", 1)[0] for s in sids if tools.name(s).lower().endswith(".xlsx")}
    for s in sids:
        n = tools.name(s)
        if n.lower().endswith((".xlsx", ".ods")) and not (n.lower().endswith(".ods") and n.rsplit(".", 1)[0] in stems):
            try:
                t, cover = _book(s)
            except Exception:
                continue
            if t:
                books.append((s, n, t, cover))
    if not books:
        return []
    q = question
    out = []
    add = lambda line, sid, loc, quote: out.append((line, sid, loc, str(quote)[:120]))
    yr = (re.findall(r"\b(20\d\d)\b", q) or re.findall(r"\b(20\d\d)\b", context) or ["2024"])[-1]
    fuels = [f for f in ("gas", "electricity") if re.search(f, q, re.I)] or ["gas"]
    nation = lambda n: "Scotland" if "scotland" in n.lower() else "England and Wales"
    both = re.search(r"Scotland.*England|England.*Scotland", q)
    want = books if both else [b for b in books if (nation(b[1]) == "Scotland") == bool(re.search(r"Scotland", q))] or books
    qw = _words(q.replace("-", " ").replace("flats", "flat").replace("houses", "house"))
    band = re.search(r"up to (\d+) m²|two lower size bands", q, re.I)
    picked = {}
    for s, n, t, cover in want:
        for (title, kind), d in t.items():
            f = "gas" if re.search(r"\bgas\b", title, re.I) else "electricity" if re.search(r"electric", title, re.I) else None
            if f not in fuels or yr not in d.index:
                continue
            cats = [c for c in d.columns if c != "Unknown" and _words(c) and _words(c) <= qw and not re.search(r"\d|£", c)]
            if band and re.search(r"floor area", title, re.I):
                cats = [c for c in d.columns if re.match(r"(50 or less|51 - 100)$", c)]
            if re.search(r"over 200|201 and 250|201 - 250", q, re.I) and re.search(r"floor area", title, re.I):
                cats = [c for c in d.columns if c in ("Over 200", "201 - 250", "Over 250")]
            if not cats and re.search(r"sample|typical|all dwellings|subtotal|total", q, re.I) and re.search(r"floor area|property type", title, re.I):
                cats = [c for c in d.columns if c.startswith("All")]
            for c in cats:
                picked.setdefault((n, s, f, title, c), {})[kind] = d.loc[yr, c]
    cover_lines = []
    if re.search(r"dates|cover|calendar-year|rounding|precision|decimal", q, re.I):
        for s, n, t, cover in want[:1]:
            sent = [x.strip() for x in re.split(r"(?<=[.])\s+", cover) if re.search(r"gas year|mid-May|calendar|electricity year|rounded|decimal|significant", x, re.I)]
            if sent:
                cover_lines.append((f"{n} cover/notes: " + " ".join(sent[:6]), s, f"{n}, Cover sheet", sent[0][:80]))
    if not picked:
        return cover_lines
    named = {k for k in picked if not k[4].startswith("All")}
    if named:                                        # the named categories' tables only; their 'All ...' kept beside them
        tabs = {k[3] for k in named}
        picked = {k: v for k, v in picked.items() if k[3] in tabs}
    else:                                            # only totals: one table per fuel is enough
        keep = {}
        for k in sorted(picked, key=lambda k: (not (_words(k[3].split(":")[-1]) - {"consu", "gas", "elect"}) <= qw, int(re.search(r"\d+", k[3]).group()))):
            keep.setdefault((k[0], k[2]), k[3])
        picked = {k: v for k, v in picked.items() if keep.get((k[0], k[2])) == k[3]}
    groups = {}
    for (n, s, f, title, c), v in picked.items():
        groups.setdefault((n, s, f, title), []).append((c, v))
    for (n, s, f, title), cs in groups.items():
        tbl = title.split(":")[0]
        add(f"{nation(n)} {f} {yr} ({n}, {tbl}: {title.split(':', 1)[-1].strip()}): " + "; ".join(
            f"{c}: dwellings {v.get('dwellings', float('nan')):,.0f}, mean {v.get('mean', float('nan')):,.{dec}f} kWh, median {v.get('median', float('nan')):,.{dec}f} kWh" for c, v in cs) + ".",
            s, f"{n}, {tbl}, {yr}", tbl)
        ok = [(c, v) for c, v in cs if not pd.isna(v.get("mean")) and not pd.isna(v.get("dwellings"))]
        ok = [(c, v) for c, v in ok if not c.startswith("All")] or ok          # combine the named groups, not their totals
        if len(ok) == 2 and re.search(r"more|difference|ratio|than", q, re.I) and not re.search(r"weight|combine", q, re.I):
            (a, va), (b, vb) = ok
            add(f"Mean {a} minus mean {b}: {va['mean'] - vb['mean']:,.{dec}f} kWh; {a} / {b} = {va['mean'] / vb['mean']:.2f}.", s, f"{n}, {tbl}", "")
        if len(ok) >= 2 and re.search(r"weight|combine|together", q, re.I):
            N = sum(v["dwellings"] for _, v in ok); M = sum(v["dwellings"] * v["mean"] for _, v in ok) / N
            add(f"Count-weighted mean of {' and '.join(c for c, _ in ok)}: (" + " + ".join(f"{v['dwellings']:,.0f} x {v['mean']:,.{dec}f}" for _, v in ok) + f") / {N:,.0f} = {M:,.{dec}f} kWh over {N:,.0f} dwellings; "
                "medians cannot be combined that way (a combined median needs the underlying distribution).", s, f"{n}, {tbl}", f"{M:.{dec}f}")
        for c, v in ok:
            if re.search(r"TWh", q):
                add(f"{c} {f} {yr}: {v['dwellings']:,.0f} dwellings x {v['mean']:,.{dec}f} kWh = {v['dwellings'] * v['mean'] / 1e9:,.2f} TWh (the matched sample only).", s, f"{n}, {tbl}", "")
            if re.search(r"median", q, re.I) and re.search(r"higher|typical", q, re.I) and not pd.isna(v.get("median")):
                add(f"{c} {f} {yr}: mean {v['mean']:,.{dec}f} kWh is {100 * (v['mean'] - v['median']) / v['median']:.2f}% above the median {v['median']:,.{dec}f} kWh.", s, f"{n}, {tbl}", "")
        if re.search(r"subtotal|adding all|too large", q, re.I):
            d = next(b[2] for b in books if b[1] == n)[(title, "dwellings")]
            r = d.loc[yr]
            parts = [c for c in d.columns if not c.startswith("All") and c != "Unknown"]
            subs = [c for c in d.columns if c.startswith("All") and c != "All dwellings"]
            add(f"{tbl} {yr} dwellings: sum of every column {r.sum(skipna=True):,.0f}; the property-type columns alone {r[parts].sum():,.0f}; "
                + " + ".join(f"{c} {r[c]:,.0f}" for c in subs) + f" = {r[subs].sum():,.0f}; All dwellings {r.get('All dwellings', float('nan')):,.0f}.", s, f"{n}, {tbl}", "")
    if re.search(r"electricity sample", q, re.I):
        for s, n, t, _ in want:
            g = next((d for (ti, k), d in t.items() if k == "dwellings" and re.search(r"\bgas\b", ti, re.I) and "All dwellings" in d and yr in d.index), None)
            e = next((d for (ti, k), d in t.items() if k == "dwellings" and re.search(r"electric", ti, re.I) and "All dwellings" in d and yr in d.index), None)
            if g is not None and e is not None:
                a, b = g.loc[yr, "All dwellings"], e.loc[yr, "All dwellings"]
                add(f"{nation(n)} {yr} samples: electricity {b:,.0f} dwellings, gas {a:,.0f}; difference {b - a:,.0f}.", s, n, f"{b - a:.0f}")
    if both:
        mm = {}
        for (n, s, f, title, c), v in picked.items():
            if not pd.isna(v.get("mean")):
                mm.setdefault(c, {})[nation(n)] = (v["mean"], s, n)
        for c, d_ in mm.items():
            if len(d_) == 2:
                sc, ew = d_["Scotland"][0], d_["England and Wales"][0]
                add(f"{c} {yr} mean: Scotland {sc:,.{dec}f} kWh, England and Wales {ew:,.{dec}f} kWh; Scotland {100 * (sc - ew) / ew:+.2f}% against England and Wales.", d_["Scotland"][1], d_["Scotland"][2], "")
    hom = re.findall(r"(\d+) ([a-z\- ]+?) (?:homes|houses|flats)", q, re.I)
    cut = re.search(r"fell by (\d+(?:\.\d+)?)%|(\d+(?:\.\d+)?)% (?:cut|saving|reduction)", q)
    if hom and cut:
        pct = float(cut.group(1) or cut.group(2)) / 100
        tot = 0.0; parts = []
        for k, w in hom:
            ws = _words(w.replace("-", " ")) | ({"flat"} if re.search(rf"{re.escape(w)} flats", q) else set())
            hit = [(c, v) for (n, s, f, title, c), v in picked.items() if _words(c) and _words(c) <= ws | {"house"} and not pd.isna(v.get("mean"))]
            if hit:
                c, v = hit[0]; e = int(k) * v["mean"] * pct; tot += e
                parts.append(f"{k} x {c} {v['mean']:,.{dec}f} kWh x {pct:.0%} = {e:,.{dec}f} kWh")
        if parts:
            pr = re.search(r"£\s?([\d.]+) per kWh", q)
            add("Saving: " + "; ".join(parts) + f"; total {tot:,.{dec}f} kWh = {tot / 1000:,.2f} MWh" + (f"; at £{pr.group(1)} per kWh £{tot * float(pr.group(1)):,.2f}" if pr else "") + ".", books[0][0], books[0][1], f"{tot / 1000:.2f}")
    return out + cover_lines
