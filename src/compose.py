"""The answer text, written by Python from the computed facts: one plain sentence per result, numbers at the Context's
decimals, the yes/no word first. The 1.7B model wrote prose from 3,500 characters of facts and contradicted itself
("No. ... increased by the same 1,964.06 GWh"), named the wrong city after Python had named the right one, and copied
the wrong percentage; here it only contributes the guide check's one-sentence reason.
"""
import re

KIND = {"sum": "total", "mean": "mean", "min": "minimum", "max": "maximum"}


def fmt(x, dec):
    if isinstance(x, bool) or x is None:
        return str(x)
    if isinstance(x, int) or (isinstance(x, float) and x.is_integer() and abs(x) >= 1):
        return f"{int(x):,}"
    if isinstance(x, float):
        return f"{x:,.{dec}f}"
    return str(x)


def signed(x, dec):
    return ("+" if x >= 0 else "") + fmt(x, dec)


def _where(cond):
    cond = (cond or "").strip()
    return "" if cond in ("", "all rows") else " where " + re.sub(r"'([^']*)'", r"\1", cond.replace(" = ", " is "))


def result_sentence(r, dec):
    f, op, fld, w, v = r.get("file", ""), r.get("op"), r.get("field"), _where(r.get("cond")), r.get("value")
    if v is None:                                # the op failed; the matched rows still have a count
        a = r.get("also") or {}
        return f"{f}: {fmt(a['records'], dec)} records{w}." if "records" in a else ""
    if op == "count":
        return f"{f}: {fmt(v, dec)} records{w}."
    if op == "share":
        return f"{f}: {fmt(v['percent'], dec)}% of the records ({fmt(v['matching_rows'], dec)} of {fmt(v['table_rows'], dec)}){w}."
    if op == "count_distinct":
        return f"{f}: {fmt(v, dec)} distinct {fld} values{w}."
    if op == "most_common" and v.get("top"):
        t = v["top"][0]
        s = f"{f}: the most common {fld}{w} is {t['value']} ({fmt(t['count'], dec)} records, {fmt(t['percent_of_rows'], dec)}%)"
        return s + (f", then {v['top'][1]['value']} ({fmt(v['top'][1]['count'], dec)})" if len(v["top"]) > 1 else "") + "."
    if op in KIND:
        return f"{f}: the {KIND[op]} of {fld}{w} is {fmt(v['value'], dec)}."
    if op == "list_values":
        return f"{f}: {fld}{w}: {', '.join(v['values'][:12])} ({fmt(v['distinct'], dec)} distinct)."
    if op == "lookup" and v.get("rows"):
        row = {k: x for k, x in v["rows"][0].items() if x not in (None, "") and not str(k).startswith("_") or k in ("_area_m2", "_area_ha")}
        return f"{f}: the record{w}: " + "; ".join(f"{k} {fmt(x, dec)}" for k, x in list(row.items())[:8]) + "."
    if op == "count_blank":
        return f"{f}: {fmt(v['blank_or_null'], dec)} records{w} have a blank {fld}."
    if op == "count_duplicates":
        return f"{f}: {fmt(v['duplicated_values'], dec)} {fld} values occur more than once, covering {fmt(v['rows_in_duplicates'], dec)} records."
    if op == "only_in_first":
        return (f"{f} and {r.get('file2') or 'the second file'}: {fmt(v['only_in_first'], dec)} {fld} values only in the first, "
                f"{fmt(v['only_in_second'], dec)} only in the second, {fmt(v['in_both'], dec)} in both.")
    if op == "date_diff_days" and v.get("days"):
        return f"{f}: {v['days'][0]} days from {fld} ({v['from'][0]}) to {r.get('field2')} ({v['to'][0]})."
    return ""


RATIO_Q = re.compile(r"percent(age)? of|% of|closer|share of|as a percentage|compared? with", re.I)


def change_sentence(label, c, dec, ratio):
    st = c.get("stored") or {}
    if st.get("difference") is None:
        return ""
    loc, what = label.split(" | ", 1) if " | " in label else ("", label)
    m = re.search(r"block '([^']+)'", loc)
    name = (m.group(1) + ", ") if m else ""
    s = f"{name}{what}: from {fmt(st['from'], dec)} to {fmt(st['to'], dec)}, a change of {signed(st['difference'], dec)}"
    if st.get("percent_change") is not None:
        s += f" ({signed(st['percent_change'], dec)}%)"
    if ratio and st.get("ratio"):
        s += f"; the later value is {fmt(100 * st['ratio'], dec)}% of the earlier"
    return s + "."


def _words(text):
    return {w for w in re.findall(r"[a-zà-ÿ0-9]{3,}", text.lower())}


ASK = [   # the statistic a question's words ask for -> the key in context_stats ('also') of the matched rows
    (re.compile(r"\b(mean|average)\b", re.I), "mean", "the mean of {f} is {v}"),
    (re.compile(r"\bhectare", re.I), "sum_ha", "their total area is {v} hectares"),
    (re.compile(r"\b(total|sum|combined)\b", re.I), "sum", "the total of {f} is {v}"),
    (re.compile(r"\b(blank|missing|empty|null|no recorded|without)\b", re.I), "blank_or_null", "{v} have a blank {f}"),
    (re.compile(r"\bdistinct|unique|different\b", re.I), "distinct", "{v} distinct {f} values"),
    (re.compile(r"\b(most common|most frequent|most|largest number)\b", re.I), "top_values", "the most common {f} is {v}"),
]


def stats_sentence(r, question, dec, said=""):
    """The plan picked a near-miss operation (sum for a mean, count for a blank count): the matched rows' statistics
    carry the asked-for number; say it in one sentence."""
    a, fld = r.get("also") or {}, r.get("field") or "the field"
    bits = []
    for rx, key, tpl in ASK:
        if rx.search(question) and key in a and a[key] not in (None, {}):
            v = a[key]
            if key == "top_values":
                k, n = next(iter(v.items())); v = f"{k} ({fmt(n, dec)} records)"
            else:
                v = fmt(v, dec)
            if v not in said:                     # the result sentence already gave this number
                bits.append(tpl.format(f=fld, v=v))
    dd = a.get("days_between_dates") or {}
    if re.search(r"\b(days?|dates?|elapsed|between)\b", question, re.I) and dd:
        qw = _words(question)                     # the date pairs the question's words name, else every pair
        pick = [k for k in dd if all(w in qw for w in _words(k.replace("_", " ").replace("->", " ")) - {"date"})] or list(dd)
        for k in pick[:3]:
            d = dd[k][0]
            if fmt(d, dec) not in said:
                bits.append(f"{abs(d)} days from {k.split(' -> ')[0] if d >= 0 else k.split(' -> ')[1]} to {k.split(' -> ')[1] if d >= 0 else k.split(' -> ')[0]}")
    rows = a.get("rows") or []
    if len(rows) == 1 and re.search(r"\b(what|which) (were|was|is|are)\b", question, re.I):
        qw = _words(question)
        named = {k: x for k, x in rows[0].items() if x not in (None, "") and any(w in qw for w in _words(str(k).replace("_", " ")) - {"date"})}
        if named:
            bits.append("; ".join(f"{k} {fmt(x, dec)}" for k, x in list(named.items())[:6]))
    if not bits:
        return ""
    return f"Of the {fmt(a.get('records', 0), dec)} matching records{_where(r.get('cond'))}, " + "; ".join(dict.fromkeys(bits)) + "."


def answer_text(facts, question, dec=2, lead="", reason=""):
    """Lead word, the comparison winners, the changes the question's words point at, then each operation's result."""
    q = _words(question); ratio = bool(RATIO_Q.search(question)); out = []
    ch = facts.get("changes_between_the_cells_read") or {}
    from ops import fact_lines                    # the 'Across ...' winner lines, already written by Python
    out += [x.replace("Across ", "Across ", 1) + ("." if not x.endswith(".") else "") for x in fact_lines({"changes_between_the_cells_read": ch}, dec)
            if x.startswith("Across ")][:2] if ch else []
    ranked = sorted(ch.items(), key=lambda kv: (-len(_words(kv[0]) & q), "(a total)" not in kv[0]))
    seen = set()
    for lab, c in ranked:
        s = change_sentence(lab, c, dec, ratio)
        key = re.sub(r"^[^,]*, ", "", s)          # the same total in two blocks of one sheet: once
        if s and s not in seen and len([x for x in out if " a change of " in x]) < 3:
            seen.add(s); out.append(s)
    for k in sorted(k for k in facts if k.startswith("result_")):
        s = result_sentence(facts[k], dec)
        if s and s not in out and not (ch and facts[k].get("op") in KIND and "row_label" in str(facts[k].get("cond"))):
            out.append(s)                         # a sheet cell read raw is already inside the change sentences
        x = stats_sentence(facts[k], question, dec, " ".join(out))
        if x and x not in out and not (ch and "row_label" in str(facts[k].get("cond"))):
            out.append(x)
    for lab, x in list((facts.get("quotients_of_the_values_read") or {}).items())[:2]:
        out.append(f"Quotient {lab}: {fmt(float(x), dec)}.")
    text = " ".join(out[:6])
    if reason:
        text = (text + " " + reason.strip().rstrip(".") + ".").strip()
    if lead:
        text = f"{lead} {text}"
    return text.strip() or "The supplied sources do not contain what this question needs."
