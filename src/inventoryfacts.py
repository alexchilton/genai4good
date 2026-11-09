"""Categorical inventory exports with an analysis note that defines the rules (DCC.json, DLR.json, Analysis.md,
InspectionCosts.csv): the note's named screen ('selects Condition exactly "..."' / 'Height in "...", "..." or "..."' /
'excludes Species exactly "..."') and its band-to-number mapping, category counts against both denominators, null
versus trim-blank text, distinct labels, duplicate IDs, case-only street normalisation and its spelling split, the
screen ranked by street, the best two-street choice under a cost cap, prefix groups, Act_height summaries per site,
zero values, exclusion screens (39 Test rows; the planner looked up 'ID is 550' for the 550-credit cap).
"""
import itertools
import json
import re

import pandas as pd

import tools


def _records(sid):
    d = json.loads(tools.path(sid).read_text())
    if isinstance(d, dict):
        d = next((v for v in d.values() if isinstance(v, list)), [])
    return pd.DataFrame(d)


def _blank(s):
    return s.isna() | (s.astype("string").str.strip() == "")


def _rule(note):
    """The note's named screen -> (name, [(column, values, include)])."""
    m = re.search(r"The ([\w\- ]+?) (?:screening )?rule selects (.+?)\.\s", note)
    if not m:
        return None
    conds = []
    for part in re.split(r",\s*(?=[A-Z][\w]* (?:exactly|in)\b)|,? and (?=excludes)", m.group(2)):
        inc = not part.strip().startswith("excludes")
        cm = re.search(r"([A-Z][\w]*) (?:exactly|in) (.+)", part)
        if cm:
            vals = re.findall(r'"([^"]+)"', cm.group(2))
            if vals:
                conds.append((cm.group(1), vals, inc))
    return (m.group(1).strip(), conds) if conds else None


def _bands(note):
    m = re.search(r"use ([\d, ]+?) metres for the \w+ \w+ bands ((?:\"[^\"]+\",? ?(?:and )?)+)", note)
    if not m:
        return {}
    nums = [float(x) for x in re.findall(r"\d+", m.group(1))]
    labs = re.findall(r'"([^"]+)"', m.group(2))
    return dict(zip(labs, nums)) if len(nums) == len(labs) else {}


def _value(q, s):
    """Category values the question names by their leading word(s): 'Poor' -> 'Poor (Low Vitality/Extensive Defects)'."""
    out = []
    u = s.dropna().astype(str).unique()
    if len(u) > 60:                                  # free-text columns: only a label quoted in full
        ql = q.lower()
        return [v for v in u if len(v) >= 8 and v.lower() in ql]
    for v in u:
        v = str(v)
        head = re.split(r"\s*\(", v)[0].strip()
        if len(head) >= 3 and re.search(rf"(?<![\w-]){re.escape(head)}(?![\w-])", q, re.I):
            out.append(v)
    heads = {v: re.split(r"\s*\(", v)[0].strip().lower() for v in out}
    return [v for v in out if not any(heads[v] != h and heads[v] in h for h in heads.values())]   # 'Mature' inside 'Over Mature'


def inventory_facts(question, context, sids, dec=2):
    """-> [(fact line, sid, locator, quote)]"""
    note = next((tools.path(s).read_text(errors="ignore") for s in sids if tools.name(s).lower() == "analysis.md"), "")
    tabs = []
    for s in sids:
        n = tools.name(s)
        if n.lower().endswith(".json") and "metadata" not in n.lower():
            try:
                d = _records(s)
            except Exception:
                continue
            if len(d) >= 500 and d.shape[1] >= 5:
                tabs.append((s, n, d))
    if not tabs or not note:
        return []
    q = question
    out = []
    add = lambda line, sid, loc, quote, v="": out.append((line, sid, loc, str(quote)[:120]) + ((v,) if v else ()))
    rule = _rule(note)
    bands = _bands(note)
    costs = next((pd.read_csv(tools.path(s)) for s in sids if tools.name(s).lower().endswith(".csv")), None)
    for sid, fn, d in tabs:
        tag = fn.split(".")[0]
        if len(tabs) > 1 and tag not in q:
            continue
        qd = q.split(tag, 1)[1] if len(tabs) > 1 and tag in q else q
        cols = [c for c in d.columns if c not in ("_id",)]
        named = sorted([c for c in cols if re.search(rf"\b{re.escape(c)}\b", q)], key=lambda c: re.search(rf"\b{re.escape(c)}\b", q).start())
        street = next((c for c in cols if c.lower() == "street"), None)
        # the note's screen
        mask = None
        if rule and all(c in d for c, _, _ in rule[1]):
            mask = pd.Series(True, index=d.index)
            for c, vals, inc in rule[1]:
                mask &= d[c].isin(vals) if inc else ~d[c].isin(vals)
        if mask is not None and re.search(re.escape(rule[0].split()[0]), q, re.I):
            s = d[mask]
            line = f"{fn} {rule[0]} screen (" + "; ".join(f"{c} {'in' if inc else 'not'} {', '.join(v)}" for c, v, inc in rule[1]) + f"): {len(s):,} records"
            if street:
                line += f"; with nonblank {street} {int((~_blank(s[street])).sum()):,}"
                norm = s[street].astype("string").str.strip().str.upper()
                top = norm.value_counts().head(5)
                line += "; by street (case-insensitive): " + ", ".join(f"{k} {v}" for k, v in top.items())
                alln = d[street].astype("string").str.strip().str.upper().value_counts()
                line += f"; largest overall inventory street {alln.index[0]} ({alln.iloc[0]:,} records, {int(norm.eq(alln.index[0]).sum())} in the screen)"
            add(line + ".", sid, f"{fn}, {rule[0]} screen", len(s))
            if costs is not None and re.search(r"credits|cost", q, re.I):
                sc = next((c for c in costs.columns if re.search(r"street|name", c, re.I)), costs.columns[0])
                cc = next(c for c in costs.columns if c != sc)
                cap = re.search(r"within ([\d,]+) credits|([\d,]+)-credit", q)
                C = float((cap.group(1) or cap.group(2)).replace(",", "")) if cap else float("inf")
                cnt = s[street].astype("string").str.strip().str.lower().value_counts()
                opts = [(cnt.get(str(a).lower(), 0) + cnt.get(str(b).lower(), 0), ca + cb, a, b)
                        for (a, ca), (b, cb) in itertools.combinations(zip(costs[sc], costs[cc]), 2) if ca + cb <= C]
                if opts:
                    best = max(opts, key=lambda o: (o[0], -o[1]))
                    add(f"Two streets from {', '.join(map(str, costs[sc]))} within {C:,.0f} credits: best {best[2]} + {best[3]}, cost {best[1]:,.0f}, covering {best[0]} screened records; "
                        "per street: " + ", ".join(f"{a} {cnt.get(str(a).lower(), 0)} ({c_})" for a, c_ in zip(costs[sc], costs[cc])) + ".", sid, f"InspectionCosts.csv, {sc}", best[0])
        for c in cols:
            vals = _value(qd, d[c]) if not pd.api.types.is_numeric_dtype(d[c]) else []
            if d[c].nunique() > 60:
                vals = [v for v in vals if v.lower() in q.lower()]          # long label lists: only a label quoted in full
            if not vals or c in ("ID",):
                continue
            nn = int(d[c].notna().sum())
            add(f"{fn} {c}: " + "; ".join(f"'{v}' {int((d[c] == v).sum()):,} records ({100 * (d[c] == v).sum() / len(d):.{dec}f}% of all {len(d):,}; {100 * (d[c] == v).sum() / nn:.{dec}f}% of the {nn:,} with a recorded {c})" for v in vals) + ".",
                sid, f"{fn}, {c}", vals[0])
            if mask is not None and re.search(r"no height|unknown height", q, re.I):
                hc = next((cc for cc, _, inc in rule[1] if inc and cc != c), None)
                if hc:
                    add(f"{fn}: {' or '.join(vals)} records with no {hc}: {int((d[c].isin(vals) & d[hc].isna()).sum()):,}.", sid, f"{fn}, {hc}", "")
            others = [o for o in cols if o != c and o in named]
            for o in others:
                ov = _value(qd, d[o])
                for v in vals:
                    sub = d[d[c] == v]
                    if ov:
                        add(f"{fn}: records with {c} '{v}' and {o} " + ", ".join(f"'{x}' {int((sub[o] == x).sum())}" for x in ov) + ".", sid, f"{fn}, {c} and {o}", "")
        hits = [(c, v) for c in cols if not pd.api.types.is_numeric_dtype(d[c]) and c != "ID" for v in _value(qd, d[c]) if d[c].nunique() <= 60 or v.lower() in q.lower()]
        for (c1, v1), (c2, v2) in itertools.combinations(hits, 2):
            if c1 != c2:
                add(f"{fn}: records with {c1} '{v1}' and {c2} '{v2}': {int(((d[c1] == v1) & (d[c2] == v2)).sum()):,}.", sid, f"{fn}, {c1} and {c2}", "")
        for c in named:
            if re.search(r"\bnull|no \w+ value|have no|missing|blank|nonblank|no label", q, re.I):
                n0 = int(d[c].isna().sum()); nb = int(_blank(d[c]).sum())
                add(f"{fn} {c}: JSON null {n0:,} ({100 * n0 / len(d):.{dec}f}%); blank after trimming spaces {nb:,} ({100 * nb / len(d):.{dec}f}%); nonblank {len(d) - nb:,} "
                    f"({100 * (len(d) - nb) / len(d):.{dec}f}%) of {len(d):,}.", sid, f"{fn}, {c}", nb,
                    ("Yes" if nb > n0 else "No") if re.search(r"\bcan an? trim\w*[- ]aware check find", q, re.I) else "")
                # "Can a trim-aware check find missing Site_name text even though SQL reports no nulls?" (7357a6a2 was led "No.")
            if re.search(r"distinct", q, re.I):
                add(f"{fn} {c}: {d[c].dropna().nunique():,} distinct non-null values; {int(d[c].isna().sum()):,} rows null.", sid, f"{fn}, {c}", d[c].dropna().nunique())
        if len(named) == 2 and re.search(r"blank .* nonblank|both fields|missing together", q, re.I):
            a, b = named
            ba, bb = _blank(d[a]), _blank(d[b])
            add(f"{fn}: blank {a} {int(ba.sum()):,}; of those, nonblank {b} {int((ba & ~bb).sum()):,} and blank {b} {int((ba & bb).sum()):,}.", sid, f"{fn}, {a} and {b}", int((ba & ~bb).sum()),
                ("Yes" if (ba & ~bb).any() else "No") if re.search(r"\bare there any\b", q, re.I) else "")   # 5b0c8179: 32 exist, led "No."
        if "ID" in d and re.search(r"distinct ID|ID values|deduplicat|0\.00E\+00|exact string", q, re.I):
            vc = d["ID"].astype("string").value_counts()
            line = f"{fn} ID: {len(d):,} rows, {d['ID'].nunique():,} distinct values, {int((vc > 1).sum())} values occur more than once; an ID-only deduplication discards {len(d) - d['ID'].nunique():,} rows"
            for lit in re.findall(r"\b(\d\.\d+E[+\-]\d+)\b", q):
                line += f"; rows with exactly '{lit}': {int((d['ID'].astype('string') == lit).sum())}"
            add(line + ".", sid, f"{fn}, ID", d["ID"].nunique())
        if street and re.search(r"street label|normalis|letter case|spelling", q, re.I):
            norm = d[street].astype("string").str.strip().str.upper()
            top = norm.value_counts()
            line = f"{fn} {street} after case-and-space normalisation: most records {top.index[0]} {top.iloc[0]:,}"
            for nm in re.findall(r"\b([A-Z][A-Za-z]+(?: [A-Z][A-Za-z]+)+)\b", q):
                k = nm.upper()
                if k in top.index:
                    sp = d.loc[norm == k, street].value_counts()
                    line += f"; {k}: {top[k]:,} in all, by spelling " + ", ".join(f"'{s_}' {v:,}" for s_, v in sp.items())
            add(line + ".", sid, f"{fn}, {street}", top.iloc[0])
        hb = next((c for c in cols if set(bands) & set(d[c].dropna().unique())), None) if bands else None
        if hb and re.search(r"lower edge|lower-edge|height band", q, re.I):
            v = d[hb].map(bands).dropna()
            add(f"{fn} {hb} lower edges (" + ", ".join(f"{k} {g:g}" for k, g in bands.items()) + f"): {len(v):,} records with a band, mean lower edge {v.mean():.{dec}f} m; "
                f"{int(d[hb].isna().sum()):,} without a band; the top band 'Over 25m' has no upper edge.", sid, f"{fn}, {hb}", f"{v.mean():.{dec}f}")
        sp = re.search(r"(\d+)\s*[–-]\s*(\d+)\s*m Spread band", q)
        if sp and "Spread" in d:
            a, b = float(sp.group(1)), float(sp.group(2))
            lab = next((v for v in d["Spread"].dropna().unique() if re.match(rf"{int(a)}-{int(b)}m", str(v))), None)
            if lab:
                import math
                add(f"{fn} Spread '{lab}': {int((d['Spread'] == lab).sum()):,} records; a circle of diameter {a:g}-{b:g} m has area {math.pi * a * a / 4:.{dec}f} to {math.pi * b * b / 4:.{dec}f} m².", sid, f"{fn}, Spread", lab)
        pre = re.search(r"starts with (\w+) followed by a space", q)
        if pre:
            c = next((c for c in cols if c.lower() in ("species", "common_nam")), None)
            if c:
                g = d[d[c].astype("string").str.startswith(pre.group(1) + " ", na=False)]
                poor = next((v for v in d.get("Condition", pd.Series(dtype=str)).dropna().unique() if str(v).startswith("Poor")), None)
                line = f"{fn} {c} starting '{pre.group(1)} ': {len(g):,} records"
                if poor:
                    k = int((g["Condition"] == poor).sum()); line += f"; Poor {k} ({100 * k / len(g):.{dec}f}% of the group)"
                add(line + ".", sid, f"{fn}, {c}", len(g))
        # numeric summaries per site (DLR Act_height)
        numc = [c for c in named if pd.api.types.is_numeric_dtype(d[c]) and not d[c].is_unique and c not in ("FID",)]
        sites = []
        for c in cols:
            if not pd.api.types.is_numeric_dtype(d[c]):
                for v in d[c].dropna().astype(str).unique():
                    if len(v) > 5 and v in q:
                        sites.append((c, v))
        for c in numc:
            if re.search(r"maximum|odd|attain", q, re.I):
                mx = d[c].max(); at = d[d[c] == mx]
                add(f"{fn} {c}: maximum {mx:g} at {len(at)} record(s): " + "; ".join(", ".join(f"{k} {r[k]}" for k in cols[:8]) for _, r in at.head(4).iterrows()) + ".", sid, f"{fn}, {c}", mx)
            for sc_, sv in sites or [(None, None)]:
                sub = d if sc_ is None else d[d[sc_] == sv]
                if sc_ is None and (not re.search(r"\bzero|=0|> ?0|positive", q, re.I) or re.search(r"Tree_code \d+|[Rr]ecord \d+", q)):
                    continue
                pos = sub[c][sub[c] > 0]
                add(f"{fn}{'' if sc_ is None else f' {sc_} = {sv}'}: {len(sub):,} records; raw mean {c} {sub[c].mean():.{dec}f}; strictly positive {len(pos):,} "
                    f"(mean {pos.mean():.{dec}f}); zero {int((sub[c] == 0).sum()):,}" + (f", of which not Stump {int(((sub[c] == 0) & (sub['Common_nam'] != 'Stump')).sum()):,}" if "Common_nam" in sub else "") + ".", sid, f"{fn}, {c}", f"{sub[c].mean():.{dec}f}")
        if len(numc) >= 2 and re.search(r">\s*0", q):
            keeps = {int((d[c] > 0).sum()) for c in numc}
            add(f"{fn}: " + "; ".join(f"{c} > 0 keeps {int((d[c] > 0).sum()):,}" for c in numc) + f" of {len(d):,}.", sid, fn, "",
                ("Yes" if len(keeps) > 1 else "No") if len(numc) == 2 and re.search(r"\b(?:retain|keep)s? different numbers\b", q, re.I) else "")   # d52e8a63
        code = re.search(r"\b(Height|Age|Spread|Trunk) code (\d+)", q)
        if code and code.group(1) in d and pd.api.types.is_numeric_dtype(d[code.group(1)]):
            c, v = code.group(1), int(code.group(2))
            sub = d[d[c] == v]
            line = f"{fn} {c} code {v}: {len(sub):,} records"
            if "Act_height" in d and c != "Act_height":
                line += f"; Act_height min {sub['Act_height'].min():g}, max {sub['Act_height'].max():g}, mean {sub['Act_height'].mean():.{dec}f}"
            add(line + ".", sid, f"{fn}, {c}", len(sub))
        ex = re.findall(r'"([^"]+)"', re.search(r"exclusion screen removes only ([^.]+)\.", note).group(1)) if re.search(r"exclusion screen removes only", note) else []
        if ex and "Common_nam" in d and re.search(r"remove exactly|exclud", q, re.I):
            add(f"{fn} Common_nam exclusion: " + ", ".join(f"'{v}' {int((d['Common_nam'] == v).sum()):,}" for v in ex) + f"; left {int((~d['Common_nam'].isin(ex)).sum()):,} of {len(d):,}.", sid, f"{fn}, Common_nam", "")
        rec = re.search(r"Tree_code (\d+)|[Rr]ecord (\d+)", q)
        if rec and "Tree_code" in d:
            v = int(rec.group(1) or rec.group(2)); r = d[d["Tree_code"] == v]
            if len(r):
                add(f"{fn} Tree_code {v}: " + ", ".join(f"{k} {r.iloc[0][k]}" for k in cols) + ".", sid, f"{fn}, Tree_code {v}", v)
    # across both exports
    if len(tabs) >= 2:
        if re.search(r"distinct non-null labels", q, re.I):
            add("Distinct non-null labels: " + "; ".join(f"{n} {c} {d[c].dropna().nunique():,}" for _, n, d in tabs for c in d.columns if c in ("Species", "Common_nam")) + ".", tabs[0][0], "both exports", "")
        if re.search(r"Age code 0", q):
            parts = []
            for _, n, d in tabs:
                if "Age" in d:
                    if pd.api.types.is_numeric_dtype(d["Age"]) and "DLR" in q.split("Age code")[0][-80:] + n:
                        parts.append(f"{n} Age code 0: {int((d['Age'] == 0).sum()):,}")
                    else:
                        v = next((x for x in d["Age"].dropna().unique() if str(x).startswith("Newly Planted")), None)
                        if v:
                            parts.append(f"{n} Age '{v}': {int((d['Age'] == v).sum()):,}")
            add("; ".join(parts) + ".", tabs[0][0], "Age", "")
    return out
