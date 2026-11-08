"""A stated budget against the records the question names: their costs from a cited table, the sum, and how far it is
under or over (3c58d4ae: 'Hypothetical budget: 23,000 units' in the Context, AuditCosts.csv, 'North quay and Eastern
blocks'; the planner looked up neither cost).
"""
import re

import pandas as pd

import tools
from common import words

BUDGET = re.compile(r"budget(?:\s+of|\s+is|:)?\s*[€$£]?\s*(\d[\d,]*(?:\.\d+)?)|[€$£]\s?(\d[\d,]*(?:\.\d+)?)\s*budget", re.I)
COST = re.compile(r"cost|price|fee|charge|amount", re.I)


def _words(s):
    return words(s, chars="a-zà-ÿ")


def budget_facts(question, context, sids, dec=2):
    """-> [(fact line, sid, locator, quote, verdict)]; verdict "Yes"/"No" when the question asks whether it fits."""
    m = BUDGET.search(question) or BUDGET.search(context)
    if not m:
        return []
    budget = float((m.group(1) or m.group(2)).replace(",", ""))
    q = _words(question)
    out = []
    for sid in sids:
        if not tools.name(sid).lower().endswith((".csv", ".xlsx", ".xls")):
            continue
        try:
            d = tools.table(sid)
        except Exception:
            continue
        costs = [c for c in d.columns if COST.search(str(c)) and pd.api.types.is_numeric_dtype(d[c])]
        names = [c for c in d.columns if not pd.api.types.is_numeric_dtype(d[c]) and d[c].nunique() == len(d)]
        if not costs or not names:
            continue
        for nc in names:
            ws = [_words(x) for x in d[nc]]
            common = {w for w in set().union(*ws) if sum(w in x for x in ws) > len(ws) / 2}   # 'study' is in every name
            hit = [i for i, x in enumerate(ws) if (x - common) and (x - common) <= q]
            if len(hit) < 2:
                continue
            c = costs[0]
            rows = d.iloc[hit]
            tot = float(rows[c].sum())
            gap = budget - tot
            parts = "; ".join(f"{r[nc]} {r[c]:,.{dec}f}" for _, r in rows.iterrows())
            fits = tot <= budget
            ask = re.search(r"\bfit|within|afford|cover|enough|under or over|exceed", question, re.I)
            out.append((f"{c} of the named records ({tools.name(sid)}): {parts}; together {tot:,.{dec}f} against the budget of "
                        f"{budget:,.{dec}f}: {'under' if fits else 'over'} by {abs(gap):,.{dec}f}" + (" (it fits)." if fits else " (it does not fit)."),
                        sid, f"{tools.name(sid)}, {c}", f"{tot:.{dec}f}", ("Yes" if fits else "No") if ask else ""))
            break
    return out
