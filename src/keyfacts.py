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
