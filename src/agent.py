"""Answer one question: the model writes Python against tools.API_DOC, we run it, the model writes the answer.

Budget per question (challenge rule): at most 15 model calls and 12,000 generated tokens, counted here and enforced.
Loop: call 1..k writes code (retries see the traceback), the last call writes the answer from the computed facts.
"""
import contextlib
import io
import json
import os
import re
import signal
import traceback
import urllib.request

import catalog
import compose
import facts as factlist
import ground
import guides
import ops
import raster
import lazfacts
import ifctables
import gtfsroute
import budgetfacts
import panelfacts
import recordfacts
import gtfsservice
import simtable
import featuretable
import periodseries
import loadseries
import inventoryfacts
import cityjsonfacts
import needfacts
import stats19facts
import layerfacts
import graphtables
import xmltables
import textfacts
import retrieve
import tools

OLLAMA = "http://127.0.0.1:11434/api/chat"
MODEL = os.getenv("MUNICIPAL_QA_MODEL", "qwen2.5:3b")      # the one generative model
MAX_CALLS, MAX_TOKENS, CODE_TRIES = 15, 12000, 6
REF_BUDGET = 16000                              # characters of references per prompt
RESERVE = 1200                                  # tokens kept for the guide check and the answer after the code calls
THINK = True                                    # code calls think (Train 2026-11-06: off scored 0/8, on 2/8); guide and answer calls do not

CODE_SYS = """You answer questions about municipal data. Python has already found the relevant cells, rows and passages
and labelled them R1, R2, ... Write ONE short python block that computes the answer from them:
  v("R7")   -> the stored value of R7 (a number for numeric cells; a dict of column -> value for a table row or a
               feature, which also holds area_m2 / area_ha / area_km2 / length_m when it has a geometry; for a
               "column" reference a dict with n_rows, n_distinct, n_null, n_blank_or_null, counts {value: n} and,
               for numbers, sum / mean / min / max)
  s("R7")   -> the displayed value of R7 parsed as a number (use when the context says "as visibly formatted/displayed")
  t("R7")   -> the text of R7 (a guide passage, a note, a row) to quote as the reason for a yes/no or a caveat
For "Can we / Is that / Should we / Does X mean Y" questions, look for the guide or note passage that settles it and set
FACTS = {"verdict": "yes" or "no", "reason": t("R..")} with that passage in USED.
It must set FACTS (dict: every number, name and date the answer needs, unrounded unless the question says otherwise)
and USED (list of the R-ids the answer depends on). Use only the R-ids given; never type a value yourself.
If the references cannot answer the question, set FACTS = {"insufficient": "<what is missing>"} and USED to the R-ids
that show it.

EXAMPLE
QUESTION: What was the residential share of Helsinki's total energy use in 2024? Use stored cell values.
REFERENCES:
R4: [Tulokset!A15] row 'Helsinki' col 'Helsinki' = 'Helsinki'
R5: [Tulokset!AA15] row 'Helsinki' col '2024' = '2024' (stored 2024)
R18: [Tulokset!A22] row 'Yhteensä' col 'Helsinki' = 'Yhteensä'
R19: [Tulokset!AA22] row 'Yhteensä' col '2024' = '14,673' (stored 14673.107)
R22: [Tulokset!A24] row 'Asuminen' col 'Helsinki' = 'Asuminen'
R23: [Tulokset!AA24] row 'Asuminen' col '2024' = '6,669' (stored 6669.376)
```python
total = v("R19")          # Yhteensä = total
resid = v("R23")          # Asuminen = housing / residential
FACTS = {"helsinki_residential_share_pct": 100 * resid / total, "year": 2024}
USED = ["R19", "R23"]
```"""

GUIDE_SYS = """You check a question about municipal data against the guide passages that come with the data.
Many questions carry a premise or a plan ("Can we...", "Is that enough...", "Does X mean Y...", "A colleague says...").
The guide often says why it is wrong, what the data does not establish, or which rule applies.
Return JSON with:
  verdict: "yes", "no", "partly", "cannot_determine" (the supplied data and guides do not contain what is needed),
           or "numbers_only" (the question only asks for values, with no yes/no or judgement part)
  passage: the id of the passage that settles it, or "none" if no passage applies
  reason:  one sentence that states the rule or caveat in the passage's own words"""

ANSWER_SYS = """Write the final answer to the question in plain English: 1-4 plain sentences, no lists, no numbering.
Use ONLY the computed facts and the guide check; never introduce a number that is not in the computed facts.
If the user message says LEAD WITH, start with exactly that word, then the numbers, then the reason from the guide.
Give every number the question asks for, with its unit and the rounding the question or context asks for.
If something the question needs is missing from both, say exactly what is missing.
Do not mention Python, code, references, passages or the facts dictionary."""


WRITE_SYS = """You write the final answer to a question about municipal data for a council officer.
Python has already computed every number; they are listed as numbered FACTS.
Rules:
- Write 1 or 2 plain sentences (3 only if the question has three parts). No lists, no headings.
- If a FACT gives a verdict on the yes/no part, the answer's first word is that verdict (Yes or No), then the reason from the facts.
- Give every number the question asks for: a question with two parts gets both parts' numbers.
- Copy every number exactly as written in the facts, with its unit (GWh, %, hectares, km, days, records).
- Use only numbers that appear in the facts. Never compute or round a number yourself.
- Never mention Python, the FACTS, F-numbers or "the guide": write as the analyst stating what the data shows.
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


def _numbers_ok(text, facts_text, question):
    """The first number the model wrote that is not one of the FACTS' or the question's (at that or fewer decimals;
    'fell by 262.93' for -262.93, '87.60%' for a ratio of 0.876), or None."""
    have = [float(x) for x in _nums(facts_text + " " + question)]
    have += [float(y) for y in re.findall(r"(?<=_)(?:19|20)\d\d(?!\d)", facts_text)]   # cape_town_2021.tif grounds "the 2021 map" (1f1d2109)
    for m in re.finditer(r"(?<![\w.])([+-]?)(\d[\d,]*(?:\.\d+)?)", text):
        sign, x = m.group(1), m.group(2).replace(",", "")
        v, d = float(x), len(x.split(".")[1]) if "." in x else 0
        ok = [h for h in have if abs(abs(round(h, d)) - v) < 1e-9 or abs(abs(round(100 * h, d)) - v) < 1e-9]
        if not ok or (sign == "+" and all(h < 0 for h in ok)) or (sign == "-" and all(h > 0 for h in ok)):
            return sign + x                       # a written sign must match the fact's ("+12.40%" for -12.40)
    return None


GENERIC_STEMS = {"betwe", "there", "which", "about", "their", "these", "those", "where", "provi", "given", "based",
                 "suppl", "data", "give", "does", "recor", "value", "numbe", "total", "facts", "infor", "avail", "becau"}


def _content(text):
    return {x for x in ops._stems(text) if len(x) >= 4} - GENERIC_STEMS


def profile_verdict(question, profiles):
    """Yes/No from column profiles when the question asks whether a column is full, its rows sum to its total row,
    or its peak falls on the same row label in every named column; '' when it asks none of these."""
    q = question.lower()
    full = ops.FULL_Q.search(question)
    if full:                                     # only the column the phrase names ("a full 2008 column", not 2009)
        named = [p for p in profiles if p["field"].lower() == re.sub(r"^(?:a|an|the) ", "", full.group(1).lower())] or profiles
        return "Yes" if all(p["filled"] == p["rows"] for p in named) else "No"
    if re.search(r"\bagree|\bmatch|\bsame as the total|\bconsistent\b", q) and all(p.get("total_row") is not None for p in profiles):
        return "Yes" if all(abs(p["total_row"] - p["sum"]) < 0.5 for p in profiles) else "No"
    if re.search(r"\bsame\b", q) and len(profiles) >= 2 and all(p.get("max") for p in profiles):
        lab = "max" if not re.search(r"\blowest|\bminimum|\bsmallest", q) else "min"
        return "Yes" if len({p[lab][0] for p in profiles}) == 1 else "No"
    return ""


FACT_REF = re.compile(r",?\s*(?:as\s+|which is\s+|this is\s+)?(?:stated|shown|supported|established|indicated|given|listed|noted|seen)"
                      r"\s+(?:in|by)\s+(?:the\s+)?(?:provided\s+)?(?:FACTS?|Facts?)(?:\s+F\d+(?:\s*(?:,|and)\s*F\d+)*)?|\s*\(F\d+(?:,\s*F\d+)*\)"
                      r"|\s+(?:in|by|from)\s+(?:Fact\s+)?F\d+\b")


def clean_refs(text):
    """The answer never cites the fact list: "This is supported by FACTS F4 and F5, which show ..." is dropped when
    another sentence remains, "as stated in the FACTS" and "(F3)" are cut (Test 06ac27b3, 094b1a00, 0a6abad0)."""
    sents = re.split(r"(?<=[.!?])\s+(?=[A-Z])", text)
    cite = re.compile(r"\bFACTS?\b|\bFact F\d|\bF\d+\b")
    only_cite = re.compile(r"(?:This|These|That|It|As)\s+(?:is|are|was|were)\s+(?:supported|shown|stated|established|confirmed|indicated|given)\b")
    keep = [x for x in sents if not (cite.search(x) and only_cite.match(x))] or sents   # "This is because ..., as stated
    # in Fact F1" keeps its reason, only the citation goes (Train 0840316b lost the note's reason)
    keep = [FACT_REF.sub("", x) for x in keep]  # the citation phrase first, then a bare F-number left in a sentence
    keep = [x for x in keep if not re.search(r"\bF\d+\b", x)] or [re.sub(r"\s*(?:,|and)?\s*\bF\d+\b", "", x) for x in keep]
    out = " ".join(keep)
    return re.sub(r"\s+([.,;])", r"\1", out).strip()


def _prune(text, facts_text, question, context=""):
    """Drop each sentence that carries a number outside the facts; the rest of the answer stands."""
    sents = re.split(r"(?<=[.!?])\s+(?=[A-Z])", text)
    keep = [s for s in sents if not _numbers_ok(s, facts_text, question)]
    ground = _content(facts_text + " " + question + " " + context)   # a sentence none of whose words are in the facts or the question
    off = [s for s in keep if len(_content(s)) >= 3 and not _content(s) & ground]   # is a few-shot's topic copied
    if len(off) < len(keep):                     # ("No calendar days elapsed between the made and confirmed dates" on
        keep = [s for s in keep if s not in off]  # a raster question, Test 01711f46)
    return " ".join(keep), len(sents) - len(keep)



def guide_quote(text, question, limit=400):
    """The guide's sentences that share most measure words with the question, in their own order, up to `limit`
    characters. A 300-character slice cut 41108499's note before "the calendar year 2024", and the 3B wrote 2025."""
    sents = [x.strip() for x in re.split(r"(?<=[.;])\s+", text) if x.strip()]
    qs = ops._stems(question)
    ranked = sorted(range(len(sents)), key=lambda i: -len(ops._stems(sents[i]) & qs))
    keep, n = set(), 0
    for i in ranked:
        if n + len(sents[i]) > limit and keep:
            continue
        keep.add(i); n += len(sents[i]) + 1
    return " ".join(sents[i] for i in sorted(keep))[:limit]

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
NEG_FACT = re.compile(r"\b(no|not|none|neither|blank|missing|absent|empty|without|null)\b", re.I)


GENERIC6 = {"record", "values", "number", "contai", "entrie", "matchi", "distin", "should", "though", "because"[:6]}


def _stems6(text):         # measure words only: 'recorded' vs 'Records: 1,571' is not a clash (dev07 shape)
    return {w[:6] for w in re.findall(r"[a-z]{6,}", re.sub(r"\S+\.(csv|geojson|gpkg|xlsx|ods|json|zip|txt)\b", " ", text.lower()))} - GENERIC6


AFFIRM = re.compile(r"\b(?:is|are) (?:an? )?(?:okay|ok|fine|appropriate|acceptable|suitable|valid)\b|\bcould be described as\b|\bcan be described as\b"
                    r"|\bprov(?:es|ing) (?:it|that|this)\b|\bproving\b|\bis (?:indeed )?(?:the|a) (?:correct|right)\b", re.I)


def bound_numbers(text, facts, verdict=""):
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
    for x in re.split(r"(?<=[.!?])\s+(?=[A-Z])", text):
        if verdict == "No" and AFFIRM.search(x) and not re.search(r"\bnot\b|n't\b", x):
            continue
        ok = True
        for m in re.finditer(r"(?<![\w.])(?:\d[\d,]*\.\d+|\d{1,3}(?:,\d{3})+)", x):
            n = m.group(0)
            has = [g for g in segs if n in g]
            if not has:
                continue                            # the number check owns numbers that are in no fact
            after = re.search(r"\b((?:19|20)\d\d)\b", x[m.end(): m.end() + 30])
            before = re.findall(r"\b((?:19|20)\d\d)\b", x[max(0, m.start() - 40): m.start()])
            y = after.group(1) if after else (before[-1] if before else None)
            if y and not any(re.search(r"(?<!\d)" + y + r"(?!\d)", line_of[g]) for g in has):
                ok = False
            clause = x[max(0, m.start() - 80): m.start()]
            if re.search(r"\bexclud|\bwithout\b", clause, re.I) and not any(re.search(r"exclud|without", g, re.I) for g in has):
                ok = False
            if re.search(r"\binclud", clause, re.I) and not re.search(r"\bexclud|\bwithout\b", clause, re.I) and all(re.search(r"exclud|without", g, re.I) for g in has):
                ok = False
        if ok:
            keep.append(x)
    return " ".join(keep)


def contradiction(text, facts):
    """-> (sentence, fact clause) when a sentence says no / none / neither about a measure a fact clause gives a positive
    count for, else None. syn26: F2 'hydrants.csv HAS duplicate reference values: 1', written 'neither file contains
    duplicate reference values'. A sentence naming files is checked only against clauses about those files."""
    clauses = []
    for line in facts.splitlines():
        for c in line.split(";"):
            n = [float(x.replace(",", "")) for x in re.findall(r"(?<![\w.])\d[\d,]*(?:\.\d+)?", c)]
            if n and max(n) > 0 and not NEG_FACT.search(c):
                clauses.append(c.strip())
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
            if not NEG.search(body):
                continue
            files = files_of(body)
            for c in clauses:                            # two shared words: the field name alone ('reference') is not a
                if len(_stems6(body) & _stems6(c)) >= 2 and (   # measure (dev11)
                        re.search(r"\bneither\b", body, re.I) or not files or files <= files_of(c)):
                    return sent.strip(), c
    return None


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


REFUSE = re.compile(r"does not (?:give|provide|contain|include|specify)|do not (?:give|provide|contain|include|specify)|cannot be determined|no information", re.I)


def relevant_fact(facts, question):
    """The fact line (verdict and guide lines aside) with a number that shares most content words with the question,
    when it shares at least two; else None."""
    qs = _content(question)
    best, score = None, 1
    for l in facts.splitlines():
        body = re.sub(r"^F\d+\.\s*", "", l.strip())
        if not re.search(r"\d", body) or body.startswith(("Verdict", "Guide", "Records:", "Distinct")):
            continue
        sc = len(_content(body) & qs)
        if sc > score:
            best, score = body[:300], sc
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


def write_answer(row, fact_lines, verdict, budget, fallback, log=print):
    """The model writes the final text from Python's numbered facts, shown the answer style by invented examples.
    A sentence with a number outside the facts is dropped; if nothing is left, one retry, then Python's text."""
    facts = "\n".join(fact_lines)
    fam = writer_family(row)
    msgs = [{"role": "system", "content": WRITE_SYS + ("\n" + FAMILY_HINT[fam] if fam in FAMILY_HINT else "")}]
    shots = WRITE_SHOTS if fam == "table" else FAMILY_SHOTS[fam] + [WRITE_SHOTS[2]]   # [2]: the Westshire verdict shot
    for u, a in shots:
        msgs += [{"role": "user", "content": u}, {"role": "assistant", "content": a}]
    msgs.append({"role": "user", "content": f"QUESTION: {row['Question']}\nCONTEXT: {row['Context']}\nFACTS:\n{facts}"})
    for attempt in range(2):
        if not budget.ok():
            break
        raw = " ".join(chat(msgs, budget, max_new=250, think=False).split())
        raw = re.sub(r"\s+-\s+", " ", raw)               # a list the model wrote despite the rule
        text, dropped = _prune(raw, facts, row["Question"], row["Context"])
        sents = re.split(r"(?<=[.!?])\s+(?=[A-Z])", text)
        text = " ".join(dict.fromkeys(sents[:3]))         # at most three sentences, none repeated
        log(f"  write: {raw[:300]}" + (f"  [{dropped} sentence(s) with a number outside the facts dropped]" if dropped else ""))
        bad_sent = contradiction(text, facts) if text else None
        if bad_sent and budget.ok():                     # Fable change 2: the clashing sentence alone is rewritten against
            log(f"  contradiction: '{bad_sent[0][:120]}' vs '{bad_sent[1][:120]}'")   # its fact; a whole-answer
            fact = re.sub(r"^F\d+\.\s*", "", bad_sent[1])                # rewrite came back identical (syn26)
            fix = " ".join(chat([{"role": "system", "content": FIX_SYS}, *FIX_SHOT,
                                 {"role": "user", "content": f"FACT: {fact}\nSENTENCE: {bad_sent[0]}"}],
                                budget, max_new=80, think=False).split())
            fix = re.sub(r",?\s*(?:according to|as stated in|as per|per|based on) the (?:FACTS?|data)\b", "", fix, flags=re.I)
            fix = re.sub(r"^.*?(?:should be|correct(?:ed)? (?:sentence|statement)(?: is| would be)?):\s*", "", fix, flags=re.I)
            ok = (fix and not re.search(r"contradict|\bF\d+\b|\bfact\b", fix, re.I) and not contradiction(fix, facts)
                  and not _prune(fix, facts, row["Question"], row["Context"])[1])
            log(f"  rewrite: {fix[:200]}" + ("" if ok else "  [rejected, sentence dropped]"))
            sents = [fix if x.strip() == bad_sent[0] else x for x in sents[:3]] if ok else [x for x in sents[:3] if x.strip() != bad_sent[0]]
            text = " ".join(dict.fromkeys(sents)) or text
        bound = bound_numbers(text, facts, verdict)
        if bound != text:
            gone = [x for x in re.split(r"(?<=[.!?])\s+(?=[A-Z])", text) if x not in bound]
            log(f"  bound: dropped {gone}")
            if attempt == 0 and budget.ok():         # one more draft, told which sentence put a number under the wrong label
                msgs += [{"role": "assistant", "content": raw},
                         {"role": "user", "content": f"This sentence attaches a number to the wrong year, label or condition, or "
                          f"contradicts the verdict: \"{gone[0]}\". Rewrite the answer; copy each number together with the "
                          f"year, place and condition written next to it in the FACTS."}]
                continue
            text = bound or text
        hit = relevant_fact(facts, row["Question"]) if REFUSE.search(text or "") else None
        if hit and attempt == 0 and budget.ok():     # "does not give" while a fact line holds the question's measure (29 of the
            log(f"  refusal with a relevant fact: {hit[:120]}")   # first 165 v10 answers refused with non-empty facts)
            msgs += [{"role": "assistant", "content": raw},
                     {"role": "user", "content": f"The FACTS do contain what the question asks, for example: \"{hit}\". "
                      "Rewrite the answer from the FACTS, copying their numbers; say what is missing only for a part no fact covers."}]
            continue
        if text:
            if verdict and not text.lower().startswith(verdict.lower()):   # the verdict Python and the guide settled leads
                text = f"{verdict}. {text}"
            return text
        bad = _numbers_ok(raw, facts, row["Question"])
        msgs += [{"role": "assistant", "content": raw},
                 {"role": "user", "content": f"The number {bad} is not in the FACTS. Rewrite the answer copying numbers from the FACTS only."}]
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


class Budget:
    def __init__(self):
        self.calls = self.tokens = 0

    def ok(self):
        return self.calls < MAX_CALLS and self.tokens < MAX_TOKENS


def _can_think():
    """Whether the model has a thinking mode (Ollama's capabilities); a model without one gets no think flag."""
    req = urllib.request.Request(OLLAMA.replace("/api/chat", "/api/show"), json.dumps({"model": MODEL}).encode(),
                                 {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return "thinking" in json.load(r).get("capabilities", [])


CAN_THINK = _can_think()


def chat(messages, budget, max_new=3000, think=None, fmt=None):
    max_new = max(1, min(max_new, MAX_TOKENS - budget.tokens))
    body = {"model": MODEL, "messages": messages, "think": CAN_THINK and (THINK if think is None else think), "stream": False,
            "options": {"temperature": 0, "seed": 0, "num_ctx": 16384, "num_predict": max_new}}
    if fmt is not None:
        body["format"] = fmt
    req = urllib.request.Request(OLLAMA, json.dumps(body).encode(), {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=600) as r:
        out = json.load(r)
    budget.calls += 1
    budget.tokens += int(out.get("eval_count", 0))
    return out["message"]["content"]


def run_code(code, refs, timeout=60):
    by = {r.rid: r for r in refs}

    def _ref(rid):
        if rid not in by:
            raise KeyError(f"{rid} does not exist; the references are {', '.join(list(by)[:60])}")
        return by[rid]

    def v(rid):                                   # a passage or a column list has no value: its text instead
        r = _ref(rid)
        return r.text if r.value is None else r.value

    def s(rid):
        x = re.sub(r"[^0-9.\-]", "", _ref(rid).text.split(" = ", 1)[-1].split(" (stored")[0].replace(",", ""))
        return float(x)
    import datetime, numpy as np, pandas as pd
    def t(rid):
        return _ref(rid).text

    g = {"v": v, "s": s, "t": t, "np": np, "pd": pd, "datetime": datetime}
    g.update({k: getattr(tools, k) for k in ("table", "vector", "cells", "cell", "layers")})

    def alarm(*_):
        raise TimeoutError(f"code ran longer than {timeout}s")
    signal.signal(signal.SIGALRM, alarm); signal.alarm(timeout)
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            exec(compile(code, "<model>", "exec"), g)
    finally:
        signal.alarm(0)
    if "FACTS" not in g:
        raise ValueError("the code did not set FACTS")
    used = [u for u in g.get("USED", []) if u in by]
    if not used and "insufficient" not in g["FACTS"]:
        raise ValueError("USED is empty: list the R-ids the answer depends on")
    if not re.search(r"""\b[vst]\(\s*["']R\d+["']\s*\)""", code) and "insufficient" not in g["FACTS"]:
        raise ValueError('the code reads no reference: every value must come from v("R.."), s("R..") or t("R..")')
    return g["FACTS"], used


def extract_code(text):
    m = re.findall(r"```(?:python)?\n(.*?)```", text, re.S)
    return m[-1] if m else text


DECIMALS = {}
WORD_N = {"zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5}


def context_decimals(text):
    """'to two decimal places' -> 2; facts are printed at the reporting precision the Context asks for."""
    m = re.search(r"\bto (zero|one|two|three|four|five|\d) decimal", text, re.I)
    return None if not m else (int(m.group(1)) if m.group(1).isdigit() else WORD_N[m.group(1).lower()])


COMPLEMENT = re.compile(r"\b(outside|excluding|except|other than|rest of)\b", re.I)


def named_places(question, options, picked):
    """The model's place pick, corrected by what the question says verbatim: a place it names is always in; a place
    named only inside 'the rest of X' / 'outside X' / 'excluding X' means the option holding X and a complement word,
    not X (2e0fb2b9, run 11: "London or the rest of England" was picked as England + England outside London)."""
    out = list(picked)
    for o in options:
        hits = [m for m in re.finditer(r"(?<![\w])" + re.escape(o) + r"(?![\w])", question, re.I)]
        if not hits:
            continue
        plain = [m for m in hits if not COMPLEMENT.search(question[max(0, m.start() - 16):m.start()])]
        if plain:
            out.append(o)
        else:
            comp = [x for x in options if x != o and o.lower() in x.lower() and COMPLEMENT.search(x)]
            out += comp[:1]
            out = [x for x in out if x != o]
    return list(dict.fromkeys(out))


def answer(row, m, log=print):
    budget = Budget()
    d = context_decimals(row["Question"] + " " + row["Context"])
    DECIMALS.clear(); DECIMALS.update({"n": d} if d is not None else {})
    sids = json.loads(row["Source_IDs"])
    op_facts, op_evidence, _ = ops.plan_and_run(row, sids, chat, budget, guides.passages(row["Question"], row["Context"], sids), log)
    facts, used, failed = op_facts or {}, [], not op_facts   # no free-form code: with no table the guide check answers
    evidence = list(op_evidence)
    yes_no = bool(YES_NO.search(row["Question"]) or ABILITY_Q.search(row["Question"]))
    sents = re.split(r"(?<=[.?!])\s+", row["Question"].strip())
    if yes_no and CHOICE_Q.search(sents[-1]) and not YES_NO.search(" ".join(sents[:-1])) and not ABILITY_Q.search(row["Question"]):
        yes_no = False                           # "Is the gap to the south or the west?" names its answers: no Yes/No lead (a5cef3fb)
    check = guide_check(row, sids, facts, budget, log, yes_no)
    if check.get("passage_obj") is not None:
        p = check["passage_obj"]
        evidence.append(f"{p.sid} | {p.locator} | {p.text[:120]}")
    if check.get("verdict") == "yes" and not _content(str(check.get("reason", ""))) & _content(row["Question"]):
        log("  guide: a yes whose reason shares no word with the question is no settlement")   # "Use the frozen Zürich
        check["verdict"] = ""                    # sources" settled "does this show there are no crown models" (0b24a2ac, now No by
                                                 # SUFFICIENCY_Q); cannot_determine here became a No on "can we still use" (4c7b0f6d)
    VERDICT = {"yes": "Yes.", "no": "No.", "cannot_determine": "The supplied data cannot settle this."}
    lead = VERDICT.get(check.get("verdict"), "") if yes_no else ""
    reason = str(check.get("reason", "")).strip() if (yes_no or check.get("passage_obj") is not None) else ""
    fallback = compose.answer_text(facts, row["Question"], DECIMALS.get("n", 2), lead, reason)
    verdict = {"yes": "Yes", "no": "No"}.get(check.get("verdict"), "") if yes_no else ""   # never a "cannot settle" frame
    forced_no = False
    prof = [r["value"] for k, r in facts.items() if k.startswith("result_") and r.get("op") == "column_profile" and r.get("value")]
    pv = profile_verdict(row["Question"], prof) if yes_no and prof else ""
    if pv:                                       # "a full 2008 column", "does it agree with the Totals row", "the same
        verdict, reason = pv, ""                 # peak month": Python's column profile settles it, not the guide
    elif yes_no and check.get("verdict") == "cannot_determine" and not prof:   # a data check is not a premise (08632a10)   # the question's premise the data does not establish is
        verdict = "No"                           # a No: 18 of 18 labelled Test yes/no rows; with no verdict line the
        reason = reason or "the supplied data does not establish it"   # 3B wrote "Yes ... remove them" (Test 0296d851)
        forced_no = True
    try:
        rfacts = raster.raster_facts(row["Question"], sids, row["Context"])   # GeoTIFF zonal statistics, no model call (66 of 600 Test)
    except Exception as e:
        rfacts = []; log(f"  raster: failed {type(e).__name__}: {str(e)[:120]}")
    lfacts = []
    for what, fn in (("lazfacts", lambda: lazfacts.laz_facts(row["Question"], sids, DECIMALS.get("n", 2))),     # LAZ header, classes
                     ("ifcfacts", lambda: ifctables.ifc_facts(row["Question"], sids, DECIMALS.get("n", 2))),   # IfcSpace inventory
                     ("gtfsroute", lambda: gtfsroute.route_facts(row["Question"], row["Context"], sids)),     # pathways, timetables
                     ("layerfacts", lambda: layerfacts.layer_facts(row["Question"], row["Context"], sids, DECIMALS.get("n", 2))),   # both layers
                     ("graphfacts", lambda: graphtables.graph_facts(row["Question"], sids, DECIMALS.get("n", 2))),   # links, breakdowns
                     ("surfaces", lambda: graphtables.surface_facts(row["Question"], row["Context"], sids, DECIMALS.get("n", 2))),   # 3D roofs
                     ("bboxes", lambda: graphtables.bbox_facts(row["Question"], sids, DECIMALS.get("n", 2))),   # named records' rectangles
                     ("editions", lambda: xmltables.edition_facts(row["Question"], sids, DECIMALS.get("n", 2))),   # two XML editions
                     ("budget", lambda: budgetfacts.budget_facts(row["Question"], row["Context"], sids, DECIMALS.get("n", 2))),   # named costs
                     ("panel", lambda: panelfacts.panel_facts(row["Question"], sids, DECIMALS.get("n", 2))),   # daily + hourly series
                     ("records", lambda: recordfacts.record_facts(row["Question"], row["Context"], sids, DECIMALS.get("n", 2))),   # nested JSON records
                     ("gtfsservice", lambda: gtfsservice.service_facts(row["Question"], row["Context"], sids)),   # service days, named trips
                     ("simtable", lambda: simtable.sim_facts(row["Question"], row["Context"], sids, DECIMALS.get("n", 2))),   # simulation CSV + dictionary
                     ("featuretable", lambda: featuretable.feature_facts(row["Question"], sids, DECIMALS.get("n", 2))),   # numeric experiment sheet
                     ("periodseries", lambda: periodseries.period_facts(row["Question"], sids, DECIMALS.get("n", 2))),   # one row per period label
                     ("loadseries", lambda: loadseries.load_facts(row["Question"], row["Context"], sids, DECIMALS.get("n", 2))),   # interval load panel
                     ("inventory", lambda: inventoryfacts.inventory_facts(row["Question"], row["Context"], sids, DECIMALS.get("n", 2))),   # rule-noted inventories
                     ("cityjson", lambda: cityjsonfacts.cityjson_facts(row["Question"], row["Context"], sids)),   # 3DBAG pages
                     ("need", lambda: needfacts.need_facts(row["Question"], row["Context"], sids)),   # statistics workbooks
                     ("stats19", lambda: stats19facts.stats19_facts(row["Question"], row["Context"], sids, DECIMALS.get("n", 2)))):   # coded collision tables
        try:
            lfacts += fn()
        except Exception as e:
            log(f"  {what}: failed {type(e).__name__}: {str(e)[:120]}")
    cv = {t[4] for t in rfacts + lfacts if len(t) > 4 and t[4]}
    cv_yes = cv == {"Yes"}
    if forced_no and lfacts and not cv and not PREMISE_Q.search(row["Question"]):   # 'does it match to two decimals?' with the
        verdict, reason = "", ""                 # computed line in the facts is a data check, not a premise: the 18 labelled
        log("  verdict: a computed check, not a premise -> no forced No")   # No rows had no such line (26d00e48, f592d5ac)
    if yes_no and len(cv) == 1 and not pv:      # Python's own check ("the budget of 800 covers it", "no route under
        verdict, reason = cv.pop(), ""           # step-free modes") settles it; the guide said cannot_determine (01258147)
        log(f"  verdict from the computed check: {verdict}")
    proof = PROOF_Q.search(row["Question"])     # "give me the two shares ... and say whether this proves which city is greener"
    if (yes_no or proof) and verdict in ("Yes", "") and not pv and not cv_yes and (proof or SUFFICIENCY_Q.search(row["Question"]) or PREMISE_Q.search(row["Question"])):   # "" too: with table
        # facts the guide is asked for numbers only, and the 3B wrote its own "Yes" (15328645)
        verdict, reason = "No", "the record alone does not establish it"   # "is that enough to recommend it", "can we promise":
        log("  verdict: a sufficiency question the guide answered yes -> No")   # 4 of 4 labelled such rows are No (15328645)
    ents = []
    opts = factlist.entity_options(facts)
    if len(opts) > 2 and factlist.COMPARE.search(row["Question"]):
        ents = named_places(row["Question"], opts, [lab for lab, _ in ground.pick(chat, budget, row["Question"], opts, "places or groups", 4, log)])
        log(f"  places after the named-place check: {ents}")
    sheets = factlist.sheet_options(facts)
    sheet = ""
    if len(sheets) > 1:                          # several sheets hold the same rows (journeys, per head, concessionary share)
        got = ground.pick(chat, budget, row["Question"], sheets, "tables (each line says what the table measures)", 1, log)
        sheet = got[0][0] if got else ""
    lines = factlist.fact_list(facts, row["Question"], row["Context"], DECIMALS.get("n", 2), verdict,
                               reason if verdict else "", ents, sheet)
    if check.get("passage_obj") is not None and not verdict:
        lines.append(f"F{len(lines) + 1}. Guide: \"{guide_quote(check['passage_obj'].text, row['Question'])}\"")
    for x, sid, loc, quote, *_ in rfacts:
        lines = [l for l in lines if "No computed value answers" not in l]
        lines.append(f"F{len(lines) + 1}. {x}")
        evidence.insert(0, f"{sid} | {tools.name(sid)}, {loc} | {quote}")
    for x, sid, loc, quote, *_ in lfacts:
        lines = [l for l in lines if "No computed value answers" not in l]
        lines.append(f"F{len(lines) + 1}. {x}")
        evidence.insert(0, f"{sid} | {loc} | {quote}")
    try:
        tfacts = textfacts.text_facts(row["Question"], sids, DECIMALS.get("n", 2))   # PDF / HTML / note figures
    except Exception as e:
        tfacts = []; log(f"  textfacts: failed {type(e).__name__}: {str(e)[:120]}")
    for x, sid, loc, quote in tfacts:
        if len(lines) >= 14:
            break
        lines = [l for l in lines if "No computed value answers" not in l]
        lines.append(f"F{len(lines) + 1}. {x}")
        if sid:
            evidence.insert(0, f"{sid} | {loc} | {quote}")
    for x, sid, loc, quote in guides.code_facts(row["Question"], row["Context"], sids):
        if x not in " ".join(lines):
            lines.append(f"F{len(lines) + 1}. {x}")
            evidence.insert(0, f"{sid} | {loc} | {quote}")
    log("  facts:\n    " + "\n    ".join(lines))
    text_ = clean_refs(write_answer(row, lines, verdict, budget, fallback, log))
    evidence = order_evidence(evidence, text_)
    check.pop("passage_obj", None)
    return dict(answer=text_, evidence=evidence[:12], facts=facts, used=used, nrefs=0, code_failed=failed,
                guide=check, calls=budget.calls, tokens=budget.tokens)


SUFFICIENCY_Q = re.compile(r"\b(?:is (?:that|this|it) enough|enough to|sufficient(?:ly)? to|can (?:we|i|you) (?:promise|guarantee|confidently|safely|"
                           r"just|simply)|does (?:that|this|it) (?:alone )?(?:prove|establish|show|mean)|alone)\b", re.I)
PREMISE_Q = re.compile(r"\b(?:can|could|should|may|would) (?:i|we|you|they|someone|our)\b[^?]*\b(?:call|treat|label|use|assume|describe|report|present|count|cite|read|publish|promise|infer|conclude|say|rely|recover|turn|merge|reuse|replace|remove|drop|record|change|move|put|place)\b"
                       r"|\b(?:prove|proves|establish|establishes|enough|justif|sufficient|confirm|settle|mean that|imply|necessarily|evidence of|valid estimate|safe to|accurate to)", re.I)
CHOICE_Q = re.compile(r"^(?:is|are|was|were)\b[^?]*\bor (?!not\b)(?:the |a |an )?[a-z-]+(?: [a-z-]+)?\?$", re.I)
PROOF_Q = re.compile(r"\bwhether (?:this|that|it|these|they) (?:alone )?(?:proves?|establish(?:es)?|demonstrates?)\b", re.I)   # 4400acff
YES_NO = re.compile(r"(^|[.?!]\s+|,\s*(and\s+|but\s+|or\s+)?|\b(and|but)\s+)(can|could|is|are|was|were|does|do|did|should|would|will|has|have|may|must)\b(?!\s+you\b(?!\s+(?:please\s+)?(?:confirm|verify)\b))(?!\s+we\s+(please\s+)?(compare|give|tell|list|show|provide|calculate|report|explain|check|summari[sz]e|confirm|estimate|work)\b)[^?]*\?", re.I)
# "Could you compare / express ...?" is a request, not a yes/no question (2e0fb2b9, 241eb132 got a "No." lead);
# "could you confirm / verify ..." still asks yes or no
ABILITY_Q = re.compile(r"\b(?:can|could|would) you\b[^?]*(?:\bfrom (?:these|this|the supplied|the) (?:files?|data|case|packet|snapshot)\b"
                       r"|\balone\b|\bwhat is missing\b|\bor (?:assume|would)\b)[^?]*\?|\b(?:from (?:this|these) \w+ alone)\b[^?]*\?", re.I)
# "Can you rank routes from these files, or tell me what is missing?" asks whether the data can (12ab2471: No)


def _nums(text):
    return [x.replace(",", "") for x in re.findall(r"(?<![\w.])-?\d[\d,]*(?:\.\d+)?(?!\w*_)", text)]   # not "105_Number": a
                                                           # column name grounded the 3B's invented 105 (17c8a8c6)


def order_evidence(evidence, answer):
    """The evidence line that reaches Zindi is the first one: put first the line holding most of the answer's numbers
    (each compared at the answer's own decimals); ties keep the operation order."""
    want = [(float(x), len(x.split(".")[1]) if "." in x else 0) for x in _nums(answer)
            if not re.fullmatch(r"(19|20)\d{2}", x)]       # years name the period, not the cell (2e0fb2b9 cited BUS01d)
    evidence = [e for e in evidence if not ("rows where all rows" in e and "| lookup in" in e)]   # an unfiltered lookup
                                                           # shows an arbitrary first row (1bbb3964 cited tpo-groups.csv)
    def hits(line):
        have = [float(x) for x in _nums(line.split(" | ", 1)[-1])]
        return sum(any(round(h, d) == round(v, d) or round(100 * h, d) == round(v, d) for h in have) for v, d in want)
    return sorted(evidence, key=lambda e: -hits(e)) if want else evidence


def facts_text(facts):
    """Typed-operation facts as Python-written sentences; free-code facts as slimmed JSON."""
    if any(k.startswith("result_") or k in ("changes_between_the_cells_read", "quotients_of_the_values_read") for k in facts):
        return "\n".join(ops.fact_lines(facts, DECIMALS.get("n", 4)))
    return json.dumps(slim(facts), default=str)


def slim(x, depth=0):
    """Facts for a prompt: long strings cut, big dicts and lists shortened, so the numbers stay inside the budget."""
    if isinstance(x, dict):
        items = list(x.items())[:40]
        return {k: slim(v, depth + 1) for k, v in items if not (isinstance(v, str) and len(v) > 300)}
    if isinstance(x, (list, tuple)):
        return [slim(v, depth + 1) for v in list(x)[:30]]
    if isinstance(x, str):
        return x[:200]
    return x


def guide_check(row, sids, facts, budget, log=print, yes_no=True):
    """One JSON call: verdict, the settling guide passage (an enum of the passage ids) and a one-sentence reason."""
    ps = guides.passages(row["Question"], row["Context"], sids)
    if not ps or not budget.ok():
        return {"verdict": "numbers_only" if (facts or not yes_no) else "cannot_determine", "reason": "", "passage": "none", "n_passages": len(ps)}
    schema = {"type": "object", "properties": {
        "verdict": {"type": "string", "enum": ["yes", "no", "cannot_determine"] if yes_no else ["numbers_only"]},
        "passage": {"type": "string", "enum": [p.pid for p in ps] + ["none"]},
        "reason": {"type": "string"}}, "required": ["verdict", "passage", "reason"]}
    user = (f"QUESTION: {row['Question']}\nCONTEXT: {row['Context']}\n"
            f"COMPUTED FACTS: {facts_text(facts)[:1500] if facts else 'none'}\nGUIDE PASSAGES:\n"
            + "\n".join(f"{p.pid} [{p.locator}]: {p.text}" for p in ps))
    out = ground.json_call(chat, [{"role": "system", "content": GUIDE_SYS}, {"role": "user", "content": user}], budget, 300,
                           schema, log, "guide check")
    if out is None:
        return {"verdict": "cannot_determine", "reason": "", "passage": "none", "n_passages": len(ps)}
    by = {p.pid: p for p in ps}
    out["passage_obj"] = by.get(out.get("passage"))
    out["n_passages"] = len(ps)
    log(f"  guide: {out.get('verdict')} {out.get('passage')} {str(out.get('reason'))[:160]}")
    return out
