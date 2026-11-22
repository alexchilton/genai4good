"""Column facts the planner's single-column operations cannot give, for any CSV or workbook table (no model call):

- A key of several columns the question names ('distinct Arrond/Invent/No_empl combinations', 'does the pair INV_TYPE
  and EMP_NO identify one row'): rows, distinct key tuples, keys occurring more than once, rows inside those keys.
  The planner counted one column's distinct values (Distinct Arrond: 1, label 11,009; 458438b2, 74b88ae4, 91aa028e,
  7dd4a2f7 in labelled Test).
- Blank against zero against negative in one named column, when the question asks to keep them apart ('how many DHP
  values are blank, and how many present values are zero or negative'): the planner gave the blank count only
  (4997f6a7: 2,320 blank, 150 zero missing; 73266d38).
Keys are compared as stripped text, so '11' and '11.0' in one column stay what the file holds.
"""
import re

import pandas as pd

import tools

KEY_Q = re.compile(r"\bcombinations?\b|\bpairs?\b|\bidentif(?:y|ies)\b|\bunique\b|\bdistinct\b|\bduplicat|\bkey\b", re.I)
BLANK_Q = re.compile(r"\bblank|\bmissing\b|\bempty\b|\bnull\b", re.I)
NONPOS_Q = re.compile(r"\bzero\b|\bnegative\b|(?:at or )?below zero|<=\s*0|\bnon-?positive\b", re.I)
TABLE_EXT = (".csv", ".xlsx", ".xls", ".ods", ".tsv")
FEED_KEYS = {"stop_id": "stops.txt", "route_id": "routes.txt", "trip_id": "trips.txt", "service_id": "calendar.txt", "agency_id": "agency.txt"}
FEED_WORD = {"stop_id": r"stop", "route_id": r"route", "trip_id": r"trip", "service_id": r"service", "agency_id": r"agenc|operator"}
UNION_Q = re.compile(r"concatenat|combin|together|both (?:feeds|files|operators|packages)|additional|contribut|union|overlap|"
                     r"complete set|in (?:the )?(?:whole|supplied) package|different \w+ ids?", re.I)


def named_columns(question, cols):
    """The table's columns the question spells out (case-insensitive, as a whole word; at least 3 characters), in the
    order the question names them."""
    hits = []
    for c in cols:
        c = str(c)
        if len(c) < 3:
            continue
        m = re.search(r"(?<![\w])" + re.escape(c) + r"(?![\w])", question, re.I)
        if m:
            hits.append((m.start(), c))
    return [c for _, c in sorted(hits)]


def _text(s):
    return s.astype("string").str.strip()


def key_counts(df, cols):
    """{rows, distinct, repeated_keys, rows_in_repeated} for the tuple of cols, compared as stripped text."""
    k = df[cols].apply(_text)
    sizes = k.groupby(cols, dropna=False).size()
    rep = sizes[sizes > 1]
    return {"rows": int(len(df)), "distinct": int(len(sizes)), "repeated_keys": int(len(rep)), "rows_in_repeated": int(rep.sum())}


def sign_counts(s):
    """{blank, present, zero, negative, positive, non_numeric} for one column; blank is trim-aware."""
    t = _text(s)
    blank = t.isna() | (t == "")
    x = pd.to_numeric(t[~blank].str.replace(",", ".", regex=False), errors="coerce")
    return {"blank": int(blank.sum()), "present": int((~blank).sum()), "zero": int((x == 0).sum()),
            "negative": int((x < 0).sum()), "positive": int((x > 0).sum()), "non_numeric": int(x.isna().sum())}


def feed_union(question, sids):
    """Two or more GTFS zips with the same member: per-feed rows and distinct ids, their union and overlap, for the id the
    question names ('My stop count is 2,389 after concatenating ... how many different stop IDs': 2,265, 121f2e2d;
    'how many additional route IDs does B contribute': 11, union 22, 35bf771d). The plan counted one zip only."""
    import zipfile
    zips = [s for s in sids if tools.name(s).lower().endswith(".zip")]
    if len(zips) < 2 or not UNION_Q.search(question):
        return []
    out = []
    for key, member in FEED_KEYS.items():
        if not re.search(r"\b(?:" + FEED_WORD[key] + r")\w*\b", question, re.I) and key not in question:
            continue
        per = []
        for z in zips:
            try:
                m = next((x for x in zipfile.ZipFile(tools.path(z)).namelist() if x.split("/")[-1].lower() == member), None)
                if m is None:
                    break
                ids = _text(tools.zip_table(z, m)[key]).dropna()
                per.append((tools.name(z), len(ids), set(ids)))
            except Exception:
                per = []
                break
        if len(per) < 2:
            continue
        union = set().union(*(x[2] for x in per)); inter = set.intersection(*(x[2] for x in per))
        parts = "; ".join(f"{n} {r:,} rows, {len(i):,} distinct {key}" for n, r, i in per)
        extra = "; ".join(f"only in {n}: {len(i - set().union(*(y[2] for y in per if y[0] != n))):,}" for n, _, i in per)
        out.append((f"{member} across the {len(per)} feeds: {parts}; rows together {sum(r for _, r, _ in per):,}; distinct {key} in all feeds "
                    f"together {len(union):,}; in every feed {len(inter):,}; {extra}.", zips[0], f"{member} in {', '.join(n for n, _, _ in per)}",
                    f"{key} union {len(union)}"))
    return out


def key_facts(question, sids, dec=2):
    out = feed_union(question, sids)
    for s in sids:
        name = tools.name(s)
        if not name.lower().endswith(TABLE_EXT):
            continue
        try:
            df = tools.table(s)
        except Exception:
            continue
        cols = named_columns(question, df.columns)
        listed = len(cols) >= 2 and all(re.search(re.escape(a) + r"\s*(?:/|,|\band\b)\s*(?:the\s+)?" + re.escape(b), question, re.I)
                                        for a, b in zip(cols, cols[1:]))   # 'Arrond/Invent/No_empl', 'INV_TYPE and EMP_NO'
        if listed and KEY_Q.search(question):    # not 'casual ... registered' in a budget question (3bd94b72)
            c = key_counts(df, cols[:4])
            k = "/".join(cols[:4])
            out.append((f"{name}: {c['rows']:,} rows; distinct {k} combinations (compared as text): {c['distinct']:,}; "
                        f"combinations occurring more than once: {c['repeated_keys']:,} ({c['rows_in_repeated']:,} rows); "
                        f"rows beyond one per combination: {c['rows'] - c['distinct']:,}.",
                        s, f"{name}, columns {k}", f"distinct {k}: {c['distinct']}"))
        sents = re.split(r"(?<=[.?!])\s+", question)
        for c0 in [c for c in cols if any(re.search(r"(?<![\w])" + re.escape(c) + r"(?![\w])", x, re.I) and BLANK_Q.search(x)
                                          and NONPOS_Q.search(x) for x in sents)][:2]:   # one sentence: not 'zero during the
            v = sign_counts(df[c0])                                                        # missing hour' (4dbd5921)
            out.append((f"{name} column {c0} over {len(df):,} rows: blank {v['blank']:,}; present {v['present']:,}, of which "
                        f"zero {v['zero']:,}, negative {v['negative']:,}, positive {v['positive']:,}, not a number {v['non_numeric']:,}.",
                        s, f"{name}, column {c0}", f"{c0}: blank {v['blank']}, zero {v['zero']}, negative {v['negative']}"))
    return out


OVERLAP_Q = re.compile(r"\bmatch(?:ed|ing)? by\b|\bare shared\b|\bshared (?:between|by)\b|only (?:on |in )?one (?:side|file)|\bpresent in\b|\bmissing from\b|"
                       r"\bone-to-one\b|appears? in (?:all|both|each)\b|in (?:both|all three|all) (?:files|years|editions)\b", re.I)
UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", re.I)


def _keys(s):
    """A column's values as comparable keys: stripped lower-case text; a GUID inside a longer id ('FR:39173:LMO:<guid>:LOC')
    stands for the id when 9 in 10 values hold one."""
    t = s.dropna().astype(str).str.strip().str.lower()
    t = t[t != ""]
    g = t.str.extract("(" + UUID.pattern + ")", flags=re.I)[0]
    if len(t) and g.notna().mean() >= 0.9:
        t = g.dropna().str.lower()
    return t.str.replace(r"\.0$", "", regex=True)


def key_overlap(question, sids, cap=60):
    """Two (or three) tables of the question compared on the id-like column pair that shares the most values: shared keys,
    keys only in each, keys in every table, and whether the key of each row the question names is in the other table.
    The planner looked up one record per file and the writer wrote '0 shared' (11d58094), 'both codes included' from the
    coverage table without opening the consolidated file (d9a580f4), 'cannot determine' for buildings across three years
    (be4f604e): three cases, Fable review 2026-11-22b fix 7."""
    if not OVERLAP_Q.search(question):
        return []
    import ops
    tabs = [t for t in ops.case_tables(sids, question=question) if len(t.df) >= 2][:4]
    if len(tabs) < 2:
        return []
    ql = question.lower()
    K, named, idlike = [], [], []
    for t in tabs:
        cols, nm, ids = {}, set(), set()
        for c in list(t.df.columns)[:cap]:
            if t.df[c].dtype.kind == "f" or c == "row_label":      # a measure ('Total m²') is not a key
                continue
            k = _keys(t.df[c])
            if len(k) < 2 or k.nunique() < 3 or k.str.len().median() < 2 or k.str.fullmatch(r"-?\d+\.\d+").mean() > 0.5:
                continue
            cols[c] = set(k)
            if k.nunique() >= 0.9 * len(k):
                ids.add(c)                                # id-like: nearly one value per row
            words = [w for w in re.findall(r"[a-zà-ÿ]{3,}", str(c).lower()) if w not in ("the", "and", "nom", "name")]
            if any(re.search(r"\b" + re.escape(w), ql) for w in words) or (re.search(r"\bguids?\b|\buuids?\b", ql) and _keys(t.df[c]).str.fullmatch(UUID.pattern).mean() > 0.9):
                nm.add(c)                                 # the question names the column, or asks for GUIDs and it holds them
        K.append(cols); named.append(nm); idlike.append(ids)
    out, chosen = [], []
    for i in range(len(tabs)):
        for j in range(i + 1, len(tabs)):
            if tabs[i].sid == tabs[j].sid:             # two element types of one XML are not two editions
                continue
            best = max(((len(a & b) / len(a | b) + (ca in named[i]) + (cb in named[j]), len(a & b), ca, cb)   # Jaccard: a 245,205-value
                        for ca, a in K[i].items() for cb, b in K[j].items()
                        if len(a & b) >= 3 and (ca in idlike[i] or cb in idlike[j])), default=None)   # a species name is no key (d649ef35)   # tree id holds every borough number
            if not best:
                continue
            _, n, ca, cb = best; a, b = K[i][ca], K[j][cb]; ti, tj = tabs[i], tabs[j]
            li, lj = f"{tools.name(ti.sid)} {ti.where}".strip(), f"{tools.name(tj.sid)} {tj.where}".strip()
            out.append((f"Keys compared as text, {li} column {ca} against {lj} column {cb}: {len(a):,} distinct in the first, {len(b):,} in the second; "
                        f"shared {n:,}; only in the first {len(a - b):,}; only in the second {len(b - a):,}.",
                        ti.sid, f"{li} / {lj}", f"{ca}~{cb}: shared {n}, only first {len(a - b)}, only second {len(b - a)}"))
            chosen.append(ca)
            for c in ti.df.columns[:cap]:                 # rows the question names by a value (a borough name)
                vals = ti.df[c].dropna().astype(str).str.strip()
                hits = [v for v in vals.unique()[:5000] if len(v) >= 4 and re.search(r"(?<![\w-])" + re.escape(v) + r"(?![\w-])", question, re.I)]
                for v in hits[:4]:
                    key = _keys(ti.df.loc[vals[vals == v].index, ca]).tolist()
                    if key:
                        cnt = int((_keys(tj.df[cb]) == key[0]).sum())
                        held = f"{lj} column {cb} {'holds it in ' + format(cnt, ',') + ' rows' if cnt else 'does not hold it'}"
                        out.append((f"{v} ({li} column {ca}): {held}." if c == ca else f"{v} ({li} column {c}) has {ca} {key[0]}; {held}.",
                                    ti.sid, f"{li} / {lj}", f"{v}: {ca} {key[0]} in second {cnt}"))
    if len(tabs) >= 3:                                  # one column name shared by every table: keys in all of them
        common = set(K[0]).intersection(*K[1:])
        for c in [c for c in chosen[:1] if c in common]:   # the pairwise key, when every table has that column
            sets = [K[t][c] for t in range(len(tabs))]
            out.append((f"Column {c} in all {len(tabs)} tables: distinct per table " + ", ".join(f"{tools.name(t.sid)} {len(s):,}" for t, s in zip(tabs, sets))
                        + f"; in every table {len(set.intersection(*sets)):,}.", tabs[0].sid, "all tables", f"{c} in all {len(set.intersection(*sets))}"))
    return out[:8]
