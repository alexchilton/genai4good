"""Small grounding picks: the model maps the question's words to a short list of labels Python offers (<= 40), so it
never has to choose among every column, row and table at once. Fable 2026-11-07, section 7: picks among 10-19
options were right 8 of 9 for every 3B model tried; picks among 67 were right 0 of 9.
"""
import json

SYS = """You match the words of a question about city data to labels from a table.
Labels may be in another language (Finnish, German, Swedish) or worded differently from the question:
'housing' can be 'Wohnen', 'the whole region' can be the label that is the sum of the others,
'the rest of the county' can be 'County outside Hillside'.
Pick only labels the question names or clearly means. A question about the overall amount (total use, consumption, the whole) that names no sector means the total row. For each pick, copy the question's own words it stands for."""


SHOTS = [   # invented
    ("How much did Ruritania's housing energy use change from 2020 to 2021, and did transport change by the same amount?",
     ["Wohnen", "Verkehr", "Industrie", "Landwirtschaft", "Gesamt (the total of all rows)"],
     [{"label": "Wohnen", "question_words": "housing"}, {"label": "Verkehr", "question_words": "transport"}]),
    ("Which district used the most energy in 2021, and which grew fastest?",
     ["Wohnen", "Verkehr", "Industrie", "Landwirtschaft", "Gesamt (the total of all rows)"],
     [{"label": "Gesamt (the total of all rows)", "question_words": "energy"}]),
    ("Which is closer to its 2015 level: Hillside or the rest of the county?",
     ["North Region", "Hillside", "County", "County outside Hillside", "Rural districts"],
     [{"label": "Hillside", "question_words": "Hillside"}, {"label": "County outside Hillside", "question_words": "the rest of the county"}]),
]


SHEET_SHOTS = [   # invented: look-alike sheet titles; a ratio question needs the two totals it divides
    ("Estimate the average fare paid per tram journey in Ruritania in 2024 from the displayed revenue and journey totals.",
     ["trams.xlsx sheet TR01: Tram journeys by city (millions), Ruritania",
      "trams.xlsx sheet TR02: Tram journeys per head of population by city",
      "trams.xlsx sheet TR03: Concessionary tram journeys as a percentage of all tram journeys",
      "trams.xlsx sheet TR05: Fare revenue on tram services by city (million crowns)",
      "trams.xlsx sheet TR06: Net subsidy per tram journey by city (crowns)",
      "trams.xlsx sheet TR07: Tram vehicle kilometres by city (millions)"],
     [{"label": "trams.xlsx sheet TR05: Fare revenue on tram services by city (million crowns)", "question_words": "revenue totals"},
      {"label": "trams.xlsx sheet TR01: Tram journeys by city (millions), Ruritania", "question_words": "journey totals"}]),
    ("Which district's tram journeys in 2024 are closer to their 2019 level?",
     ["trams.xlsx sheet TR01: Tram journeys by city (millions), Ruritania",
      "trams.xlsx sheet TR02: Tram journeys per head of population by city",
      "trams.xlsx sheet TR04: Tram journeys by district (millions)",
      "trams.xlsx sheet TR07: Tram vehicle kilometres by city (millions)"],
     [{"label": "trams.xlsx sheet TR04: Tram journeys by district (millions)", "question_words": "district's tram journeys"}]),
]



def json_call(chat, messages, budget, cap, fmt, log, what):
    """A structured call, retried once with twice the token cap when it fails (Fable change 3): at temperature 0 and
    seed 0 the same input returns the same failure, and the one seen failure (run 8) was JSON cut off at the cap."""
    for n in (cap, 2 * cap):
        try:
            return json.loads(chat(messages, budget, n, think=False, fmt=fmt))
        except Exception as e:
            log(f"  {what}: failed {type(e).__name__}: {str(e)[:120]}" + (" (retrying with a larger cap)" if n == cap else ""))
            if not budget.ok():
                break
    return None

def pick(chat, budget, question, options, what, max_items=4, log=print):
    """-> [(label, the question's words)] chosen from `options`; [] when the call fails or nothing fits."""
    options = list(dict.fromkeys(str(o) for o in options if str(o).strip()))[:40]
    if not options or not budget.ok():
        return []
    schema = {"type": "object", "properties": {"picks": {"type": "array", "minItems": 0, "maxItems": max_items, "items": {
        "type": "object", "properties": {"label": {"type": "string", "enum": options}, "question_words": {"type": "string"}},
        "required": ["label", "question_words"]}}}, "required": ["picks"]}
    user = f"QUESTION: {question}\nWhich of these {what} does the question ask about?\nLABELS:\n" + "\n".join(f"- {o}" for o in options)
    shots = []
    for q, labs, ans in (SHEET_SHOTS if what.startswith(("sheets", "tables")) else SHOTS):
        shots += [{"role": "user", "content": f"QUESTION: {q}\nWhich of these {what} does the question ask about?\nLABELS:\n"
                   + "\n".join(f"- {o}" for o in labs)}, {"role": "assistant", "content": json.dumps({"picks": ans})}]
    out = json_call(chat, [{"role": "system", "content": SYS}] + shots + [{"role": "user", "content": user}], budget,
                    120 + max_items * (40 + max(len(o) for o in options) // 3), schema, log, f"pick {what}")
    if out is None:
        return []
    low = {o.lower(): o for o in options}
    got = [(low.get(str(p.get("question_words", "")).strip().lower(), p["label"]), str(p.get("question_words", "")))
           for p in out.get("picks", []) if p.get("label") in options]   # words that ARE a label name that label (2e0fb2b9:
                                                                         # 'London' was picked as 'England')
    log(f"  pick {what}: {got}")
    return list(dict.fromkeys(got))

