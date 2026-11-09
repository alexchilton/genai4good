"""X15 code resolver: coded fields (police_force = 1 -> 'Metropolitan Police', vehicle_type = 11 -> 'Bus or coach') are
the commonest silent error on tabular packs: the model guesses a code or filters the wrong column and gets 0 rows.
Code finds code-list tables anywhere in the pack (workbook sheets or small CSVs whose header has a code/value column
and a label/description column, optionally field/variable and table columns) and maps phrases of the question to
(table, field, code) with the exact locator. Generic; nothing here knows a particular pack."""
from __future__ import annotations

import os
import re
from functools import lru_cache

from g4g import kit as _kit

_CODE = re.compile(r"^(code|codes|code/format|value|values|id|key|category code)$|\bcode\b", re.I)
_LABEL = re.compile(r"label|description|meaning|name|definition|text", re.I)
_FIELD = re.compile(r"field|variable|column|attribute", re.I)
_TABLE = re.compile(r"^(table|file|dataset|entity|sheet)$", re.I)


_COMMON = set("""the one two three four five six seven eight nine ten not all any other unknown none yes data total
police road roads area city town county district council local national north south east west central new old
first second third last day time year month week number type other""".split())


def _norm(s) -> str:
    s = str(s).lower()
    s = re.sub(r"[^a-z0-9à-ÿ]+", " ", s)
    return " ".join(s.split())


def _tables_from_rows(rows, where):
    """rows: list of lists (first ~8 rows searched for a header). Yields (table, field, code, label, locator)."""
    for h in range(min(8, len(rows))):
        hdr = [str(c or "").strip() for c in rows[h]]
        ci = next((i for i, c in enumerate(hdr) if c and _CODE.search(c) and not _LABEL.search(c)), None)
        li = next((i for i, c in enumerate(hdr) if c and _LABEL.search(c) and i != ci and not _FIELD.search(c)), None)
        if ci is None or li is None:
            continue
        fi = next((i for i, c in enumerate(hdr) if c and _FIELD.search(c) and i not in (ci, li)), None)
        ti = next((i for i, c in enumerate(hdr) if c and _TABLE.search(c) and i not in (ci, li, fi)), None)
        last_field = last_table = None
        for k, r in enumerate(rows[h + 1:], start=h + 2):
            get = lambda i: (r[i] if i is not None and i < len(r) else None)
            fld, tab = get(fi), get(ti)
            last_field = fld if fld not in (None, "") else last_field
            last_table = tab if tab not in (None, "") else last_table
            code, lab = get(ci), get(li)
            if code in (None, "") or lab in (None, "") or len(str(lab)) > 120:
                continue
            yield (last_table, last_field, code, str(lab).strip(), f"{where}, row {k}")
        return


@lru_cache(maxsize=1)
def code_index():
    idx = []
    for sid, p in _kit.FILES.items():
        n = _kit.NAMES.get(sid, os.path.basename(p)); ext = n.rsplit(".", 1)[-1].lower()
        try:
            size = os.path.getsize(p)
            if ext in ("xlsx", "xlsm", "ods") and size < 40e6:
                from g4g.tables import read_workbook
                wb = read_workbook(p)
                for sh in wb.sheets:
                    g = wb.grid(sh)
                    if not g:
                        continue
                    R = max(r for r, _ in g); C = max(c for _, c in g)
                    if R > 20000 or C > 30:
                        continue
                    rows = [[(g[(r, c)].value if (r, c) in g else None) for c in range(1, C + 1)] for r in range(1, R + 1)]
                    idx += [(sid, *t) for t in _tables_from_rows(rows, f"{n}, sheet {sh}")]
            elif ext in ("csv", "tsv") and size < 5e6:
                import csv
                d = _kit.csv_dialect(sid)
                with open(p, encoding=d["encoding"], errors="replace", newline="") as fh:
                    rows = list(csv.reader(fh, delimiter=d["sep"]))[:20000]
                idx += [(sid, *t) for t in _tables_from_rows(rows, f"{n}, record")]
        except Exception:
            continue
    return idx


def resolve(question: str, limit: int = 12) -> list:
    """Print code-list entries whose label matches a phrase of the question (exact label, or a >= 2-word phrase that
    starts the label). One line per match: 'phrase' -> table.field = code ('label'; locator)."""
    idx = code_index()
    if not idx:
        print("no code list found in the pack")
        return []
    qn = " " + _norm(question) + " "
    toks = qn.split()
    grams = {" ".join(toks[i:i + k]) for k in (1, 2, 3, 4, 5) for i in range(len(toks) - k + 1)}
    hits = []
    for sid, tab, fld, code, lab, loc in idx:
        ln = _norm(lab)
        if not ln or len(ln) < 3:
            continue
        exact = ln in grams and (len(ln.split()) >= 2 or len(ln) >= 5)
        prefix = (not exact) and any(len(g.split()) >= 2 and len(g) >= 8 and (ln.startswith(g + " ") or ln == g)
                                     for g in grams)
        first = ln.split()[0]
        word = False and first      # single-word prefix matches were net noise on the STATS19 code list (7 Nov)
        if exact or prefix or word:
            hits.append((0 if exact else (1 if prefix else 2), -len(ln), sid, tab, fld, code, lab, loc))
    hits.sort(key=lambda x: (x[0], x[1]))
    strong = " ".join(_norm(h[6]) for h in hits if h[0] < 2)
    hits = [h for h in hits if h[0] < 2 or _norm(h[6]).split()[0] not in strong.split()]
    n_word = 0
    out, seen = [], set()
    for cat, _, sid, tab, fld, code, lab, loc in hits:
        key = (tab, fld, str(code))
        if key in seen or (cat == 2 and n_word >= 4):
            continue
        n_word += cat == 2
        seen.add(key)
        name = ".".join(str(x) for x in (tab, fld) if x not in (None, ""))
        code_s = int(code) if isinstance(code, float) and code.is_integer() else code
        print(f"{lab!r} -> {name or '(field?)'} = {code_s!r}  [{sid} | {loc}]")
        out.append((name, code_s, lab, sid, loc))
        if len(out) >= limit:
            break
    if not out:
        print("no code-list label matches a phrase of the question")
    return out
