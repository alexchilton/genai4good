"""The fact list the model writes the answer from: one numbered line per fact, each naming its entity, its measure,
its periods and its numbers at the Context's decimals, with the displayed or stored values the Context asks for, and
one line per winner Python decided. No file locators, no where-clauses (Fable review 2026-11-07, R1 and R3).
"""
import json
import re

import compose
from common import words as _words

DISPLAYED = re.compile(r"visibly formatted|as displayed|displayed values|as shown|as formatted|visible values", re.I)
COMPARE = re.compile(r"\b(closer|closest|largest|biggest|highest|lowest|smallest|fastest|slowest|most|least|which|compare|than)\b", re.I)
CLOSER = re.compile(r"\bclos(er|est)\b", re.I)
ARGMAX = re.compile(r"\b(largest|biggest|highest|fastest|most|lowest|smallest|slowest|least|larger|bigger|higher|faster|lower|smaller|slower)\b", re.I)   # "which town had the larger rise" (syn17)
FIELD = {"_area_ha": "area in hectares", "_area_m2": "area in square metres", "_length_m": "length in metres"}
MONTHS = "January February March April May June July August September October November December".split()


def fmt(x, dec):
    return compose.fmt(x, dec)


def signed(x, dec):
    return compose.signed(x, dec)


def human_dates(s):
    """'2018-04-20' -> '2018-04-20 (20 April 2018)' so the writer copies the long form instead of inventing it."""
    return re.sub(r"\b(\d{4})-(\d{2})-(\d{2})\b", lambda m: f"{m.group(0)} ({int(m.group(3))} {MONTHS[int(m.group(2)) - 1]} {m.group(1)})"
                  if 1 <= int(m.group(2)) <= 12 else m.group(0), s)


def _cond(cond):
    cond = (cond or "").strip()
    if cond in ("", "all rows"):
        return ""
    return " where " + re.sub(r"'([^']*)'", r"\1", cond.replace(" = ", " is ")).replace("row_label is ", "")


def _file(r):
    f = (r.get("file") or "").split(",")[0]
    return f" (file {f})" if f else ""


def result_line(r, dec):
    """One operation's result in words: what was computed, on which rows, the number."""
    op, fld, w, v = r.get("op"), FIELD.get(r.get("field"), r.get("field")), _cond(r.get("cond")), r.get("value")
    if v is None:
        a = r.get("also") or {}
        return f"Records{w}: {fmt(a['records'], dec)}{_file(r)}." if "records" in a else ""
    if op == "count":
        return f"Records{w}: {fmt(v, dec)}{_file(r)}."
    if op == "share":
        if v["matching_rows"] == 1 and v["table_rows"] <= 10:   # one named record of 2 is a lookup, not a share: the 3B
            return ""                                          # wrote "covers 50.0% of the boundary" (Test 02b49f14)
        if not w and v["matching_rows"] == v["table_rows"] and "nonblank_rows" not in v:   # unfiltered share over all rows is always 100%
            return ""                                          # and drowns real shares at F1/F2 (371cf691), but keep nonblank_rows (dev07)
        nb = (f"; {fmt(v['percent_of_nonblank'], dec)}% of the {fmt(v['nonblank_rows'], dec)} records with a recorded {v.get('nonblank_field', fld)}"
              if v.get("nonblank_rows") else "")
        return f"Share of records{w}: {fmt(v['percent'], dec)}% of all {fmt(v['table_rows'], dec)} records ({fmt(v['matching_rows'], dec)}){nb}{_file(r)}."
    if op == "count_distinct":
        return f"Distinct {fld} values{w}: {fmt(v, dec)}{_file(r)}."
    if op == "group_stat" and v.get("top"):
        word = "Lowest" if v.get("order") == "asc" else "Highest"
        what = "number of records" if v["stat"] == "count" else f"{v['stat']} of {fld}"
        months = "january february march april may june july august september october november december".split()
        def name(g):                              # month numbers by name: the writer read '1' as January (8bf7bd6f)
            return (f"{g} ({months[int(g) - 1].capitalize()})" if re.search(r"mo?n|month", str(v["by"]), re.I)
                    and str(g).isdigit() and 1 <= int(g) <= 12 else str(g))
        tops = ", then ".join(f"{name(x['group'])} ({fmt(x['value'], dec)})" for x in v["top"][:3])
        return f"{word} {what} by {v['by']}{w}: {tops}; {fmt(v['groups'], dec)} groups{_file(r)}."
    if op == "most_common" and v.get("top"):
        t = v["top"][0]
        s = f"Most common {fld}{w}: {t['value']} ({fmt(t['count'], dec)} records, {fmt(t['percent_of_rows'], dec)}%)"
        return s + (f", then {v['top'][1]['value']} ({fmt(v['top'][1]['count'], dec)})" if len(v["top"]) > 1 else "") + f"{_file(r)}."
    if op in compose.KIND:
        n, rows = v.get("n_numeric"), v.get("rows")
        gap = ""
        if n is not None and rows and n < rows:  # "average height, leave unknown heights out": the sum over 2,605 of
            gap = f" ({fmt(n, dec)} of {fmt(rows, dec)} records have a numeric {fld}, {fmt(rows - n, dec)} blank or not numeric"   # 2,980
            gap += f"; the mean over those {fmt(n, dec)} is {fmt(v['value'] / n, dec)})" if op == "sum" and n else ")"   # (6a453029)
        return f"{compose.KIND[op].capitalize()} {fld}{w}: {fmt(v['value'], dec)}{gap}{_file(r)}."
    if op == "list_values":
        return f"Values of {fld}{w}: {', '.join(v['values'][:12])} ({fmt(v['distinct'], dec)} distinct){_file(r)}."
    if op == "lookup" and v.get("rows"):
        if not w and v.get("matching_rows", 0) > 1:
            return ""                             # an unfiltered lookup shows an arbitrary first row (1bbb3964: 'TPO165.A1')
        first = v["rows"][0]
        keys = [k for k in [r.get("field"), *FIELD] if k in first] + [k for k in first if k not in FIELD and k != r.get("field")]
        row = {FIELD.get(k, k): first[k] for k in keys if first[k] not in (None, "") and (not str(k).startswith("_") or k in FIELD)}
        n = v.get("matching_rows", 1)             # one of many matching records is said to be one of them: 'The record where
        head = f"The first of {fmt(n, dec)} records{w}" if n > 1 else f"The record{w}"   # Condition is Dead' was written
        return human_dates(f"{head}: " + "; ".join(f"{k} {fmt(x, dec)}" for k, x in list(row.items())[:8]) + f"{_file(r)}.")   # '1 record is marked Dead' beside 'Dead' 185 records (a40b495c run h6)
    if op == "count_blank":
        pct = f" ({fmt(100 * v['blank_or_null'] / v['rows'], dec)}% of {fmt(v['rows'], dec)} records)" if v.get("rows") else ""
        named = not str(v.get("label_field", "")).startswith("_")
        lf = "rows" if str(v.get("label_field", "")).startswith("Unnamed") else f"{v.get('label_field')} of those records"
        who = (f"; {lf}: {', '.join(v['blank_labels'])}" if v.get("blank_labels") and named else "")
        if v.get("blank_total_rows") and named:
            who += (f" ({len(v['blank_labels'])} data rows; the total row {', '.join(v['blank_total_rows'])} is blank too)")
        return f"Records{w} with a blank {fld}: {fmt(v['blank_or_null'], dec)}{pct}{who}{_file(r)}."
    if op == "column_profile":
        tl = v.get("total_label") or "total"
        tot = (f"; its {tl} row: {fmt(v['total_row'], dec)} ({'agrees' if abs(v['total_row'] - v['sum']) < 0.5 else 'differs by ' + signed(v['total_row'] - v['sum'], dec)})"
               if v.get("total_row") is not None and v.get("sum") is not None else "")
        sm = f"; sum of the populated rows {fmt(v['sum'], dec)}" if v.get("sum") is not None else ""
        full = "full" if v["filled"] == v["rows"] else "not full"
        ext = (f"; highest {v['max'][0]} ({fmt(v['max'][1], dec)}), lowest {v['min'][0]} ({fmt(v['min'][1], dec)})"
               if v.get("max") else "")
        return f"Column {fld}: {v['filled']} of {v['rows']} rows populated ({full}){sm}{tot}{ext}{_file(r)}."
    if op == "count_duplicates":
        f = (r.get("file") or "the file").split(",")[0]     # the file leads and 0 reads "no": with "1 values" and "0 values"
        if not v["duplicated_values"]:                      # side by side the 3B wrote "neither file has duplicates" (syn26)
            return f"{f} has no duplicate {fld} values."
        ex = ", ".join(f"{k} occurs {n} times" for k, n in list(v.get("examples", {}).items())[:5])
        return f"{f} HAS duplicate {fld} values: {fmt(v['duplicated_values'], dec)} ({ex})."
    if op == "only_in_first":
        f1, f2 = (r.get("file") or "").split(",")[0], (r.get("file2") or "the second file").split(",")[0]
        def side(n, ex):                                    # the ids themselves, so "which references" can be answered
            return f"{fmt(n, dec)} ({', '.join(map(str, ex[:5]))})" if n and ex else fmt(n, dec)
        return (f"{fld} values only in {f1}: {side(v['only_in_first'], v.get('examples_first', []))}; only in {f2}: "
                f"{side(v['only_in_second'], v.get('examples_second', []))}; in both: {fmt(v['in_both'], dec)}.")
    if op == "date_diff_days" and v.get("days"):
        return human_dates(f"Days from {fld} ({v['from'][0]}) to {r.get('field2')} ({v['to'][0]}): {v['days'][0]}.")
    return ""


def change_records(facts, displayed):
    """[(entity, measure, sheet, a, b, values)] from Python's changes, one per entity and measure, values at the
    Context's mode (stored or displayed)."""
    out, seen = [], set()
    for lab, c in (facts.get("changes_between_the_cells_read") or {}).items():
        if "entity" not in c:
            continue
        v = c.get("displayed") if displayed and c.get("displayed") else c.get("stored")
        if not v or v.get("difference") is None:
            continue
        key = (c["entity"], c["measure"], c["sheet"], round(v["from"], 6), round(v["to"], 6))
        if key in seen:
            continue
        seen.add(key)
        out.append(dict(entity=c["entity"], measure=c["measure"], total=c.get("total"), sheet=c["sheet"],
                        a=c["periods"][0], b=c["periods"][-1], v=v))
    return out


PERIOD_HEAD = re.compile(r"^\s*(?:financial |calendar |fiscal )?(?:year|period|date|month|quarter)s?\s*$", re.I)
ENERGY = {"wh": 1, "kwh": 1e3, "mwh": 1e6, "gwh": 1e9, "twh": 1e12}
UNIT = re.compile(r"(?<![a-z])([kmgt]?wh)\b", re.I)


def unit_note(measure, question, v, dec):
    """'; in GWh: ...' when the measure is in one energy unit and the question asks for another: the 3B copied
    714,829,464.17 kWh for a gap asked in GWh (Test d808f079)."""
    have, want = UNIT.search(measure), UNIT.findall(question)
    if not have or not want:
        return ""
    src, dst = have.group(1).lower(), want[0].lower()
    if src == dst or src not in ENERGY or dst not in ENERGY:
        return ""
    k = ENERGY[src] / ENERGY[dst]
    return (f"; in {want[0]}: {fmt(v['from'] * k, dec)} to {fmt(v['to'] * k, dec)}, "
            f"change {signed(v['difference'] * k, dec)} {want[0]}")


def fact_list(facts, question, context, dec, verdict="", reason="", entities=None, sheet=""):
    """-> numbered fact lines. `entities`: the labels a comparison is between (the model's pick), else every one;
    `sheet`: the one table the model picked when several hold the same rows, else every one."""
    displayed = bool(DISPLAYED.search(context + " " + question))
    lines = []
    if verdict:
        lines.append(f"Verdict on the yes/no part: {verdict}." + (f" Reason: {reason.strip().rstrip('.')}." if reason else ""))
    ch = change_records(facts, displayed)
    qw = _words(question)
    sheets = {}                                  # the sheet whose title shares most words with the question first
    for c in ch:
        sheets.setdefault(c["sheet"], []).append(c)
    order = [sheet] if sheet in sheets else sorted(sheets, key=lambda s: -len(_words(s) & qw))
    shown = 0
    for s in order:
        group = sheets[s]
        if entities:
            sel = [c for c in group if c["entity"] in entities or c["measure"] in entities]
            group = sel or group
        elif not any(c["entity"].lower() in question.lower() for c in group):
            whole = [c for c in group if any(abs(sum(x["v"]["from"] for x in group if x["measure"] == c["measure"] and x is not c)
                                                  - c["v"]["from"]) <= 0.02 * abs(c["v"]["from"]) for _ in [0])
                     and len([x for x in group if x["measure"] == c["measure"]]) >= 3]
            group = [c for c in group if c["entity"] in {w["entity"] for w in whole}] or group   # "the metropolitan area": the sum entity
        if any(c.get("total") for c in group):  # a total row exists: a sector row the question does not name (in its own
            named = [c for c in group if c.get("total") or (_words(re.sub(r"[()=]", " ", c["measure"])) & qw)]   # language
            group = named or group               # or its translation) is noise; the 3B paired Espoo with Helsinki's 10.75%
        by_measure = {}                          # from 14 sector lines (4abd19dd run 21)
        for c in group:
            by_measure.setdefault(c["measure"], []).append(c)
        sums = {}
        for m, cs in by_measure.items():         # an entity that is the sum of the others is the whole area
            for c in cs:
                rest = [x["v"]["from"] for x in cs if x is not c]
                if len(rest) >= 2 and abs(sum(rest) - c["v"]["from"]) <= 0.02 * abs(c["v"]["from"]):
                    sums[(m, c["entity"])] = [x["entity"] for x in cs if x is not c]
        for c in group:
            if shown >= 10:
                break
            v = c["v"]
            who = c["entity"] + (f" (the whole area: the sum of {', '.join(sums[(c['measure'], c['entity'])])})"
                                 if (c["measure"], c["entity"]) in sums else "")
            what = c["measure"] + (" (the total row)" if c.get("total") else "")
            line = (f"{who}, {what}" + (f" [{s}]" if s != c["measure"] else "") + f": {c['a']} = {fmt(v['from'], dec)}, "
                    f"{c['b']} = {fmt(v['to'], dec)}; change {signed(v['difference'], dec)}")
            if v.get("percent_change") is not None:
                # f6242c9d: 'change +100.73 (+63.62%)' was written 'a change of +100.73% (+63.62%)': name the unit of
                # the first figure (the measure's own), so an absolute difference is not read as a percentage
                line += f" (percent change {signed(v['percent_change'], dec)}%)"
            if v.get("ratio"):
                line += f"; {c['b']} is {fmt(100 * v['ratio'], dec)}% of {c['a']}"
            line += unit_note(" ".join(map(str, (c["entity"], c["measure"], c["a"], c["b"]))), question, v, dec)
            lines.append(line + ("; displayed values" if displayed else "") + "."); shown += 1
        if COMPARE.search(question):              # winners Python decides, among the compared entities
            for m, cs in by_measure.items():
                if PERIOD_HEAD.match(m):          # years down the rows, measures across: the "entities" are different
                    continue                      # measures (customers vs kWh), never one winner (Test 0281d61c)
                cs = [c for c in cs if (m, c["entity"]) not in sums]
                if len(cs) < 2:
                    continue
                big = max(cs, key=lambda c: c["v"]["difference"])
                lines.append(f"Largest change in {m}: {big['entity']} ({signed(big['v']['difference'], dec)}).")
                pc = [c for c in cs if c["v"].get("percent_change") is not None]
                if len(pc) >= 2:
                    f_ = max(pc, key=lambda c: c["v"]["percent_change"])
                    lines.append(f"Largest percent change in {m}: {f_['entity']} ({signed(f_['v']['percent_change'], dec)}%).")
                if CLOSER.search(question) and all(c["v"].get("ratio") for c in cs):
                    cl = min(cs, key=lambda c: abs(c["v"]["ratio"] - 1))
                    others = ", ".join(f"{c['entity']} {fmt(100 * c['v']['ratio'], dec)}%" for c in cs if c is not cl)
                    lines.append(f"Closer to its {cl['a']} value: {cl['entity']} ({fmt(100 * cl['v']['ratio'], dec)}% of {cl['a']}, against {others}).")
        if shown >= 10:
            break
    seen_rec = set()
    for k in sorted(k for k in facts if k.startswith("result_")):
        r = facts[k]
        if ch and r.get("op") in compose.KIND and "row_label" in str(r.get("cond")):
            continue                              # a sheet cell read raw is already inside the change lines
        x = result_line(r, dec)
        key = frozenset(x.split(": ", 1)[-1].rstrip(".").split("; ")) if x and x.startswith(("The record", "The first of")) else x
        if x and x not in lines and key not in seen_rec:   # one record, its fields in another order, is one line (4e41abc3)
            lines.append(x); seen_rec.add(key)
        s = compose.stats_sentence(r, question, dec, " ".join(lines)) if _cond(r.get("cond")) else ""
        if s and s not in lines:
            lines.append(human_dates(s))
    for lab, r in (facts.get("ratio_of_two_measures") or {}).items():
        word = {1e3: " thousand", 1e6: " million", 1e9: " billion"}
        ua, ub = (float(x) for x in r["units"].split(" / "))
        per = r["numerator_measure"].split()[-1].lower(), r["denominator_measure"].split()[-1].lower().rstrip("s")
        lines.insert(1 if verdict else 0, f"{r['place'].title()}, {r['period']}: {fmt(r['numerator'], dec)}{word.get(ua, '')} "
                     f"{r['numerator_measure'].lower()} divided by {fmt(r['denominator'], dec)}{word.get(ub, '')} "
                     f"{r['denominator_measure'].lower()} = {fmt(r['value'], dec)} {per[0]} per {per[1]}"
                     f"{' (displayed values)' if displayed else ''}.")
    for lab, x in list((facts.get("quotients_of_the_values_read") or {}).items())[:2]:
        lines.append(f"Quotient {lab}: {fmt(float(x), dec)}.")
    if ARGMAX.search(question) and not CLOSER.search(question):
        win = {m.group(1) for x in lines for m in [re.match(r"Largest (?:percent )?change in .*?: (.+?) \(", x)] if m}
        if win:                                   # "which city had the largest ...": only the winners' own lines, so the
            lines = [x for x in lines if x.startswith(("Largest", "Verdict")) or not re.match(r"[^,]+, ", x)   # writer cannot
                     or x.split(",")[0].split(" (")[0] in win]                                              # copy a loser's number
    if not lines:
        lines.append("No computed value answers this question directly.")   # the writer copied "Python found ..." (Test 0044bdd2)
    return [f"F{i + 1}. {x}" for i, x in enumerate(lines[:14])]


def sheet_options(facts):
    """The titles of the sheets Python's changes come from."""
    out = []
    for c in (facts.get("changes_between_the_cells_read") or {}).values():
        if "sheet" in c and c["sheet"] not in out:
            out.append(c["sheet"])
    return out


def entity_options(facts):
    """The entity labels of Python's changes: what a comparison can be between."""
    out = []
    for c in (facts.get("changes_between_the_cells_read") or {}).values():
        if "entity" in c and c["entity"] not in out:
            out.append(c["entity"])
    return out
