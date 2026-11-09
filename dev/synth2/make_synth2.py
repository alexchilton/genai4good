"""Synthetic set 2: random towns, each with its own file layout and column names, and questions from eight families in
four wordings each. Wordings 0-1 are the development split, wordings 2-3 the held-out split: a fix that only works on
the wordings it was tuned on shows as a dev / held-out gap. Expected answers are computed by pandas from the generated
data; no Test file or Test question is read.

    .venv/bin/python dev/synth2/make_synth2.py     # writes dev/synth2/files/*, dev/synth2/manifest.csv, dev/synth2/dev.jsonl, held.jsonl
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
FILES = HERE / "files"; FILES.mkdir(parents=True, exist_ok=True)
REL = "dev/synth2/files"
rng = np.random.default_rng(2026)

TOWNS = ["Aldmere", "Brackwater", "Corrin", "Dunholt", "Elverby", "Fenwick"]
SPECIES = ["Tilia cordata", "Acer platanoides", "Quercus robur", "Platanus x acerifolia", "Betula pendula", "Fraxinus excelsior"]
# column names vary by town, as real registers do
NAMES = [dict(id="tree_id", sp="species", ward="ward", h="height_m", y="planted", st="status"),
         dict(id="TreeRef", sp="Species_Latin", ward="District", h="Height", y="PlantYear", st="Condition"),
         dict(id="asset", sp="botanical_name", ward="area_code", h="height_metres", y="year_planted", st="state")]
SECTORS = ["Housing", "Industry", "Transport", "Services"]
YEARS = list(range(2018, 2025))
BLOCKS = [("Visited a park in the last month", ["Yes", "No"]),
          ("Feels safe walking after dark", ["Yes", "No", "Not sure"]),
          ("Main way of reaching the town centre", ["Walking", "Bus", "Car", "Bicycle"])]

man, qs = [], []


def add_file(name):
    sid = f"SRC_syn2_{len(man) + 1:03d}"
    man.append(dict(Source_ID=sid, File=f"{REL}/{name}", Original_File=name))
    return sid


def q(family, wording, town, text, expected, sids, verdict=""):
    qs.append(dict(family=family, wording=wording, town=town, Question=text, expected=expected, verdict=verdict, sids=sids))


for ti, town in enumerate(TOWNS):
    N = NAMES[ti % len(NAMES)]
    n = int(rng.integers(180, 420))
    wards = [f"{town[0]}{k}" for k in range(1, int(rng.integers(4, 7)))]
    reg = pd.DataFrame({N["id"]: [f"{town[:3].upper()}{i:05d}" for i in range(1, n + 1)],
                        N["sp"]: rng.choice(SPECIES, n, p=rng.dirichlet(np.ones(len(SPECIES)) * 2)),
                        N["ward"]: rng.choice(wards, n),
                        N["h"]: np.round(rng.gamma(4, 2.5, n), 1),
                        N["y"]: rng.integers(1950, 2024, n).astype(float),
                        N["st"]: rng.choice(["Good", "Fair", "Poor", "Dead"], n, p=[.5, .3, .15, .05])})
    blank_h = rng.choice(n, int(rng.integers(5, 20)), replace=False); reg.loc[blank_h, N["h"]] = np.nan
    blank_y = rng.choice(n, int(rng.integers(5, 25)), replace=False); reg.loc[blank_y, N["y"]] = np.nan
    reg[N["y"]] = reg[N["y"]].astype("Int64")
    rfile = f"{town.lower()}_trees.csv"; reg.to_csv(FILES / rfile, index=False)
    rsid = add_file(rfile)

    sp = str(rng.choice(SPECIES)); wd = str(rng.choice(wards))
    cnt = int(((reg[N["sp"]] == sp) & (reg[N["ward"]] == wd)).sum())
    T1 = [f"How many {sp} trees are recorded in ward {wd}?",
          f"Count the register's {sp} records in ward {wd}.",
          f"In ward {wd}, what is the number of trees of the species {sp}?",
          f"For a planting review I need the {sp} total for ward {wd}. How many are there?"]
    for w, t in enumerate(T1):
        q("count_filter", w, town, t, [cnt], [rsid])
    vc = reg[N["ward"]].value_counts()
    T2 = ["Which ward has the most trees in the register, and how many does it have?",
          "Name the ward with the largest number of tree records and give its count.",
          "Across all wards, where are the most trees recorded, and how many?",
          "I want to visit the best-stocked ward first. Which ward has the highest tree count, and what is that count?"]
    for w, t in enumerate(T2):
        q("top_group", w, town, t, [vc.index[0], int(vc.iloc[0])], [rsid])
    st = str(rng.choice(["Good", "Fair", "Poor"]))
    mh = round(float(reg.loc[reg[N["st"]] == st, N["h"]].mean()), 2)
    T3 = [f"What is the mean height of trees whose condition is {st}?",
          f"Give the average tree height, in metres, for records in {st} condition.",
          f"Among trees recorded as {st}, what height do they reach on average?",
          f"For trees with the status {st}, what is the mean of the height column?"]
    for w, t in enumerate(T3):
        q("mean_filter", w, town, t, [mh], [rsid])
    nb = int(reg[N["y"]].isna().sum())
    T4 = ["How many records have no planting year?",
          "Count the trees whose planting-year field is blank.",
          "For how many trees is the year of planting missing?",
          "Some records lack a planting year. How many are there?"]
    for w, t in enumerate(T4):
        q("blank_count", w, town, t, [nb], [rsid])
    nh = int(reg[N["h"]].isna().sum())
    T6 = ["Can we treat the blank heights as zero-height trees when we compute the mean height? How many heights are blank?",
          "A colleague filled every missing height with 0 m before averaging. Is that a sound reading of the register, and how many heights were missing?",
          "Should an analyst count the records without a height as 0 m tall? Give the number of such records.",
          "Does a blank height in this register mean the tree is 0 m tall? How many records have no height?"]
    for w, t in enumerate(T6):
        q("premise_no", w, town, t, [nh], [rsid], verdict="No")
    a, b = rng.choice(wards, 2, replace=False)
    ca, cb = int((reg[N["ward"]] == a).sum()), int((reg[N["ward"]] == b).sum())
    if ca != cb:
        yes = "Yes" if ca > cb else "No"
        T7 = [f"Does ward {a} have more trees than ward {b}? Give both counts.",
              f"Is the tree count in ward {a} higher than in ward {b}? State both counts.",
              f"Has ward {a} got a larger number of tree records than ward {b}? Give each count.",
              f"Compared with ward {b}, does ward {a} hold more trees? Please give the two counts."]
        for w, t in enumerate(T7):
            q("computed_check", w, town, t, [ca, cb], [rsid], verdict=yes)

    wb = pd.DataFrame({"Sector": SECTORS})
    for y in YEARS:
        wb[str(y)] = np.round(rng.uniform(80, 900, len(SECTORS)), 1)
    wfile = f"{town.lower()}_energy.xlsx"
    with pd.ExcelWriter(FILES / wfile) as xw:
        pd.DataFrame([[f"{town} final energy use by sector, GWh"]]).to_excel(xw, sheet_name="Energy", header=False, index=False)
        wb.to_excel(xw, sheet_name="Energy", startrow=2, index=False)
    wsid = add_file(wfile)
    s = str(rng.choice(SECTORS)); y0, y1 = sorted(rng.choice(YEARS, 2, replace=False))
    v0 = float(wb.loc[wb.Sector == s, str(y0)].iloc[0]); v1 = float(wb.loc[wb.Sector == s, str(y1)].iloc[0])
    T5 = [f"By how many GWh did {s} energy use change from {y0} to {y1}, and by what percentage?",
          f"What was the change in {s.lower()} final energy use between {y0} and {y1}, in GWh and as a percentage of {y0}?",
          f"Compare {s} energy use in {y0} and {y1}: give the difference in GWh and the relative change.",
          f"From {y0} to {y1}, how far did the {s.lower()} sector's energy use move? Give GWh and percent."]
    for w, t in enumerate(T5):
        q("change", w, town, t, [round(v1 - v0, 1), round(100 * (v1 - v0) / v0, 2)], [wsid])

    lines = [f"<html><body><h1>{town} residents' survey {int(rng.integers(2019, 2025))}</h1>",
             f"<p>The survey interviewed adult residents of {town} in person. Percentages are of those who answered each item.</p>",
             "<h2>Table 1. Responses by item.</h2>"]
    answers = {}
    for head, opts in BLOCKS:
        nb_ = int(rng.integers(150, 600)); cnts = rng.multinomial(nb_, rng.dirichlet(np.ones(len(opts)) * 3))
        answers[head] = (nb_, dict(zip(opts, cnts.tolist())))
        lines.append(f"<p>{head} (n = {nb_})</p>")
        lines += [f"<p>{o} {c} ({100 * c / nb_:.1f})</p>" for o, c in zip(opts, cnts)]
    lines.append("</body></html>")
    sfile = f"{town.lower()}_survey.html"; (FILES / sfile).write_text("\n".join(lines))
    ssid = add_file(sfile)
    head, opts = BLOCKS[int(rng.integers(0, len(BLOCKS)))]
    nb_, cc = answers[head]; o = opts[0]
    T8 = [f"How many respondents answered '{o}' to '{head.lower()}', and what share of that item's respondents is it?",
          f"In the survey item '{head.lower()}', how many people chose {o}? Give the count and percentage.",
          f"What number of residents gave the answer {o} for '{head.lower()}'? Include the share.",
          f"Give the count of '{o}' answers to the question '{head.lower()}' and that count's share of the item."]
    for w, t in enumerate(T8):
        q("survey_block", w, town, t, [cc[o], round(100 * cc[o] / nb_, 2)], [ssid])

pd.DataFrame(man).to_csv(HERE / "manifest.csv", index=False)
CTX = "Synthetic municipal open data supplied 2026-06-30. Counts mean records unless distinct values are requested. Report values to two decimal places."
dom = {"change": "buildings_energy", "survey_block": "transport"}
for split, keep in (("dev", (0, 1)), ("held", (2, 3))):
    with open(HERE / f"{split}.jsonl", "w") as f:
        for i, r in enumerate(x for x in qs if x["wording"] in keep):
            f.write(json.dumps(dict(ID=f"s2{split[0]}{i:03d}", Domain=dom.get(r["family"], "urban_greenery"), Question=r["Question"],
                                    Context=CTX, Source_IDs=json.dumps(r["sids"]), expected=r["expected"], verdict=r["verdict"],
                                    family=r["family"], wording=r["wording"], town=r["town"])) + "\n")
print(f"{len(man)} files, {len(qs)} questions ({sum(x['wording'] < 2 for x in qs)} dev, {sum(x['wording'] >= 2 for x in qs)} held-out)")
