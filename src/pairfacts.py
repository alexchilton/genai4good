"""Complete coordinate (or any two-column) pairs in a delimited file: rows where both named columns are nonblank.
"Give the number of rows with complete Latitude/Longitude pairs and with complete Coord_X/Coord_Y pairs" was answered
0 and 0 for Outremont (c937a180: 0 and 7,679), and "Are projected coordinates still available?" was led "No."."""
import re

import pandas as pd

import tools

PAIR = re.compile(r"\b([A-Za-z][\w ]{0,20}?)\s*/\s*([A-Za-z][\w ]{0,20}?)\s+pairs?\b")


def _blank(s):
    return s.isna() | (s.astype("string").str.strip() == "")


def pair_facts(question, sids, dec=2):
    """-> [(fact line, sid, locator, quote[, verdict])]"""
    asks = PAIR.findall(question)
    if not asks or not re.search(r"\bcomplete\b|\bboth\b", question, re.I):
        return []
    out = []
    parts = []                                   # one line for all pairs: two similar lines got the 7,679 copied to both (c937a180)
    for sid in sids:
        if not tools.name(sid).lower().endswith((".csv", ".txt", ".tsv")):
            continue
        try:
            d = tools.table(sid)
        except Exception:
            continue
        cols = {c.lower(): c for c in d.columns}
        found = []
        for a, b in asks:
            a, b = a.strip().split()[-1], b.strip().split()[0]   # "complete Latitude/Longitude pairs", "with complete Coord_X/Coord_Y"
            ca, cb = cols.get(a.lower()), cols.get(b.lower())
            if ca is None or cb is None:
                continue
            ba, bb = _blank(d[ca]), _blank(d[cb])
            n = int((~ba & ~bb).sum())
            found.append(n)
            ex = d.loc[~ba & ~bb, [ca, cb]].head(1)
            if n == 0:
                parts.append(f"complete {ca}/{cb} pairs: 0 (NONE; {ca} is blank in {int(ba.sum()):,} rows, {cb} in {int(bb.sum()):,})")
            else:
                parts.append(f"complete {ca}/{cb} pairs: {n:,} of {len(d):,} rows" + (f" (first: {ex.iloc[0, 0]}, {ex.iloc[0, 1]})" if len(ex) else ""))
        if parts:
            v = ""
            if len(found) >= 2 and re.search(r"\b(?:are|is) (?:the )?(?:projected |planar |other |those )?(?:coordinates?|positions?|locations?) (?:still )?available\b", question, re.I):
                v = "Yes" if found[-1] > 0 else "No"   # the second pair is asked about as the alternative to the first
            out.append((f"{tools.name(sid)} ({len(d):,} rows): " + "; ".join(parts) + ".", sid, tools.name(sid), found[-1] if found else "") + ((v,) if v else ()))
            parts = []
    return out
