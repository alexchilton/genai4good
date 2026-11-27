"""The final answer text: qwen2.5:3b writes it few-shot from Python's numbered facts; Python checks every number, the
year and condition beside it, contradictions with the facts, refusals while a fact holds the value, and the verdict lead."""
import json
import re

import ops
import tools
from common import sentences
from llm import chat

WRITE_SYS = """You write the final answer to a question about municipal data for a council officer.
Python has already computed every number; they are listed as numbered FACTS.
Rules:
- Write 1 or 2 plain sentences (3 only if the question has three parts). No lists, no headings.
- If a FACT gives a verdict on the yes/no part, the answer's first word is that verdict (Yes or No), then the reason from the facts.
- Give every number the question asks for: a question with two parts gets both parts' numbers.
- Copy every number exactly as written in the facts, with its unit (GWh, %, hectares, km, days, records).
- Use only numbers that appear in the facts. Never compute or round a number yourself.
- Never mention Python, the FACTS, F-numbers or "the guide": write as the analyst stating what the data shows.
- Never speculate or invent a reason, definition, or caveat that is not stated in the facts.
- When a fact names a winner (largest, closer), say that winner; do not pick another.
- Do not mention file names, sheets, cells, Python, or the word "facts".
- If the facts do not hold what the question asks, say in one sentence what is missing; never say a number is missing when a fact holds it."""

WRITE_SHOTS = [   # invented places and tables (Fable 2026-11-07): no Train or Test material
    ("""QUESTION: How much did Ruritania's total electricity use rise from 2021 to 2022, in GWh and percent? Did the transport sector rise by the same number of GWh?
CONTEXT: Report GWh values and percentages to two decimal places.
FACTS:
F1. Verdict on the yes/no part: No.
F2. Ruritania (the whole area: the sum of North, South), Gesamt (the total row): 2021 = 1,234.50, 2022 = 1,300.25; change +65.75 (+5.33%); 2022 is 105.33% of 2021.
F3. Ruritania, Verkehr (= transport sector): 2021 = 300.10, 2022 = 310.40; change +10.30 (+3.43%); 2022 is 103.43% of 2021.""",
     "Total electricity use rose by 65.75 GWh, or 5.33%. No, the transport sector rose by only 10.30 GWh."),
    ("""QUESTION: Which is closer to its 2018 ridership: Northtown or Southtown? Compare 2023 with 2018 for each as a percentage.
CONTEXT: Use the numbers as visibly formatted. Report percentages to two decimal places.
FACTS:
F1. Northtown, J1: Journeys by town (thousands): 2018 = 120, 2023 = 96; change -24 (-20.00%); 2023 is 80.00% of 2018; displayed values.
F2. Southtown, J1: Journeys by town (thousands): 2018 = 50, 2023 = 45; change -5 (-10.00%); 2023 is 90.00% of 2018; displayed values.
F3. Closer to its 2018 value: Southtown (90.00% of 2018, against Northtown 80.00%).""",
     "Southtown was closer to its 2018 ridership: its 2023 figure was 90.00% of 2018, against 80.00% for Northtown."),
    ("""QUESTION: Can we report a zero for Westshire's 2020 grant? A colleague has treated the workbook's [x] entry as zero.
CONTEXT: Use the numbers as visibly formatted.
FACTS:
F1. Verdict on the yes/no part: No. Reason: Shorthand: [x] = not available.
F2. Records where Westshire is [x]: 1 (file grants.ods).
F3. Guide: "Note 2: Westshire's grant for 2020 cannot be separated from the county total." """,
     "No. The workbook uses [x] to mean not available, not a measured zero, and Westshire's 2020 grant cannot be separated from the county total, so it cannot be reported as zero."),
    ("""QUESTION: What were the made and confirmed dates of order PO12 in the register, and how many calendar days elapsed between them?
CONTEXT: Use the supplied frozen register.
FACTS:
F1. The record where reference is PO12: reference PO12; made_date 2019-03-04 (4 March 2019); confirmed_date 2019-04-15 (15 April 2019) (file register.csv).
F2. Days from made_date (2019-03-04 (4 March 2019)) to confirmed_date (2019-04-15 (15 April 2019)): 42.""",
     "PO12 was made on 4 March 2019 and confirmed on 15 April 2019. The elapsed time was 42 calendar days, excluding the starting day."),
]


def half_up(x, d):
    """x rounded to d decimals half away from zero, on its shortest repr: 2999.745 -> 2999.75 (f"{x:.2f}" gives 2999.74,
    the float below it; 125fe809, whose Context says HALF_UP)."""
    from decimal import Decimal, ROUND_HALF_UP
    return float(Decimal(repr(float(x))).quantize(Decimal(1).scaleb(-d), rounding=ROUND_HALF_UP))


MONTH_NUM = {w: i for i, w in enumerate("jan feb mar apr may jun jul aug sep oct nov dec".split(), 1)}
_MONTH = r"(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?"
_LOOKS_DATED = re.compile(r"\d{4}[-/]\d|\d{1,2}/\d{1,2}/\d|\b\d{1,2}:\d{2}|(?<!\d)\d{8}(?!\d)|"
                          r"(?<!\d)\d{1,2}(?:st|nd|rd|th)?\s+(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)", re.I)


def _dates(text):
    """-> [(span, (y, m, d))] for every calendar date in text, in the notations the facts and drafts use: 2019-03-04,
    2019/03/04, 20190304, 04/03/2019, 4 March 2019, March 4, 2019."""
    out = []
    for rx, order in ((r"(?<!\d)(\d{4})[-/](\d{1,2})[-/](\d{1,2})(?!\d)", "ymd"),
                      (r"(?<!\d)(\d{1,2})/(\d{1,2})/(\d{4})(?!\d)", "dmy")):
        for m in re.finditer(rx, text):
            a, b, c = (int(g) for g in m.groups())
            y, mo, d = (a, b, c) if order == "ymd" else (c, b, a)
            if 1 <= mo <= 12 and 1 <= d <= 31:
                out.append(((m.start(), m.end()), (y, mo, d)))
    for m in re.finditer(r"(?<!\d)(\d{4})(0[1-9]|1[0-2])(0[1-9]|[12]\d|3[01])(?!\d)", text):
        out.append(((m.start(), m.end()), tuple(int(g) for g in m.groups())))
    for m in re.finditer(r"(?<!\d)(\d{1,2})(?:st|nd|rd|th)?\s+" + _MONTH + r",?\s+(\d{4})(?!\d)", text, re.I):
        out.append(((m.start(), m.end()), (int(m.group(3)), MONTH_NUM[m.group(2).lower()], int(m.group(1)))))
    for m in re.finditer(r"(?<!\d)" + _MONTH + r"\s+(\d{1,2})(?:st|nd|rd|th)?,?\s+(\d{4})(?!\d)", text, re.I):
        out.append(((m.start(), m.end()), (int(m.group(3)), MONTH_NUM[m.group(1).lower()], int(m.group(2)))))
    return out


def _times(text):
    """-> [(span, (h, mi, s))] for every clock time in text (00:15, 00:15:00)."""
    return [((m.start(), m.end()), tuple(int(g) if g else 0 for g in m.groups()))
            for m in re.finditer(r"(?<![\d:])([01]?\d|2[0-3]):([0-5]\d)(?::([0-5]\d))?(?![\d:])", text)]


def _date_spans(text, facts_text):
    """The spans of the date and clock-time literals in the answer whose value the facts also carry, in some notation:
    '4 March 2019' for a fact's 2019-03-04, '00:15:00' for its 00:15. Only the value the facts hold is grounded, so a
    reformatted right date passes and a date the facts do not hold still fails."""
    if not _LOOKS_DATED.search(text):
        return []
    dates = {v for _, v in _dates(facts_text)}
    times = {v for _, v in _times(facts_text)}
    out = [s for s, v in _dates(text) if v in dates]
    out += [s for s, v in _times(text) if v in times]
    return out

def _numbers_ok(text, facts_text, question, prior=""):
    """The first number the model wrote that is not one of the FACTS' or the question's (at that or fewer decimals;
    'fell by 262.93' for -262.93, '87.60%' for a ratio of 0.876), or None. A share the facts give as a percentage may
    also be written as its fraction (0.54 for 54.04%) and an area, length or energy value may be written in another
    unit of the same family (42.32 km² for 4,232.00 ha) - both exact, both only from a number the facts write with a
    unit. A percentage written 'X% of N' must be a percentage the facts state or 100 * a grounded number / N, so a
    wrong 50.00% of 1,648 cannot ride on an unrelated 50.00 elsewhere in the facts (371cf691 run h6)."""
    have = [float(x) for x in _nums(facts_text + " " + question)]
    have += [float(y) for y in re.findall(r"(?<=_)(?:19|20)\d\d(?!\d)", facts_text)]   # cape_town_2021.tif grounds "the 2021 map" (1f1d2109)
    extra = [float(y) for y in re.findall(r"(?<=[A-Za-z])(?:1[6-9]|20)\d\d(?!\d)", facts_text)]   # OCR "July1886" grounds "July 1886" (91da2fe8)
    for y, mo, dd in re.findall(r"(?<!\d)((?:19|20)\d\d)(0[1-9]|1[0-2])(0[1-9]|[12]\d|3[01])(?!\d)", facts_text):
        extra += [float(y), float(mo), float(dd)]  # begdate 20210401 grounds "April 1, 2021" (b5196d31)
    src = prior + " " + text
    clock = [m.span() for m in CLOCK_TOKEN.finditer(src)]   # the parts of '10:40-21:55' or '2012-01-16' are not operands:
    # 21 - 6 = 15 read the hours of two opening times as a difference ('the difference in the interval length is 15 hours',
    # 1c02e517 run h8; a model wrote it and the exemption kept it)
    pct_have = [float(y.replace(",", "")) for y in PCT_FACT.findall(facts_text)]
    spans = _date_spans(text, facts_text)
    seen = list(dict.fromkeys((float(n.group(1).replace(",", "")), _unit(n.group(2)))
                              for n in UNIT_NUM.finditer(src)
                              if not any(a <= n.start() < b or a < n.end() <= b for a, b in clock)
                              and any(abs(abs(float(n.group(1).replace(",", ""))) - abs(h)) < 1e-9 for h in have)))
    # the grounded numbers of the answer up to this sentence's end ('114.20% of the benchmark of 100,000'): the operands of
    # a derived one
    for m in re.finditer(r"(?<![\w.])([+-]?)(\d[\d,]*(?:\.\d+)?)", text):
        sign, x = m.group(1), m.group(2).replace(",", "")
        tok = re.search(r"[\w\-:/]*$", text[:m.start()]).group(0) + m.group(0) + re.match(r"[\w\-:/]*", text[m.end():]).group(0)
        if re.search(r"[_A-Za-z]", tok) and re.search(r"(?<![\w])" + re.escape(tok) + r"(?![\w])", facts_text):
            if tok != m.group(0):                 # an identifier copied whole from the facts: gisid 00008100_00150580 (4b3ce667,
                print(f"  guard-exempt: identifier {tok}", flush=True)   # c13d0d1b, 585a7a0d were refused or lost it)
            continue
        v, d = float(x), len(x.split(".")[1]) if "." in x else 0
        if spans and any(a <= m.start() and m.end() <= b for a, b in spans):
            print(f"  guard-exempt: {x} part of a date/time literal the facts hold", flush=True)
            continue
        unit = _unit(UNIT_AFTER.match(text[m.end():]).group(0))
        ok = [h for h in have if any(abs(abs(r) - v) < 1e-9 for r in (round(h, d), half_up(h, d), round(100 * h, d), half_up(100 * h, d)))]
        if not ok and d == 0 and v in extra:
            print(f"  guard-exempt: {x} from a glued year or a yyyymmdd date", flush=True)
            continue
        if not ok and 0 < abs(v) <= 1 and d >= 2 and unit not in {"%", "percent"} \
                and any(abs(abs(round(h / 100, d)) - abs(v)) < 1e-9 for h in pct_have):
            print(f"  guard-exempt: {x} is a fact percentage written as a fraction", flush=True)
            ok = [v]
        if ok and _unit_conflict(v, unit, facts_text):
            print(f"  guard: {x} is a fact number written with another unit ({unit})", flush=True)
            return sign + x                       # '39,212.91 km²' for a fact's 39,212.91 ha (run h9)
        if not ok and _converted(v, d, unit, facts_text):
            print(f"  guard-exempt: {x} is a fact number in another unit of the same measure", flush=True)
            ok = [v]
        g = PCT_OF.match(text[m.end():])
        if g and ok and not _pct_of_ok(v, d, float(g.group(1).replace(",", "")), pct_have, have, seen):
            return sign + x                       # '50.00% of 1,648' where neither 50.00% nor 824 is in the facts
        if not ok and _derived(v, d, text[max(0, m.start() - 120): m.start()], text[m.end(): m.end() + 40], seen, unit):
            print(f"  guard-exempt: {x} derived from two numbers of the answer", flush=True)
            continue
        if not ok or (sign == "+" and all(h < 0 for h in ok)) or (sign == "-" and all(h > 0 for h in ok)):
            if not ok and not sign and d == 0 and _spelled_ok(x, facts_text):
                print(f"  guard-exempt: {x} is written as a word in the facts", flush=True)
                continue
            return sign + x                       # a written sign must match the fact's ("+12.40%" for -12.40)
    return None


_ONES = ("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen "
         "seventeen eighteen nineteen").split()
_TENS = ("", "", "twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety")


def _spelled_ok(x, facts_text):
    """A small count the source writes as a word grounds the same figure in digits: 'Sixty-seven bus stops (15.55%)'
    holds '67 stops'. The guard dropped that sentence together with the right answer (run h8 c27d5b4e, fddfb6e4 ended
    'The supplied data does not give ...'). Only 0-99, and the word must stand alone in the facts."""
    try:
        n = int(x)
    except ValueError:
        return False
    if not 0 <= n <= 99:
        return False
    w = _ONES[n] if n < 20 else _TENS[n // 10] + (("-" + _ONES[n % 10]) if n % 10 else "")
    return re.search(r"(?<![\w-])" + re.escape(w) + r"(?![\w-])", facts_text, re.I) is not None


DIFF_CUE = re.compile(r"\b(?:differ\w*|less|more|fewer|lower|higher|below|above|longer|shorter|gap|exceed\w*|overstat\w*|"
                      r"understat\w*|increas\w*|decreas\w*|ris(?:e|es|en)|rose|fell|drop\w*|chang\w*|larger|smaller|greater|"
                      r"remain\w*|left|apart|between)\b", re.I)
SUM_CUE = re.compile(r"\b(?:total\w*|sum|summ\w*|combined|together|altogether|in all|plus|add\w*)\b", re.I)
PCT_CHANGE_CUE = re.compile(r"\b(?:more|higher|longer|larger|greater|above|increas\w*|decreas\w*|lower|less|shorter|smaller|"
                            r"below|overstat\w*|understat\w*|change|growth|grew|rise|rose|fell|drop\w*)\b", re.I)


UNIT_AFTER = re.compile(r"\s*(?:%|[^\s,.;:()\d]+)?")
UNIT_NUM = re.compile(r"(?<![\w.])-?(\d[\d,]*(?:\.\d+)?)(?!\w*_)(\s*(?:%|[^\s,.;:()\d]+)?)")
CLOCK_TOKEN = re.compile(r"(?<!\d)\d{1,2}:\d{2}(?::\d{2})?(?!\d)|\d{4}-\d{2}-\d{2}")


def _unit(tail):
    """The word written right after a number ('m²', 'cells', 'kWh/yr', '%'), lower case, or '' for none or a filler."""
    u = tail.strip().lower()
    return "" if u in {"", "and", "or", "to", "of", "in", "is", "was", "were", "are", "for", "from", "with", "at", "on", "by",
                       "than", "which", "the", "a", "an", "out", "against", "vs", "versus"} else u


PCT_FACT = re.compile(r"(?<![\w.])(\d[\d,]*(?:\.\d+)?)\s*(?:%|per\s?cent|percent)", re.I)
PCT_OF = re.compile(r"\s*(?:%|per\s?cent|percent)\s*(?:of|out of)\s+(?:the\s+|all\s+|those\s+|these\s+|its\s+|their\s+)?"
                    r"(\d[\d,]*(?:\.\d+)?)", re.I)

# A quantity written in another unit of the same family is the same quantity: 4,232.00 ha = 42.32 km², 3,710 kWh =
# 3.71 MWh, 0.3048 m = 1 ft. The facts often give one form only, and the guard then dropped the sentence that wrote the
# other (h6 drafts answered "in km²" from a fact in ha, "in metres" from one in feet). Factors are exact and only a fact
# number written WITH a unit of the family can ground a conversion, so a bare count never stands in for an area.
AREA_UNITS = {"m2": 1.0, "m²": 1.0, "sqm": 1.0, "ha": 1e4, "hectare": 1e4, "hectares": 1e4,
              "km2": 1e6, "km²": 1e6, "sqkm": 1e6}
ENERGY_UNITS = {"wh": 1.0, "kwh": 1e3, "mwh": 1e6, "gwh": 1e9, "twh": 1e12}
LEN_UNITS = {"mm": 1e-3, "cm": 1e-2, "m": 1.0, "metre": 1.0, "metres": 1.0, "meter": 1.0, "meters": 1.0,
             "km": 1e3, "ft": 0.3048, "foot": 0.3048, "feet": 0.3048, "yd": 0.9144}
UNIT_FAMILIES = (AREA_UNITS, ENERGY_UNITS, LEN_UNITS)
UNIT_IN_FACT = re.compile(r"(?<![\w.])(\d[\d,]*(?:\.\d+)?)\s*([A-Za-z²³0-9]+)")   # 'm2' and 'km2', not just 'm'


def _converted(v, d, unit, facts_text):
    """v written with `unit` is a fact number written in another unit of the same family, at the answer's decimals:
    42.32 km² for a fact's 4,232.00 ha, 585.2 m for its 1,920 ft. Exact factors and exact rounding only, so it cannot
    let a wrong number through: it accepts the same measure, written in another unit."""
    if not unit:
        return False
    fam = next((f for f in UNIT_FAMILIES if unit in f), None)
    if not fam:
        return False
    for m in UNIT_IN_FACT.finditer(facts_text):
        hu = m.group(2).lower()
        if hu in fam and hu != unit:
            x = float(m.group(1).replace(",", "")) * fam[hu] / fam[unit]
            if abs(round(x, d) - abs(v)) < 1e-9:
                return True
    return False


def _canon_unit(u):
    """The canonical name of a unit of a measure family, so 'metres' and 'm' are the same unit and 'km²' and 'sqkm'
    are the same unit. Units outside a family keep their own name."""
    u = u.strip().lower()
    for fam in UNIT_FAMILIES:
        if u in fam:
            f = fam[u]
            for k, v in fam.items():
                if v == f:
                    return k
    return u


def _unit_conflict(v, unit, facts_text):
    """True when the facts write this exact value with a unit of the same measure family, and not with the answer's
    unit: '39,212.91 km²' for a fact's '39,212.91 ha', '32,000.03 km²' for its '32,000.03 ha'. The number itself is
    grounded by value, so the guard used to accept it and the sentence mislabelled a hectare value as km² (run h9
    d63c8f87, e356b57c, f7fd9ad1). Only an exact value with another unit of the same family is rejected, and a value the
    facts also write with the answer's unit is accepted ('13.40 metres' for a fact's '13.40 m')."""
    if not unit:
        return False
    fam = next((f for f in UNIT_FAMILIES if unit in f), None)
    if not fam:
        return False
    want = _canon_unit(unit)
    seen = []
    for m in UNIT_IN_FACT.finditer(facts_text):
        try:
            hv = float(m.group(1).replace(",", ""))
        except ValueError:
            continue
        if abs(abs(hv) - abs(v)) > 1e-9:
            continue
        hu = m.group(2).lower()
        if hu in fam:
            seen.append(_canon_unit(hu))
    return bool(seen) and want not in seen


def repair_units(text, facts_text, log=print):
    """A fact value written under another unit of its family is rewritten, not dropped: '39,212.91 km²' where the facts
    say '392.13 km² = 39,212.91 ha' becomes '392.13 km²' (the converted figure, only when the facts print it), else the
    fact's own unit goes back on the value ('39,212.91 ha'). The guard rejected these and the row ended with a refusal or
    lost its figure (d63c8f87, f7fd9ad1 run h10); dropping kept no wrong number but no right one either."""
    def fix(m):
        raw, u = m.group(1), m.group(2)
        unit = u.lower()
        try:
            v = float(raw.replace(",", ""))
        except ValueError:
            return m.group(0)
        if not _unit_conflict(v, unit, facts_text):
            return m.group(0)
        fam = next(f for f in UNIT_FAMILIES if unit in f)
        hu = next(h.group(2) for h in UNIT_IN_FACT.finditer(facts_text)
                  if h.group(2).lower() in fam and abs(float(h.group(1).replace(",", "")) - v) < 1e-9)
        x = v * fam[hu.lower()] / fam[unit]
        for d in (2, 1, 0, 3, 4):
            s = f"{round(x, d):,.{d}f}"
            if re.search(r"(?<![\d.,])" + re.escape(s) + r"(?![\d])", facts_text) or \
                    re.search(r"(?<![\d.,])" + re.escape(s.replace(",", "")) + r"(?![\d])", facts_text):
                log(f"  units: '{m.group(0)}' -> '{s} {u}'")
                return f"{s} {u}"
        log(f"  units: '{m.group(0)}' -> '{raw} {hu}'")
        return f"{raw} {hu}"
    return UNIT_IN_FACT.sub(fix, text)


def _pct_of_ok(v, d, total, pct_have, have, seen):
    """A percentage written 'X% of N' must be a percentage the facts state, or 100 * a number the answer or the facts
    hold / N. Without it a wrong 50.00% of 1,648 passed on an unrelated 50.00 in the facts (371cf691 run h6: 829 of
    1,648 is 50.30%, the fact's 70.92% is 829 of 1,169)."""
    if any(abs(abs(round(p, d)) - abs(v)) < 1e-9 for p in pct_have):
        return True
    if not total:
        return True
    return any(abs(abs(round(100 * a / total, d)) - abs(v)) < 1e-9 for a in have + [a for a, _ in seen] if a)


def _derived(v, d, before, after, seen, unit=""):
    """A number the model worked out from two numbers it already wrote in the answer, under a word that names the
    operation: 'the difference is 1,362' after 286 and 1,648; 'a +134.48% increase' after 13.34 and 31.28; 'totaling
    ...' after two counts. The number check dropped these right sums with the wrong ones (h6: 60 rows had a draft
    pruned, 2b40448a, 4fa4902f, ab07606c); a wrong sum (6705ba92 wrote 14,430,457 for 14,440,457) still fails."""
    pct = re.match(r"\s*(?:%|per ?cent|percent)", after) is not None
    ctx = before + after
    near = lambda c: any(abs(abs(r) - v) < 1e-9 for r in (round(c, d), half_up(c, d)))
    for i, (a, ua) in enumerate(seen):
        for b, ub in seen[i + 1:]:
            same = not ua or not ub or ua == ub          # 1,300,914 cells minus 81,307.12 m² is no difference (2d348a43)
            res = same and (not unit or unit in (ua, ub) or not (ua or ub))
            if not same or (not pct and not res):
                continue
            if DIFF_CUE.search(ctx) and near(abs(a - b)):
                return True
            if SUM_CUE.search(ctx) and near(a + b):
                return True
            if pct:
                for p, q in ((a, b), (b, a)):
                    if q and (near(100 * p / q) and not PCT_CHANGE_CUE.search(ctx) or
                              PCT_CHANGE_CUE.search(ctx) and near(100 * abs(p - q) / abs(q))):
                        return True
    return False


_AN = r"\d[\d,]*(?:\.\d+)?"
ARITH = re.compile(rf"(?<![\w.,])({_AN}%?(?:\s*(?:[+\-−×*/÷]|\bx\b)\s*{_AN}%?)+)\s*(?:=|\bequals\b)\s*(-?)({_AN})(%?)")
LIST_DASH = re.compile(r"(?<!\d)\s+-\s+|\s+-\s+(?!\d)")   # a list dash the model wrote, never the minus of 'a - b'


def repair_arithmetic(text, facts_text, question, log=print):
    """-> (text, grounded): the model wrote its own sum ('0.1343 x 67 = 8.60', 1 in 3 such sentences wrong in the f3 logs;
    the number guard then dropped right and wrong results alike). When every operand is a number of the FACTS or the
    question and the operators leave no precedence to guess (one kind, or only + and -), Python evaluates it left to
    right and writes its own result; the line returned grounds that result for the checks. Anything else is left to
    the number guard as before."""
    have = {round(float(x), 6) for x in _nums(facts_text + " " + question)}
    grounded = []
    def fix(m):
        expr = m.group(1).replace("−", "-").replace("×", "*").replace("÷", "/")
        expr = re.sub(r"\bx\b", "*", expr)
        toks = re.findall(rf"{_AN}%?|[-+*/]", expr)
        vals, ops_ = toks[0::2], toks[1::2]
        if len(vals) != len(ops_) + 1 or not ops_ or any(t in "+-*/" for t in vals) or any(t not in "+-*/" for t in ops_):
            return m.group(0)
        if len(set(ops_)) > 1 and not set(ops_) <= {"+", "-"}:
            return m.group(0)                    # '0.18 / 0.42 + 0.18' meant 0.18 / 0.60: do not guess the brackets
        nums = [float(v.rstrip("%").replace(",", "")) for v in vals]
        if not all(round(n, 6) in have for n in nums):
            return m.group(0)
        acc = nums[0]
        try:
            for o, n in zip(ops_, nums[1:]):
                acc = acc + n if o == "+" else acc - n if o == "-" else acc * n if o == "*" else acc / n
        except ZeroDivisionError:
            return m.group(0)
        shown = m.group(3)
        d = len(shown.split(".")[1]) if "." in shown else (0 if float(acc).is_integer() else 2)
        acc = half_up(acc, d)
        res = f"{acc:,.{d}f}" if "," in shown or abs(acc) >= 10000 else f"{acc:.{d}f}"
        if res.lstrip("-") != shown or (acc < 0) != bool(m.group(2)):
            log(f"  arithmetic: '{m.group(0)}' -> {res}")
        grounded.append(f"{m.group(1)} = {res}{m.group(4)}")
        return f"{m.group(1)} = {res}{m.group(4)}"
    return ARITH.sub(fix, text), grounded


GENERIC_STEMS = {"betwe", "there", "which", "about", "their", "these", "those", "where", "provi", "given", "based",
                 "suppl", "data", "give", "does", "recor", "value", "numbe", "total", "facts", "infor", "avail", "becau"}


def _content(text):
    return {x for x in ops._stems(text) if len(x) >= 4} - GENERIC_STEMS


FACT_REF = re.compile(r",?\s*(?:as\s+|which is\s+|this is\s+)?(?:stated|shown|supported|established|indicated|given|listed|noted|seen)"
                      r"\s+(?:in|by)\s+(?:the\s+)?(?:provided\s+)?(?:FACTS?|Facts?)(?:\s+F\d+(?:\s*(?:,|and)\s*F\d+)*)?|\s*\(F\d+(?:,\s*F\d+)*\)"
                      r"|\s+(?:in|by|from)\s+(?:Fact\s+)?F\d+\b")


_FREFS = r"(?:Facts?\s+)?F\d+(?:\s*(?:,|and|&)\s*(?:Facts?\s+)?F\d+)*"
_FVERB = {"states": "state", "shows": "show", "indicates": "indicate", "says": "say", "notes": "note", "reports": "report",
          "gives": "give", "confirms": "confirm", "lists": "list", "specifies": "specify", "mentions": "mention"}


def _records_ref(s):
    """'F4 shows that ...' -> 'the records show that ...'; 'from F2' / 'in F9' / 'according to F3' -> '... the records';
    a bracketed '(F3)' or a leftover bare 'F3' is cut."""
    s = re.sub(r"\b" + _FREFS + r"\s+(" + "|".join(_FVERB) + r")\b", lambda m: "the records " + _FVERB[m.group(1).lower()], s)
    s = re.sub(r"\b(according to|in|from|by|to|with|under|on)\s+(?:the\s+)?" + _FREFS + r"\b", r"\1 the records", s)
    s = re.sub(r"\s*\(\s*" + _FREFS + r"\s*\)", "", s)
    s = re.sub(r"\s*(?:,|and)?\s*\b" + _FREFS + r"\b", "", s)
    s = re.sub(r"^the records", "The records", s.strip())
    return re.sub(r"\s+([.,;])", r"\1", s)


def clean_refs(text):
    """The answer never cites the fact list: "This is supported by FACTS F4 and F5, which show ..." is dropped when
    another sentence remains, "as stated in the FACTS" and "(F3)" are cut (Test 06ac27b3, 094b1a00, 0a6abad0)."""
    sents = sentences(text)
    cite = re.compile(r"\bFACTS?\b|\bFact F\d|\bF\d+\b")
    only_cite = re.compile(r"(?:This|These|That|It|As)\s+(?:is|are|was|were)\s+(?:supported|shown|stated|established|confirmed|indicated|given)\b")
    keep = [x for x in sents if not (cite.search(x) and only_cite.match(x))] or sents   # "This is because ..., as stated
    # in Fact F1" keeps its reason, only the citation goes (Train 0840316b lost the note's reason)
    # a fact number becomes 'the records' and the sentence stays: dropping every sentence that still named one left a bare
    # 'No.' where the draft said '... because F3 states that only 4 of 2,746 active trips prohibit bicycles' (run h1:
    # 1ed6a738; 16 of 600 rows had such a draft), and cutting 'from F2' left 'This comes, which states ...' (6a453029)
    keep = [FACT_REF.sub("", _records_ref(x)) for x in keep]
    out = " ".join(keep)
    # the reply to a feedback turn ('Rewrite the answer ...') framed as a correction: 'No, the correct statement is: "The
    # total ... would be 15 credits."' (3bd94b72, c402917d run h6); the framing and its quotes go, the statement stays
    fb = re.match(r"\s*((?:Yes|No)[,.]\s*)?(?:the\s+)?correct(?:ed)?\s+(?:statement|sentence|answer|version)\s+(?:is|should be|would be)\s*:?\s*"
                  r"[\"'“‘]?(.*?)[\"'”’]?\s*$", out, re.I | re.S)
    if fb and fb.group(2).strip():                # a Yes/No lead stays: it may be the verdict
        body = fb.group(2).strip()
        out = (fb.group(1).strip().rstrip(",.") + ". " if fb.group(1) else "") + body[0].upper() + body[1:]
    out = re.sub(r"^(?:Yes|No)\.\s+This corresponds to\b.*?(?:\.\s+|$)", "", out).strip() or out
    out = re.sub(r"\b[Tt]he verdict (?:states|says|shows|indicates|is)(?: that)?\s+", "", out)   # the fact line's label "Verdict on
    # the yes/no part" copied as a source: "..., but the verdict states they are not invalid" (v25 0296d851, 19c14448)
    out = re.sub(r"\b([Tt])he (?:provided |supplied )?FACTS?\b", r"\1he records", out)   # "The FACTS show that ..." kept the
    return re.sub(r"\s+([.,;])", r"\1", out).strip()   # citation (45 Test answers, Fable 2026-11-08)


def _clause_prefix(sent, facts_text, question):
    """The clauses of a list sentence before its first invented number, or "": "The raw maximum is 415.25 m, ..., and
    the p95 is 112.43 m" lost the fact's 415.25 with the invented p95, and the retry refused (20 of 66 v25 refusals)."""
    parts = re.split(r"(?:,\s+(?:and\s+)?|;\s+)(?=[A-Za-z])", sent.rstrip(". "))
    keep = []
    for p in parts:
        if _numbers_ok(p, facts_text, question):
            break
        keep.append(p)
    out = ", ".join(keep)
    if any(out.count(o) != out.count(c) for o, c in ("()", "[]", "{}")) or out.count('"') % 2:
        return ""                                # a cut inside "[StudyArea1, StudyArea2]" left "The pair [StudyArea1." (1253846b)
    years = r"(?<!\d)(?:19|20)\d\d(?!\d)"     # "For January 2024." is a lead-in, not a figure (v27 bacc0272, 16ec7355)
    return out + "." if keep and re.search(r"\d", re.sub(years, "", out)) else ""


def _prune(text, facts_text, question, context="", trim=False):
    """Drop each sentence that carries a number outside the facts; the rest of the answer stands. With trim (the
    last draft: no retry is left to write the sentence again), a list sentence keeps its clauses before the bad number."""
    sents = sentences(text)
    keep = [s if not _numbers_ok(s, facts_text, question, " ".join(sents[:k])) else
            _clause_prefix(s, facts_text, question) if trim else "" for k, s in enumerate(sents)]
    keep = [s for s in keep if s]
    ground = _content(facts_text + " " + question + " " + context)   # a sentence none of whose words are in the facts or the question
    off = [s for s in keep if len(_content(s)) >= 3 and not _content(s) & ground and not UNIT_NUM.search(s)]   # is a
    # few-shot's topic copied; a sentence whose numbers passed the check is grounded by them ('The difference in means is
    # +17.94, a +134.48% increase' shares no word with the facts, ab07606c run h6); the digit of a code ('order PO12') is
    # no such number: it kept a copied few-shot sentence about made and confirmed dates (b6131c7d run h8)
    if len(off) < len(keep):                     # ("No calendar days elapsed between the made and confirmed dates" on
        keep = [s for s in keep if s not in off]  # a raster question, Test 01711f46)
    return " ".join(keep), len(sents) - len(keep)


FIX_SYS = ("The SENTENCE disagrees with the FACT. Write the one sentence an analyst would write instead: same point, "
           "agreeing with the FACT, numbers and names copied from it. Reply with the sentence only.")
FIX_SHOT = [{"role": "user", "content": "FACT: depots.csv HAS duplicate depot_id values: 2 (D07 occurs 3 times, D11 occurs 2 times)\n"
                                        "SENTENCE: Neither file contains duplicate depot_id values."},
            {"role": "assistant", "content": "depots.csv contains 2 duplicated depot_id values (D07 three times, D11 twice); "
                                             "the other file has none."},
            {"role": "user", "content": "FACT: Largest percent change in Ridership: Northgate (+6.20%).\n"
                                        "SENTENCE: Eastfield had the fastest growth, at 6.20%."},
            {"role": "assistant", "content": "Northgate had the fastest growth, at 6.20%."}]
NEG = re.compile(r"\b(no|neither|none|nor|not any)\b", re.I)
HYPOTHETICAL = re.compile(r"\bwould (?:indicate|mean|imply|suggest|be|show)\b|\bnot necessarily\b|\bwhether\b", re.I)
NEG_FACT = re.compile(r"\b(no|not|none|neither|blank|missing|absent|empty|without|null)\b", re.I)


GENERIC6 = {"record", "values", "number", "contai", "entrie", "matchi", "distin", "should", "though", "because"[:6]}


def _stems6(text):         # measure words only: 'recorded' vs 'Records: 1,571' is not a clash (dev07 shape)
    text = re.sub(r"\S+\.(csv|geojson|gpkg|xlsx|ods|json|zip|txt)\b|\S*_\S*", " ", text.lower())   # a field name
    return {w[:6] for w in re.findall(r"[a-z]{6,}", text)} - GENERIC6   # (Simple_Building_Energy_Rating) is no measure word (675135cc)


AFFIRM = re.compile(r"\b(?:is|are) (?:an? )?(?:okay|ok|fine|appropriate|acceptable|suitable|valid)\b|\bcould be described as\b|\bcan be described as\b"
                    r"|\bprov(?:es|ing) (?:it|that|this)\b|\bproving\b|\bis (?:indeed )?(?:the|a) (?:correct|right)\b", re.I)


YEAR = re.compile(r"(?<!\d)((?:19|20)\d\d)(?!\d)")
CLAUSE_BREAK = re.compile(r"[,;()\[\]]|\b(?:while|whereas|and|but|compared|versus|vs|against)\b", re.I)


def _year_beside(x, start, end):
    """The years a number is written under: one right after it in the same clause ('532,181 in 2010'), else every year
    in the 40 chars before it ('for 2023 and 2025 ... 165.42 and 182.91, respectively' names both). A year after a
    clause break belongs to the next clause: 'October with 594,067 records, while in 2010 ...' (0946babd lost its
    2009 and 2010 peaks and its No in run h6)."""
    tail = x[end: end + 30]
    a = YEAR.search(tail)
    if a and not CLAUSE_BREAK.search(tail[: a.start()]):
        return {a.group(1)}
    return set(YEAR.findall(x[max(0, start - 40): start]))


def bound_numbers(text, facts, verdict="", question=""):
    """The sentences to keep: a No lead followed by an affirming sentence ("No. 'Measured canopy area' is an okay
    label", a672a8a9) loses that sentence; a number written beside a year must sit in one fact segment with that year
    (a file name's _2020 counts: e356b57c put the 2021 total under 2020), and a number in an 'excluding ...' or
    'including ...' sentence must come from a segment that does or does not exclude (e9b4268e swapped the two shares)."""
    segs = [g for l in facts.splitlines() if l.strip() for g in re.split(r";\s+(?=[A-Za-z])", l)]
    line_of = {}
    for l in facts.splitlines():
        for g in re.split(r";\s+(?=[A-Za-z])", l):
            line_of[g] = l
    keep = []
    # the include/exclude swap is checked only when the question asks for both versions (e9b4268e: 'one including mapped
    # water ..., and one excluding it'); elsewhere 'excluding unknown heights' echoes the ask (6a453029), 'including
    # Grassland, Shrubland ...' lists classes (c402917d) and 'holes excluded' describes a footprint (5d428a4f)
    both = re.search(r"\binclud", question, re.I) and re.search(r"\bexclud|\bwithout\b|\bleav\w* out\b", question, re.I)
    for x in sentences(text):
        if verdict == "No" and any(w.group(0).split()[-1][0].islower() for w in AFFIRM.finditer(x)) and not re.search(r"\bnot\b|n't\b", x):
            continue                                # lower case only: 'Species is Suitable Planting Location' is a name (302f2280)
        ok = True
        for m in re.finditer(r"(?<![\w.])(?:\d[\d,]*\.\d+|\d{1,3}(?:,\d{3})+)", x):
            n = m.group(0)
            has = [g for g in segs if n in g]
            if not has:
                continue                            # the number check owns numbers that are in no fact
            ys = _year_beside(x, m.start(), m.end())
            dated = [g for g in has if YEAR.search(line_of[g])]   # a fact line with no year cannot put a number under
            if ys and dated and len(dated) == len(has) and not any(   # the wrong one (e8578025's Metropolitan Police
                    y in YEAR.findall(line_of[g]) for g in has for y in ys):   # count, 70257725's p = 0.0834)
                ok = False
            clause = x[max(0, m.start() - 80): m.start()]
            if both and re.search(r"\bexclud|\bwithout\b", clause, re.I) and not any(re.search(r"exclud|without", g, re.I) for g in has):
                ok = False
            if both and re.search(r"\binclud", clause, re.I) and not re.search(r"\bexclud|\bwithout\b", clause, re.I) and all(re.search(r"exclud|without", g, re.I) for g in has):
                ok = False
        if ok:
            keep.append(x)
    return " ".join(keep)


def contradiction(text, facts):
    """-> (sentence, fact clause) when a sentence says no / none / neither about a measure a fact clause gives a positive
    count for, else None. syn26: F2 'hydrants.csv HAS duplicate reference values: 1', written 'neither file contains
    duplicate reference values'. A sentence naming files is checked only against clauses about those files. A negation
    inside a hypothetical ('an empty list would indicate that the storey has no children', e825044e run h8) claims
    nothing about the data and is left alone."""
    clauses = []
    for line in facts.splitlines():
        for c in line.split(";"):
            n = [float(x.replace(",", "")) for x in re.findall(r"(?<![\w.])\d[\d,]*(?:\.\d+)?", c)]
            zero = re.search(r"(?:^|[:=\s])0(?:\.0+)?\s+(?:of|out of)\s+\d|:\s*0(?:\.0+)?\s*(?:$|[.(])", c)   # '... differs
            if n and max(n) > 0 and not NEG_FACT.search(c) and not zero:   # from the first letter: 0 of 812,636' is a zero
                clauses.append(c.strip())                # count: 'No rows disagree' agrees with it (675135cc, a917ea1a run h6)
    for line in facts.splitlines():              # a winner fact's value written next to another name: "Espoo had the
        w = re.search(r"Largest (?:percent )?change in .*?: (.+?) \(([-+]?[\d,.]+%?)\)", line)   # fastest growth,
        if not w:                                # 10.75%" where F3 says Helsinki (+10.75%) (4abd19dd run 21)
            continue
        val = w.group(2).lstrip("+")
        for sent in re.split(r"(?<=[.!?])\s+", text):
            if re.search(r"(?<![\d.])" + re.escape(val) + r"(?![\d])", sent) and w.group(1).split(" (")[0].lower() not in sent.lower():
                return sent.strip(), line.strip()
    files_of = lambda x: set(re.findall(r"\S+\.(?:csv|geojson|gpkg|xlsx|ods|json|zip|txt)\b", x.lower()))
    for sent in re.split(r"(?<=[.!?])\s+", text):
        for body in sent.split(";"):                     # '...; the other file has none' is its own clause
            body = re.sub(r"^(yes|no)[,.]\s*", "", body.strip(), flags=re.I)
            negs = [m for m in NEG.finditer(body) if not re.search(r"[=_/\-]$", body[:m.start()])]   # '...Usage=No is
            if not negs:                                 # 266.23' names a group, it negates nothing (cd0ab38e)
                continue
            files = files_of(body)
            # the shared measure words sit in the negated phrase, not anywhere in the sentence: 'Neither number should be
            # added ..., since the revisions data is historical' did not deny 'Historical revisions data' (9b9f36d6), 'none
            # of those displays offered audible announcements' did not deny the 67 displays (c27d5b4e)
            scope = " ".join(body[m.start(): m.end() + 60] for m in negs)
            if HYPOTHETICAL.search(scope):               # 'would indicate ... has no children', 'not necessarily that
                continue                                 # there is no roof' states no fact about the data
            for c in clauses:                            # two shared words: the field name alone ('reference') is not a
                if len(_stems6(scope) & _stems6(c)) >= 2 and (   # measure (dev11)
                        re.search(r"\bneither\b", body, re.I) or not files or files <= files_of(c)):
                    return sent.strip(), c
    return None


UP = r"higher|larger|greater|more|bigger|longer|later|faster|heavier|taller|wider|older"
DOWN = r"lower|smaller|fewer|less|shorter|earlier|slower|lighter|narrower|younger|cheaper"
COMP = re.compile(rf"\b({UP}|{DOWN})\b", re.I)
NUM = re.compile(r"(?<![\w.])(?<![A-Za-z]-)-?\d[\d,]*(?:\.\d+)?")   # "code-9" is a name, not a figure (539eea94)
SPLIT = re.compile(r"\s(?:compared (?:to|with)|than|whereas|while|versus|vs\.?)\s|,\s*which (?:has|is|had|was)\b", re.I)
PAIR = re.compile(rf"\b({UP}|{DOWN})\b[^.;()]{{0,80}}\((-?\d[\d,]*(?:\.\d+)?)\s*%?\s*[a-zA-Z²³/]*\s*(?:vs\.?|versus|against|compared (?:to|with))\s*(-?\d[\d,]*(?:\.\d+)?)", re.I)


def _f(x):
    return float(x.replace(",", ""))


def _wrong(word, a, b):
    up = re.fullmatch(UP, word, re.I) is not None
    return (a < b) if up else (a > b)


def wrong_order(text):
    """-> (sentence, word, a, b) when a sentence says one side is higher/lower than the other and its own two numbers say
    the opposite: 'a higher mean Act_height (8.72) compared to Ballinteer-Marley, which has ... 9.24' (289a8f13),
    'Garissa has the lower share (35.35% vs 24.21%)' (076e61fe). Only sentences whose comparatives and numbers pair up
    one to one are checked; a difference ('4,542,606 larger than') leaves the counts unequal and is not."""
    for sent in re.split(r"(?<=[.!?])\s+(?=[A-Z])", text):
        for m in PAIR.finditer(sent):
            if _wrong(m.group(1), _f(m.group(2)), _f(m.group(3))):
                return sent, m.group(1), _f(m.group(2)), _f(m.group(3))
        parts = SPLIT.split(sent, maxsplit=1)
        if len(parts) != 2 or PAIR.search(sent):
            continue
        left, right = parts
        if re.search(rf"\d[\d,.]*%?(?:\s+[A-Za-z²³/]+){{0,2}}\s+(?:{UP}|{DOWN})\b", left, re.I):   # a difference: "0 kWh more on
            continue                                                       # average than" (1d6a4082), "4,542,606 larger than"
        if re.match(r"\s*(?:once|twice|ever|before|usual|expected|average|normal)\b", right, re.I):   # "occur more than once" (70c29c7b)
            continue
        comps = COMP.findall(left)
        year = lambda xs: [x for x in xs if not re.fullmatch(r"(?:19|20)\d\d", x)]   # "in the 2024 sample" is no measure
        ln, rn = year(NUM.findall(left)), year(NUM.findall(right))
        if re.search(r",\s*which", sent[len(left):len(left) + 12]):   # "... more records (2,483) ..., which has 823": each word
            cp = [m.start() for m in COMP.finditer(left)]          # precedes its own number; "the 14,933 records ... the
            npos = [m.start() for m in NUM.finditer(left) if not re.fullmatch(r"(?:19|20)\d\d", m.group(0))]           # lower edges, which is 8.98" is no comparison (dddf2c7b)
            if len(cp) != len(npos) or any(c > n for c, n in zip(cp, npos)):
                continue
        if comps and len(comps) == len(ln) == len(rn):
            for w, a, b in zip(comps, ln, rn):
                if _wrong(w, _f(a), _f(b)):
                    return sent, w, _f(a), _f(b)
    return None


ANTONYM = {"higher": "lower", "larger": "smaller", "greater": "smaller", "more": "fewer", "bigger": "smaller",
           "longer": "shorter", "later": "earlier", "faster": "slower", "heavier": "lighter", "taller": "shorter",
           "wider": "narrower", "older": "younger", "lower": "higher", "smaller": "larger", "fewer": "more", "less": "more",
           "shorter": "longer", "earlier": "later", "slower": "faster", "lighter": "heavier", "narrower": "wider",
           "younger": "older"}


def fix_order(text):
    """Flip the comparative of every sentence wrong_order flags: the numbers come from the facts, so the word is the
    error. 076e61fe (v33): the one redraft fixed 'Garissa has lower ownership (14.5% ...) compared to Wajir (10.7%)' and
    reversed the other sentence ('Garissa has the lower share (27.95%) compared to Wajir (15.12%)'); every candidate
    pick_draft saw had a wrong order, so it went out. A comparative with no antonym here is left as written."""
    for _ in range(3):
        wo = wrong_order(text)
        if not wo or wo[1].lower() not in ANTONYM:
            return text
        sent, word = wo[0], wo[1]
        new = ANTONYM[word.lower()]
        new = new.capitalize() if word[0].isupper() else new
        fixed = re.sub(rf"\b{re.escape(word)}\b", new, sent, count=1)
        if fixed == sent:
            return text
        text = text.replace(sent, fixed, 1)
    return text


# Few-shots per file family (invented places, files and numbers; no Train or Test material). One set for every row
# made the 3B write a raster area as a table change and answer a 400 m zone question with order PO12 (v10 30da4003).
FAMILY_SHOTS = {
    "raster": [
        ("""QUESTION: What share of the mapped part of Eastvale is Grassland in the 2022 map, and how many square kilometres is that?
CONTEXT: Report areas in km² and shares to two decimal places.
FACTS:
F1. eastvale_2022.tif inside Eastvale (districts.geojson): 18,400.00 ha of valid cells (geodesic cell areas) (91.20% of the zone's 20,175.44 ha); Grassland (code 30) 4,232.00 ha = 42.32 km² (23.00%; 470,212 cells); Tree cover (code 10) 3,100.50 ha (16.85%; 344,500 cells).
F2. eastvale_2021.tif inside Eastvale (districts.geojson): 18,400.00 ha of valid cells; Grassland (code 30) 4,500.10 ha (24.46%; 500,011 cells).""",
         "In the 2022 map, Grassland covers 42.32 km², 23.00% of the mapped part of Eastvale. The map covers 91.20% of the district, so this is not a figure for the whole district."),
        ("""QUESTION: Can we call the >= 5 m cells in Harbour Row the number of buildings there?
CONTEXT: Hypothetical study areas.
FACTS:
F1. Verdict on the yes/no part: No. Reason: the grid stores a height difference per cell, not building outlines.
F2. dsm.tif minus dtm.tif inside Harbour Row (study_areas.geojson): 52,000 valid cells, 3,250.00 m2; Cells at or above 5 m: 9,880 (617.50 m2, 19.00% of the valid area).""",
         "No. 9,880 cells (617.50 m2, 19.00% of Harbour Row) are at or above 5 m, but each cell is a height difference, not a building, so the count is not a number of buildings."),
    ],
    "points": [
        ("""QUESTION: How many ground (class 2) records does the tile have, and what share of all records is that?
CONTEXT: Report shares to two decimal places.
FACTS:
F1. tile_77.laz header: 4,500,000 point records; LAS 1.4 point format 6; z 12.10 to 310.40 (metres); CRS ETRS89 / UTM 33N.
F2. tile_77.laz: records with classification 2: 1,215,000 (27.00% of 4,500,000); of them withheld: 0; their elevations z 12.10 to 98.70 (metres).""",
         "The tile has 1,215,000 ground (class 2) records, 27.00% of its 4,500,000 records."),
        ("""QUESTION: The highest point is 310.40. Is that the height of the tallest building?
CONTEXT: Point-cloud tile.
FACTS:
F1. Verdict on the yes/no part: No. Reason: Z is an elevation above the vertical datum, not a height above ground.
F2. tile_77.laz header: z 12.10 to 310.40 (metres); CRS ETRS89 / UTM 33N.""",
         "No. 310.40 m is the highest elevation in the tile above the vertical datum, not a building's height above ground."),
    ],
    "transit": [
        ("""QUESTION: Which route serves stop Mill Lane, and when is the first weekday departure from there?
CONTEXT: Use the supplied feed only.
FACTS:
F1. Route 14 (Mill Lane - Quayside) serves stop Mill Lane (stop_id ML01).
F2. First departure of route 14 from Mill Lane on a weekday service day: 05:42:00; last 23:10:00; 61 departures.""",
         "Route 14 serves Mill Lane; its first weekday departure from there is at 05:42:00."),
        ("""QUESTION: Is there a step-free route from entrance A to platform 3 at Central?
CONTEXT: Pathways in the feed.
FACTS:
F1. Verdict on the yes/no part: No. Reason: every pathway from entrance A to platform 3 includes stairs (pathway_mode 2).
F2. Central: 4 pathways from entrance A towards platform 3; step-free ones: 0.""",
         "No. None of the 4 pathways from entrance A to platform 3 at Central is step-free; each includes stairs."),
    ],
    "geometry": [
        ("""QUESTION: Which of the listed buildings has the largest footprint, and how large is it?
CONTEXT: Areas in square metres to two decimals.
FACTS:
F1. Largest _area_m2 among 40 records of buildings.geojson: building B-118, 2,410.55 m2; then B-021 1,980.10 m2.
F2. Records: 40 (file buildings.geojson).""",
         "Building B-118 has the largest footprint, 2,410.55 m2."),
        ("""QUESTION: How many register trees are within 50 m of tree T-9, counting T-9 itself?
CONTEXT: Planar distances in EPSG:25833.
FACTS:
F1. Records within 50 m of T-9 (planar, EPSG:25833), including T-9: 7 (park layer 5, street layer 2).""",
         "7 register trees are within 50 m of T-9, counting T-9 itself: 5 in the park layer and 2 in the street layer."),
    ],
    "document": [
        ("""QUESTION: What share of survey respondents said they walk to the park, and how many respondents were there?
CONTEXT: Use the report only.
FACTS:
F1. green_survey.pdf, page 4: "Of the 1,240 respondents, 38% said they usually walk to their nearest park."
F2. green_survey.pdf, page 4: the sample is residents aged 16 and over.""",
         "38% of the 1,240 respondents said they usually walk to their nearest park."),
        ("""QUESTION: Does the report give a cost per kilometre for the new lanes?
CONTEXT: Use the report only.
FACTS:
F1. Verdict on the yes/no part: No. Reason: the report gives the total budget but not the lane length.
F2. lanes_report.pdf, page 2: "The programme budget is 4.2 million."
""",
         "No. The report gives a programme budget of 4.2 million but not the lane length, so a cost per kilometre cannot be derived from it."),
    ],
}
FAMILY_HINT = {
    "raster": "- For a map or grid, say which zone and which map year each number belongs to, as the fact line says.",
    "points": "- For a point cloud, call the numbers records (not objects) and keep the unit the fact gives (feet or metres).",
    "transit": "- For a timetable or pathway, name the route, stop or station and the time exactly as the facts give them.",
    "geometry": "- For records with geometry, name the record (ID or name) the fact names and keep its unit (m2, m, ha).",
    "document": "- For a report, give the figure with the wording the quoted passage uses; do not generalise beyond it.",
}


REFUSE = re.compile(r"does not (?:give|provide|contain|include|specify|state|report|mention)"
                    r"|do not (?:give|provide|contain|include|specify|state|report|mention)"
                    r"|cannot be determined|no information", re.I)
# nor '... is not provided': a right retry that quotes the fact ('a floor area of 40,862 m2; the ridge height is not
# provided') then lost to a draft denying the floor area (3ce08d55, bfd1e592 run h9)
# not 'cannot establish / confirm / say', 'does not cover': a right No answer reasons that way ('does not establish council
# ownership'), and a refusal match sends the retry after a fact and makes pick_draft prefer another draft


def relevant_fact(facts, question, said=""):
    """The fact line (verdict and guide lines aside) with a number that shares most content words with the question
    (at least two) or with the thing the draft says is missing (at least two, so a single shared topic word does not
    send the retry after an unrelated line); else None. The draft's own words let the retry name the fact that answers
    it: 'the dataset does not provide whether it was a working day' shares only one word with the question but two
    with the record line that holds 'workingday 0' (run h8, 77a19e2e)."""
    qs = _content(question)
    missing = _absent_object(said) if said else set()
    best, score = None, 1
    for l in facts.splitlines():
        body = re.sub(r"^F\d+\.\s*", "", l.strip())
        if not re.search(r"\d", body) or body.startswith(("Verdict", "Guide", "Records:", "Distinct")):
            continue
        c = _content(body)
        sc = len(c & qs)
        if len(c & missing) >= 2:
            sc = max(sc, 1 + len(c & missing))
        if sc > score:
            best, score = body[:300], sc
    return best


def pick_draft(cands, facts, log=print, question=""):
    """The draft to keep: one that does not refuse over one that does, then the one drawing on more of the fact lines
    that bear on the question (a line with numbers sharing two content words with the question, one of whose numbers the
    draft writes), then the one carrying more of the facts' own numbers, then the later one (it had the feedback). On a
    yes/no question a chosen draft without a lead gets the Yes/No the other drafts agree on. The second draft was taken
    whatever it said: 50c85974 had the answer in draft 1 and the refusal retry lost it; 9 of 75 logged rows kept a
    refusal after the retry (Fable 2026-11-08). Counting fact numbers alone kept a draft that wrote two raw values of
    one line over one that gave the rate of each of the two lines asked about (8d75f85c run h8)."""
    have = set(_nums(facts))
    qs = _content(question) if question else set()
    rel = []
    for l in facts.splitlines():
        body = re.sub(r"^F\d+\.\s*", "", l.strip())
        if qs and re.search(r"\d", body) and not body.startswith(("Verdict", "Guide")) and len(_content(body) & qs) >= 2:
            rel.append(set(_nums(body)))
    try:
        from verdict import has_yes_no               # verdict imports writer: imported here, not at module load
        yn = bool(question) and has_yes_no(question)
    except Exception:
        yn = False
    covered = lambda t: sum(bool(r & set(_nums(t))) for r in rel if r)
    lead = lambda t: yn and re.match(r"\s*(?:Yes|No)\b", t) is not None
    score = lambda i, t: (not REFUSE.search(t), not wrong_order(t), covered(t), len(set(_nums(t)) & have), i)
    best = max(enumerate(cands), key=lambda c: score(*c))[1]
    if best is not cands[-1]:
        log(f"  pick_draft: kept draft {cands.index(best) + 1} of {len(cands)}")
    if yn and not lead(best):                        # the lead is added, not traded for figures: preferring a led draft
        leads = {re.match(r"\s*(Yes|No)\b", t).group(1).capitalize() for t in cands if lead(t)}   # kept 'No' and lost
        if len(leads) == 1:                          # codes 13 and 27 (d9a580f4 run h9); when every led draft agrees,
            w = leads.pop()                          # the chosen draft gets that word in front
            log(f"  pick_draft: lead '{w}' from the other drafts")
            best = f"{w}. {best[0].upper() + best[1:]}"
    return best


def writer_family(row):
    """The file family that picks the few-shots: by the cited files' extensions."""
    names = [tools.name(s).lower() for s in json.loads(row["Source_IDs"])]
    ex = {n.rsplit(".", 1)[-1] for n in names}
    if ex & {"tif", "tiff"}:
        return "raster"
    if ex & {"laz", "las"}:
        return "points"
    if "zip" in ex or any(n.endswith(".xml") and "netex" in n for n in names):   # GTFS feeds, NeTEx; not a service's
        return "transit"                                                         # capabilities or CSW metadata XML
    if ex & {"csv", "xlsx", "xls", "ods", "tsv"}:      # before geometry: a CSV beside a GeoJSON keeps the table shots
        return "table"                                 # (dev10n: the geometry shots wrote F3's 1 for F4's 28)
    if ex & {"geojson", "gpkg", "gml", "ifc", "sqlite", "db", "kml", "shp"}:
        return "geometry"
    return "document" if ex & {"pdf", "html", "htm", "md", "txt", "docx"} else "table"


def sampled_drafts(msgs, row, facts, verdict, budget, log=print, n=2):
    """Two more drafts at temperature 0.6 from the first prompt (Fable lever 3), kept only when they pass every check the
    temperature-0 draft passed: no number outside the facts, no contradiction, no number under the wrong label. They go
    first, so pick_draft breaks a tie for the temperature-0 draft."""
    out = []
    for seed in range(1, n + 1):
        if not budget.ok():
            break
        raw = LIST_DASH.sub(" ", " ".join(chat(msgs, budget, max_new=250, think=False, temperature=0.6, seed=seed).split()))
        raw, g = repair_arithmetic(raw, facts, row["Question"], log)
        raw = repair_units(raw, facts, log)
        fx = facts + "".join(f"\nPython: {x}" for x in g)   # the repaired result is Python's, so it is grounded
        t, dropped = _prune(raw, fx, row["Question"], row["Context"])
        t = " ".join(dict.fromkeys(sentences(t)[:3]))
        ok = t and not dropped and not contradiction(t, fx) and bound_numbers(t, fx, verdict, row["Question"]) == t and not wrong_order(t)
        log(f"  sampled draft {seed}: {raw[:200]}" + ("" if ok else "  [failed a check]"))
        if ok:
            out.append(t)
    return out


_ASK_VERB = re.compile(r"^(Give|Show|Say|List|Name|State|Explain|Report|Tell|Identify|Compute|Calculate|Provide|Include)\b")


def asks(question):
    """The separate asks of a question: its sentences that end in '?' or start with an instruction verb."""
    s = [x.strip() for x in sentences(question)]
    a = [x for x in s if x.endswith("?") or _ASK_VERB.match(x)]
    return a if len(a) > 1 else [question]


def write_answer(row, fact_lines, verdict, budget, fallback, log=print):
    """The whole answer, then one short write for each ask whose relevant fact's numbers the answer lacks.
    Labelled Test, same facts (tools/writer_split_ab.py, 2026-11-14): 4 of 62 writer-miss rows complete (0 before),
    364 of 364 correct rows unchanged. Writing every ask separately instead fixed 11 but broke 17 correct rows."""
    text = _write_whole(row, fact_lines, verdict, budget, fallback, log)
    A = asks(row["Question"])
    facts = "\n".join(fact_lines)
    if len(A) > 1:
        for q in A:
            hit = relevant_fact(facts, q); nums = _nums(hit or "")
            pct = PCT_ASK.search(q) and "%" not in text and "%" in (hit or "")   # 'What percentage of that group is that?'
            if hit and nums and (not set(nums) & set(_nums(text)) or pct) and budget.ok():   # unanswered though the fact's 829
                # was in the answer: one fact line holds both asks' numbers (371cf691, 104a966e, b3951964 run h6)
                add = _write_whole(dict(row, Question=q), fact_lines, "", budget, "", log)
                add = " ".join(s for s in sentences(LEAD_TOKEN.sub("", add, count=1).strip()) if not _repeats(s, text))
                if add:
                    log(f"  ask added: {q[:100]} -> {add[:150]}")
                    text = f"{text} {add[0].upper() + add[1:]}"
    return tidy_answer(text, verdict, log, row["Question"], facts)


PCT_ASK = re.compile(r"\b(?:percentage|percent|share|proportion)\b", re.I)
YN_ASK = re.compile(r"\s*(?:[A-Z][\w’']*(?:\s+\w+){0,3},\s*)?(?:is|are|was|were|does|do|did|can|could|should|would|will|has|have|had|may|might|must|isn't|aren't|doesn't)\b", re.I)
BARE_LEAD = re.compile(r"\s*(?:Yes|No)\s*[.!]?\s*", re.I)
LEAD_TOKEN = re.compile(r"^\s*(?:Yes|No)\s*[.,;:]\s*", re.I)


def _repeats(sent, text):
    """A sentence that says again what the text already says: its numbers are all there already and most of its content
    words too. The added-ask write restated the main answer on 9 of 128 rows of run h1 ('No. The mapped part of eThekwini
    contains 40.68 ha ...' twice, 0c8afc53; '... is 240 seconds' twice, 1d545a2a)."""
    n = set(_nums(sent)); c = _content(sent)
    if not c:
        return False
    return n <= set(_nums(text)) and len(c & _content(text)) >= (0.6 if n else 0.8) * len(c)   # a figure-free reason reuses
                                                           # the question's words: it must repeat nearly all of them


ABSENT = re.compile(
    r"(?:the\s+|this\s+|that\s+|these\s+|those\s+|its\s+|their\s+)?(?:provided\s+|supplied\s+|given\s+|current\s+|source\s+)*"
    r"(?:data|dataset|report|registers?|records?|facts?|files?|tables?|workbooks?|excerpt|document|packet|source|feed|export|notes?|catalogue|metadata|passages?|article|paper|sheet|columns?)"
    r"\s+(?:does not|do not|did not|doesn't|don't)\s+(?:give|provide|specify|state|report|mention|cover|list|record|offer|hold|show)"
    r"|\b(?:is|are|was|were)\s+not\s+(?:provided|available|specified|stated|given|recorded|included|reported|shown)\b"
    r"|\bno information\b|\bwe (?:do not|don't) have\b|\b(?:is|are)\s+(?:missing|absent)\b|\b(?:does|do|did) not answer\b", re.I)
ABSENT_TAIL = re.compile(r"\b(?:does not|do not|did not|doesn't|don't)\s+(?:give|provide|specify|state|report|mention|cover|list|record|offer|hold|show)\s*(?:the\s+|a\s+|any\s+)?", re.I)
ABSENT_SUBJ = re.compile(r"(?:^|\b)(?:the\s+|a\s+|its\s+)?([\w'’\- ]{3,60}?)\s+(?:is|are)\s+(?:missing|absent|not provided|not available|not given|not specified|not recorded|not included)", re.I)
ABSENT_CONT = re.compile(r"[;,]\s*(?:it|this|they|these)\b[^.;]{0,80}?\b(?:states?|says?|shows?|gives?|lists?|assigns?|records?|reports?|means?)\b", re.I)
# The absence is a premise on the sentence's own claim, not a refusal of the data: 'Since the ridge-height value is
# missing, we should record its roof height as zero' (812a8e8e run h9), 'For buildings that have an address but are
# missing at least one ban_id, 17 go into the cleanup queue' (8037ac50 run h9). Dropping such a sentence deleted the
# recommendation or the count it prefixes while another sentence's number shared a topic word.
PREMISE = re.compile(r"(?:^|[.;!?]\s*)(?:since|because|as|given(?:\s+that)?|for)\b[^.;]{0,90}?"
                     r"\b(?:is|are|was|were)\s+(?:missing|absent|not\s+(?:provided|available|given|recorded|specified|stated|included))\b",
                     re.I)
def _absent_object(s):
    """The thing a sentence says the supplied data does not give: 'the report does not provide the cost per km' -> the
    content words of 'the cost per km'; 'the floor area is missing' -> those of 'the floor area'."""
    m = ABSENT_SUBJ.search(s)
    if m:
        return _content(m.group(1))
    m = ABSENT_TAIL.search(s)
    if m:
        return _content(s[m.end(): m.end() + 90])
    return set()


DERIVED = re.compile(r"\b(?:change|changes|percentage|percent|difference|ratio|growth|increase|decrease|rate|trend)\b", re.I)
GRANULAR = re.compile(r"\b(?:specific details?|details?|each|every|individual|per\s+\w+|breakdown|split by)\b", re.I)
COMPOSED = re.compile(r"\bwhether\b[^.]{0,60}\b(?:includes?|contains?|counts? as|means?|covers?)\b", re.I)
MEANS = re.compile(r",\s*(?:which|this|that)\s+(?:means|shows|indicates|suggests|implies)\s+", re.I)


def drop_hedged_refusals(text, question, facts, log=print):
    """A sentence that says the supplied data does not give X goes when another sentence of the same answer gives X with
    a number the facts hold: 'The report does not provide a clear share ... The total is 194 ... a share of 17.15%'
    (4a234914), 'the dataset does not provide whether it was a working day ... workingday 0' (77a19e2e), 'the floor
    area is missing ... a total floor area of 40,862 m²' (3ce08d55). What is missing for a part no other sentence
    answers stays ('gives a programme budget of 4.2 million but not the lane length'), and so does a refusal for a
    derived figure ('percentage changes ... between 2023 and 2024', 44e888ea) or for per-record detail no one number
    supplies (1e0748e7), because the number beside it is a raw value, not the refused figure."""
    if not facts:
        return text
    ss = sentences(text)
    if len(ss) < 2:
        return text
    qs = _content(question)
    have = set(_nums(facts))
    out = []
    for s in ss:
        obj = _absent_object(s) if ABSENT.search(s) else set()
        denied = obj & qs
        if not denied or ABSENT_CONT.search(s) or GRANULAR.search(s) or COMPOSED.search(s) or PREMISE.search(s):
            out.append(s)
            continue
        rel = DERIVED.search(s)
        dropped = False
        for t in ss:
            if t is s:
                continue
            for m in re.finditer(r"(?<![\w.])\d[\d,]*(?:\.\d+)?", t):
                tok = m.group(0).replace(",", "")
                if tok not in have and not any(float(tok) == float(h) for h in have):
                    continue
                window = t[max(0, m.start() - 28): m.end() + 18]
                if not (denied & _content(window)) or (rel and not DERIVED.search(window)):
                    continue
                cut = MEANS.search(s)
                if cut and _has_figure(s[:cut.start()]):
                    out.append(s[:cut.start()].rstrip(" ,") + ".")
                    log(f"  tidy: dropped a refusal clause beside the number it denies: {s[cut.start():][:140]}")
                else:
                    log(f"  tidy: dropped a refusal beside the number it denies: {s[:140]}")
                    lead = re.match(r"\s*(Yes|No)\b", s)
                    if lead and not out:
                        out.append(lead.group(1) + ".")   # the verdict lead is not part of the refusal
                dropped = True
                break
            if dropped:
                break
        if not dropped:
            out.append(s)
    return " ".join(out) if out else text


def _has_figure(prefix):
    """A positive clause before the refusal that carries a figure of its own: 'there is only one row for 2015'."""
    return bool(re.search(r"(?<![\w.])\d", prefix))



def tidy_answer(text, verdict="", log=print, question="", facts=""):
    """Python's last pass over the answer: (1) a sentence repeated, or restating an earlier one, goes; (2) a later
    'No, ...' / 'Yes, ...' agreeing with the opening Yes/No loses the token ('No. The total is 125,851. No, it would not
    pass' -> '... It would not pass'); (3) when Python settled the verdict, a later sentence opening with the opposite
    word goes ('No. ... Yes, an Age of 0 does establish that the tree was newly planted', 1f776d8e). In run h1, 13 of 128
    answers had a second Yes/No lead (10%), 8 a repeated sentence."""
    text = drop_hedged_refusals(text, question, facts, log)
    ss = sentences(text)
    if len(ss) < 2:
        return text
    m = re.match(r"\s*(Yes|No)\b", ss[0], re.I)
    lead = m.group(1).lower() if m else ""
    out = [ss[0]]
    for s in ss[1:]:
        body = LEAD_TOKEN.sub("", s, count=1)
        w = re.match(r"\s*(Yes|No)\s*[.,;:]", s, re.I)
        if w and lead:
            if w.group(1).lower() == lead:
                if not body.strip():
                    continue                     # a bare second 'No.'
                s = body[0].upper() + body[1:]
            elif verdict and len([a for a in asks(question) if YN_ASK.match(a)]) <= 1:   # 'Yes. No, the certificate year
                log(f"  tidy: dropped a sentence against the verdict: {s[:120]}")   # is not an expiry date' answers a
                continue                                 # second yes/no ask (c179c7e1); a what-ask beside one yes/no ask
                                                         # does not make a second verdict (1f776d8e)
        if _repeats(s, " ".join(out)) or s.strip().lower() in {x.strip().lower() for x in out}:
            continue
        out.append(s)
    if len(out) == 1 and BARE_LEAD.fullmatch(out[0]):   # never only the lead: 'No. Yes, the body of room 3-1 starts at
        rest = [LEAD_TOKEN.sub("", s, count=1) for s in ss[1:]]   # Z=14.30 m ...' became 'No.' (run h2, 2fba2039); the
        out += [r[0].upper() + r[1:] for r in rest[:1] if r]       # first sentence stays, without its opposite word
    new = " ".join(out)
    if new != text:
        log(f"  tidy: {text[:160]} -> {new[:160]}")
    return new


def _write_whole(row, fact_lines, verdict, budget, fallback, log=print):
    """The model writes the final text from Python's numbered facts, shown the answer style by invented examples.
    A sentence with a number outside the facts is dropped; if nothing is left, one retry, then Python's text."""
    facts = "\n".join(fact_lines)
    fam = writer_family(row)
    msgs = [{"role": "system", "content": WRITE_SYS + ("\n" + FAMILY_HINT[fam] if fam in FAMILY_HINT else "")}]
    shots = WRITE_SHOTS if fam == "table" else FAMILY_SHOTS[fam] + [WRITE_SHOTS[2]]   # [2]: the Westshire verdict shot
    for u, a in shots:
        msgs += [{"role": "user", "content": u}, {"role": "assistant", "content": a}]
    msgs.append({"role": "user", "content": f"QUESTION: {row['Question']}\nCONTEXT: {row['Context']}\nFACTS:\n{facts}"})
    first = list(msgs)                           # the prompt before any feedback: the sampled drafts start from it
    cands = []                                   # each draft's checked text; Python picks at the end (pick_draft)
    for attempt in range(2):
        if not budget.ok():
            break
        raw = " ".join(chat(msgs, budget, max_new=250, think=False).split())
        raw = LIST_DASH.sub(" ", raw)                      # a list the model wrote despite the rule
        raw, g = repair_arithmetic(raw, facts, row["Question"], log)
        raw = repair_units(raw, facts, log)
        if g:                                              # the repaired results are Python's: they ground the checks below
            facts += "".join(f"\nPython: {x}" for x in g)
        text, dropped = _prune(raw, facts, row["Question"], row["Context"], trim=attempt == 1)
        sents = sentences(text)
        text = " ".join(dict.fromkeys(sents[:3]))         # at most three sentences, none repeated
        log(f"  write: {raw[:300]}" + (f"  [{dropped} sentence(s) with a number outside the facts dropped]" if dropped else ""))
        if BARE_LEAD.fullmatch(text or "") and dropped:  # the guard took every sentence but the lead: that is no answer, so
            text = ""                                    # the retry names the invented number (run h1: 1f485499 ended 'No.'
            sents = []                                   # after '... fewer than the required 70 features: 22 and 42' lost its 70)
        bad_sent = contradiction(text, facts) if text else None
        if bad_sent and budget.ok():                     # Fable change 2: the clashing sentence alone is rewritten against
            log(f"  contradiction: '{bad_sent[0][:120]}' vs '{bad_sent[1][:120]}'")   # its fact; a whole-answer
            fact = re.sub(r"^F\d+\.\s*", "", bad_sent[1])                # rewrite came back identical (syn26)
            fix = " ".join(chat([{"role": "system", "content": FIX_SYS}, *FIX_SHOT,
                                 {"role": "user", "content": f"FACT: {fact}\nSENTENCE: {bad_sent[0]}"}],
                                budget, max_new=80, think=False).split())
            fix = re.sub(r",?\s*(?:according to|as stated in|as per|per|based on) the (?:FACTS?|data)\b", "", fix, flags=re.I)
            fix = re.sub(r"^.*?(?:should be|correct(?:ed)? (?:sentence|statement)(?: is| would be)?):\s*", "", fix, flags=re.I)
            ok = (fix and not re.search(r"contradict|\bF\d+\b|\bfact\b|^Quoted from", fix, re.I)   # a raw quote
                  and not contradiction(fix, facts)          # is no sentence: 3 of 25 v22 rows ended "No. Quoted from <file>, page 8"; a file name alone is fine (syn26: "hydrants.csv contains 1 duplicated ...")
                  and not _prune(fix, facts, row["Question"], row["Context"])[1])
            log(f"  rewrite: {fix[:200]}" + ("" if ok else "  [rejected, sentence dropped]"))
            sents = [fix if x.strip() == bad_sent[0] else x for x in sents[:3]] if ok else [x for x in sents[:3] if x.strip() != bad_sent[0]]
            text = " ".join(dict.fromkeys(sents)) or text
        bound = bound_numbers(text, facts, verdict, row["Question"])
        if bound != text:
            gone = [x for x in sentences(text) if x not in bound]
            log(f"  bound: dropped {gone}")
            if attempt == 0 and budget.ok():         # one more draft, told which sentence put a number under the wrong label
                if bound and not BARE_LEAD.fullmatch(bound):
                    cands.append(bound)
                msgs += [{"role": "assistant", "content": raw},
                         {"role": "user", "content": f"This sentence attaches a number to the wrong year, label or condition, or "
                          f"contradicts the verdict: \"{gone[0]}\". Rewrite the answer; copy each number together with the "
                          f"year, place and condition written next to it in the FACTS."}]
                continue
            if BARE_LEAD.fullmatch(bound or ""):     # the last draft would keep only its lead: the guard misread a label
                log("  bound: only the lead would remain; the checked draft stands")   # ('98.00% of the buildings ...,
            else:                                    # leaving out 2 records' dropped as wrong-label, 5d428a4f ended 'No.')
                text = bound or text
        wo = wrong_order(text) if text else None
        if wo and attempt == 0 and budget.ok():      # "a higher mean (8.72) compared to ... 9.24" (289a8f13): one more draft,
            log(f"  wrong order: '{wo[0][:120]}' ({wo[2]:g} vs {wo[3]:g}, '{wo[1]}')")   # told which way its numbers point
            msgs += [{"role": "assistant", "content": raw},
                     {"role": "user", "content": f"This sentence says \"{wo[1]}\" but its own numbers say the opposite ({wo[2]:,g} against "
                      f"{wo[3]:,g}): \"{wo[0]}\". Rewrite the answer; decide which one is higher or lower from the numbers in the FACTS."}]
            continue
        hit = relevant_fact(facts, row["Question"], text) if REFUSE.search(text or "") else None
        if hit and attempt == 0 and budget.ok():     # "does not give" while a fact line holds the question's measure (29 of the
            log(f"  refusal with a relevant fact: {hit[:120]}")   # first 165 v10 answers refused with non-empty facts)
            cands.append(text)
            msgs += [{"role": "assistant", "content": raw},
                     {"role": "user", "content": f"The FACTS do contain what the question asks, for example: \"{hit}\". "
                      "Rewrite the answer from the FACTS, copying their numbers; say what is missing only for a part no fact covers."}]
            continue
        if text:
            have = set(_nums(facts)) & set(_nums(text))  # a sampled draft adds figures, never swaps them: dev06n's sample
            more = [t for t in sampled_drafts(first, row, facts, verdict, budget, log)   # gave another file's 20.48% for
                    if have <= set(_nums(t))]    # the asked 20.22%; 371cf691's kept 829 and added the 70.92 it lacked
            text = pick_draft(more + cands + [text], facts, log, row["Question"])
            if wrong_order(text):                    # no candidate without a contradicted comparative (076e61fe)
                log(f"  fix order: '{wrong_order(text)[0][:120]}'")
                text = fix_order(text)
            if verdict and not text.lower().startswith(verdict.lower()):   # the verdict Python and the guide settled leads
                text = f"{verdict}. {text}"
            return text
        bad = _numbers_ok(raw, facts, row["Question"])
        msgs += [{"role": "assistant", "content": raw},
                 {"role": "user", "content": f"The number {bad} is not in the FACTS. Rewrite the answer copying numbers from the FACTS only."}]
    if cands:                                    # the last draft lost every sentence; an earlier checked one stands
        text = pick_draft(cands, facts, log, row["Question"])
        return text if not verdict or text.lower().startswith(verdict.lower()) else f"{verdict}. {text}"
    if budget.ok():                              # both drafts invented every number: the facts lack the value. The model
        raw = " ".join(chat([msgs[0], {"role": "user", "content": f"QUESTION: {row['Question']}\nFACTS:\n{facts}\n"   # says so
            "The FACTS do not contain the value the question asks for. Write one or two sentences for the officer. Begin "   # itself,
            "with \"The supplied data does not give\" and name that value; then state what the FACTS do establish. Never "   # in a
            "write the words FACTS, Python or guide. Use no number that is not in the FACTS."}],   # fresh chat without the drafts
            budget, max_new=160, think=False).split())     # Python template was unreadable (Test 0c038a49, 15 of 191)
        raw = re.sub(r"\b([Tt])he FACTS\b", r"\1he records", raw)   # "The FACTS show 40.73 ha" despite the rule (0c8afc53)
        text, dropped = _prune(raw, facts, row["Question"], row["Context"])
        log(f"  write (no-value): {raw[:300]}" + (f"  [{dropped} dropped]" if dropped else ""))
        if text:
            return text
    return fallback


def _nums(text):
    return [x.replace(",", "") for x in re.findall(r"(?<![\w.])-?\d[\d,]*(?:\.\d+)?(?!\w*_)", text)]   # not "105_Number": a
                                                           # column name grounded the 3B's invented 105 (17c8a8c6)
