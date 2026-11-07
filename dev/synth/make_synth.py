"""Synthetic sources and questions for the file types no Train or Dev question uses (GTFS zips, JSON record lists).

    .venv/bin/python dev/synth/make_synth.py      # writes dev/synth/files/*, dev/synth/manifest.csv, dev/dev_synth.jsonl
    .venv/bin/python -u src/run_dev.py --file dev/dev_synth.jsonl

Everything here is generated (seed 7): no Test file or Test question is read. Expected answers are computed by pandas
from the generated data, so the score checks the readers, the plan and the operations end to end.
"""
import io
import json
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
FILES = HERE / "files"; FILES.mkdir(exist_ok=True)
rng = np.random.default_rng(7)

# ---------------------------------------------------------------- a GTFS feed
routes = pd.DataFrame({"route_id": [f"R{i}" for i in range(1, 7)], "agency_id": "RCB",
                       "route_short_name": [f"{n}" for n in (1, 2, 3, 5, 8, 13)],
                       "route_long_name": ["Harbour - Old Town", "Station - University", "Airport - Centre", "Market - Hospital",
                                           "Ring East", "Ring West"], "route_type": 3})
calendar = pd.DataFrame({"service_id": ["WK", "SA", "SU"], "monday": [1, 0, 0], "tuesday": [1, 0, 0], "wednesday": [1, 0, 0],
                         "thursday": [1, 0, 0], "friday": [1, 0, 0], "saturday": [0, 1, 0], "sunday": [0, 0, 1],
                         "start_date": 20260101, "end_date": 20261231})
trips = pd.DataFrame({"route_id": rng.choice(routes.route_id, 90, p=[.25, .2, .2, .15, .1, .1]),
                      "service_id": rng.choice(["WK", "SA", "SU"], 90, p=[.6, .25, .15]),
                      "trip_id": [f"T{i:04d}" for i in range(1, 91)],
                      "bikes_allowed": rng.choice([0, 1, 2], 90, p=[.2, .5, .3]),
                      "wheelchair_accessible": rng.choice([1, 2], 90, p=[.7, .3])})
stops = pd.DataFrame({"stop_id": [f"S{i:03d}" for i in range(1, 61)],
                      "stop_name": [f"{w} {k}" for w, k in zip(rng.choice(["Harbour", "Market", "Station", "Park", "Church", "School"], 60),
                                                               rng.choice(["Road", "Square", "Gate", "Lane"], 60))],
                      "stop_lat": rng.uniform(52.1, 52.3, 60).round(6), "stop_lon": rng.uniform(4.2, 4.5, 60).round(6)})
st = []
for t in trips.trip_id:
    for seq, s in enumerate(rng.choice(stops.stop_id, int(rng.integers(5, 12)), replace=False), 1):
        st.append(dict(trip_id=t, arrival_time=f"{6 + seq // 4:02d}:{(seq * 7) % 60:02d}:00", departure_time=f"{6 + seq // 4:02d}:{(seq * 7) % 60:02d}:30",
                       stop_id=s, stop_sequence=seq))
stop_times = pd.DataFrame(st)
b = io.BytesIO()
with zipfile.ZipFile(b, "w") as z:
    z.writestr("agency.txt", "agency_id,agency_name,agency_url,agency_timezone\nRCB,Ruritania City Bus,https://example.org,Europe/Amsterdam\n")
    for name, df in (("routes", routes), ("calendar", calendar), ("trips", trips), ("stops", stops), ("stop_times", stop_times)):
        z.writestr(f"{name}.txt", df.to_csv(index=False))
(FILES / "ruritania_gtfs.zip").write_bytes(b.getvalue())

# ---------------------------------------------------------------- a JSON record list (with nesting and blanks)
n = 300
status = rng.choice(["Approved", "Refused", "Pending"], n, p=[.55, .3, .15])
recs = []
for i in range(n):
    r = {"permit_id": f"P-{2023 + i % 3}-{i:04d}", "ward": str(rng.choice(list("ABCDEF"), p=[.25, .2, .2, .15, .1, .1])),
         "year": int(2023 + i % 3), "status": str(status[i]), "floor_area_m2": float(np.round(rng.gamma(3, 40), 2)),
         "applicant": {"type": str(rng.choice(["Private", "Company", "Council"], p=[.6, .3, .1]))},
         "decision_date": None if status[i] == "Pending" or rng.random() < .05 else f"{2023 + i % 3}-{int(rng.integers(1, 13)):02d}-15"}
    recs.append(r)
(FILES / "permits.json").write_text(json.dumps(recs, indent=1))
(FILES / "permits_metadata.json").write_text(json.dumps({"help": "dataset metadata", "result": {"title": "Building permits",
                                                         "licence": "CC BY 4.0", "records": n}}, indent=1))
(FILES / "README.txt").write_text("Ruritania open data: bus timetable (GTFS) and building permits.\n"
                                  "Counts mean records unless distinct values are requested. A blank decision_date means no decision is recorded.\n")
# ---------------------------------------------------------------- workbooks: twins of the Train sheet failures
# (2026-11-07) displayed vs stored values, sector rows in German with a total row, two towns as two blocks, a [z] cell
# with a Notes sheet, and a bus workbook of six look-alike sheets where only passenger-km / journeys answers a ratio.
import openpyxl


def disp(x, d=1):                                 # what Excel shows at d decimals (values are drawn to avoid ties)
    return float(f"{x:.{d}f}")


def draw(lo, hi):
    while True:
        x = float(np.round(rng.uniform(lo, hi), 3))
        if abs(x * 10 - np.floor(x * 10) - 0.5) > 0.02:
            return x


YEARS = [2020, 2021, 2022, 2023, 2024]
SECT = ["Wohnen", "Verkehr", "Industrie"]
towns = {}
for town in ("Northtown", "Southtown"):
    t = {sec: [draw(80, 900) for _ in YEARS] for sec in SECT}
    t["Gesamt"] = [round(sum(t[sec][i] for sec in SECT), 3) for i in range(len(YEARS))]
    towns[town] = t
wb = openpyxl.Workbook(); ws = wb.active; ws.title = "Energie"
ws["A1"] = "Energieverbrauch nach Stadt und Sektor (GWh), Ruritanien [note 1]"
ws["A2"] = "Some shorthand is used in this table, [z] = not applicable, [x] = unavailable."
r = 4
for town, t in towns.items():
    ws.cell(r, 1, town)
    for j, y in enumerate(YEARS):
        ws.cell(r, 2 + j, str(y))
    for k, sec in enumerate(SECT + ["Gesamt"], 1):
        ws.cell(r + k, 1, sec)
        for j in range(len(YEARS)):
            if town == "Southtown" and sec == "Verkehr" and YEARS[j] == 2021:
                ws.cell(r + k, 2 + j, "[z]")
            else:
                c = ws.cell(r + k, 2 + j, t[sec][j]); c.number_format = "0.0"
    r += 7
notes = wb.create_sheet("Notes")
notes.append(["Note number", "Note text"])
notes.append([1, "Southtown transport (Verkehr) energy use for 2021 cannot be reported because the depot meter was replaced that year; it is shown as [z]."])
notes.append([2, "Gesamt is the sum of the sector rows."])
wb.save(FILES / "ruritania_energy.xlsx")

AREAS = ["Capital", "Metropolitan areas", "Other areas", "Ruritania"]
BY = list(range(2019, 2026))
def series(lo, hi):
    v = {a: [draw(lo, hi) for _ in BY] for a in AREAS[:3]}
    v["Ruritania"] = [round(sum(v[a][i] for a in AREAS[:3]), 3) for i in range(len(BY))]
    return v
SHEETS = {"BUS01a": ("Passenger journeys on local bus services by area (millions), Ruritania", series(200, 900), "0"),
          "BUS01b": ("Passenger journeys per head of population on local bus services by area", series(20, 90), "0.0"),
          "BUS02a": ("Vehicle kilometres on local bus services by area (millions), Ruritania", series(100, 400), "0"),
          "BUS03a": ("Passenger kilometres on local bus services by area (millions), Ruritania", series(1500, 5000), "0"),
          "BUS03b": ("Average bus occupancy (passengers per vehicle) on local bus services by area", series(5, 20), "0.0"),
          "BUS05": ("Net government support per passenger journey for local bus travel (pence), Ruritania", series(10, 60), "0.0"),
          # decoys (Fable 2026-11-07, twin 1): titles that share "passenger journeys" / "kilometres" with the real ones
          "BUS01c": ("Concessionary passenger journeys on local bus services by area (millions), Ruritania", series(60, 300), "0"),
          "BUS01d": ("Concessionary passenger journeys as a percentage of total passenger journeys by area", series(20, 45), "0.0"),
          "BUS01e": ("Passenger journeys on local bus services by local authority district (millions), Ruritania", series(20, 90), "0"),
          "BUS02b": ("Vehicle kilometres on local bus services by region and service type (millions)", series(50, 200), "0"),
          "BUS04": ("Operating revenue on local bus services by area (million crowns), Ruritania", series(100, 500), "0"),
          "BUS06": ("Local bus fares index by area (2019 = 100), Ruritania", series(90, 140), "0.0")}
bw = openpyxl.Workbook(); bw.remove(bw.active)
for name, (title, v, fmt) in SHEETS.items():
    ws = bw.create_sheet(name)
    ws["A1"] = title; ws["A2"] = "Some shorthand is used in this table, [z] = not applicable, [r] = revision."
    ws.append([]); ws.append(["Year ending March"] + AREAS)
    for i, y in enumerate(BY):
        ws.append([str(y)] + [v[a][i] for a in AREAS])
        for j in range(len(AREAS)):
            ws.cell(ws.max_row, 2 + j).number_format = fmt
bw.save(FILES / "ruritania_bus.xlsx")
# ---------------------------------------------------------------- a register named by its noun only (twin of dev02n/dev08n)
# licences.csv has one row per licence; premises.csv has one row per premises with more references, and a "licence"
# column holding most licence references; inspections.csv has the most references of all. "the licence register" is
# licences.csv only through those shared values.
r2 = np.random.default_rng(11)
lic_ids = [f"LIC{i:03d}" for i in range(1, 121)]
gr = pd.to_datetime("2020-01-01") + pd.to_timedelta(r2.integers(0, 1500, len(lic_ids)), unit="D")
licences = pd.DataFrame({"reference": lic_ids, "holder": [f"Holder {i}" for i in range(1, 121)],
                         "granted_date": gr.strftime("%Y-%m-%d"),
                         "expiry_date": (gr + pd.to_timedelta(r2.integers(200, 900, len(lic_ids)), unit="D")).strftime("%Y-%m-%d")})
prem = []
for lid in r2.choice(lic_ids, 90, replace=False):
    for k in range(1, int(r2.integers(2, 5))):
        prem.append(dict(reference=f"{lid}.P{k}", licence=lid, address=f"{int(r2.integers(1, 200))} High Street",
                         inspection_date=f"2025-{int(r2.integers(1, 13)):02d}-01"))
premises = pd.DataFrame(prem)
inspections = pd.DataFrame({"reference": [f"INS{i:04d}" for i in range(1, 2 * len(premises) + 1)],
                            "premises": r2.choice(premises.reference, 2 * len(premises)), "result": r2.choice(["Pass", "Fail"], 2 * len(premises))})
for name, df in (("licences", licences), ("premises", premises), ("inspections", inspections)):
    df.to_csv(FILES / f"{name}.csv", index=False)
# ---------------------------------------------------------------- a join check with a real mismatch (Fable twin 4)
# hydrants.csv (points with WKT) and hydrants.geojson share 45 references; 3 are CSV-only, 2 GeoJSON-only, and one CSV
# reference occurs twice. 1bbb3964 is the 0/0/0 case and cannot see a wrong join.
r3 = np.random.default_rng(13)
hy = [f"HY{i:03d}" for i in range(1, 51)]
csv_ids = hy[:48] + [hy[16]]                     # HY049, HY050 GeoJSON-only; HY017 twice in the CSV
geo_ids = hy[3:]                                 # HY001-HY003 CSV-only
xy = {h: (float(np.round(r3.uniform(4.2, 4.5), 6)), float(np.round(r3.uniform(52.1, 52.3), 6))) for h in hy}
pd.DataFrame({"wkt_geom": [f"Point ({xy[h][0]} {xy[h][1]})" for h in csv_ids], "reference": csv_ids,
              "street": [f"Street {i}" for i in range(len(csv_ids))]}).to_csv(FILES / "hydrants.csv", index=False)
(FILES / "hydrants.geojson").write_text(json.dumps({"type": "FeatureCollection", "features": [
    {"type": "Feature", "properties": {"reference": h, "status": "In service"},
     "geometry": {"type": "Point", "coordinates": list(xy[h])}} for h in geo_ids]}))

man = pd.DataFrame([dict(Source_ID=f"SRC_synth{i:02d}", File=f"dev/synth/files/{f}", Original_File=f) for i, f in
                    enumerate(["ruritania_gtfs.zip", "permits.json", "permits_metadata.json", "README.txt",
                               "ruritania_energy.xlsx", "ruritania_bus.xlsx", "licences.csv", "premises.csv", "inspections.csv",
                               "hydrants.csv", "hydrants.geojson"], 1)])
man.to_csv(HERE / "manifest.csv", index=False)
SIDS = json.dumps(list(man.Source_ID[:4]))
WB_SIDS = json.dumps(list(man.Source_ID[4:6]))
REG_SIDS = json.dumps(list(man.Source_ID[6:9]))
HY_SIDS = json.dumps(list(man.Source_ID[9:11]))

# ---------------------------------------------------------------- questions with pandas-computed answers
P = pd.json_normalize(recs)
top_route = trips.route_id.value_counts(); top_ward = P.ward.value_counts()
Q = [
    ("How many routes does the Ruritania bus feed contain?", [len(routes)]),
    ("How many stops are listed in the bus feed's stops file?", [len(stops)]),
    ("How many trips run on route R3?", [int((trips.route_id == "R3").sum())]),
    ("How many trips in the bus feed have bikes_allowed equal to 1?", [int((trips.bikes_allowed == 1).sum())]),
    ("How many distinct service_id values do the trips use?", [int(trips.service_id.nunique())]),
    ("Which route_id has the most trips, and how many trips does it have?", [top_route.index[0], int(top_route.iloc[0])]),
    ("How many stop_times rows belong to trip T0005?", [int((stop_times.trip_id == "T0005").sum())]),
    ("What percentage of trips have wheelchair_accessible equal to 1?", [round(100 * (trips.wheelchair_accessible == 1).mean(), 2)]),
    ("How many building permit records are in permits.json?", [n]),
    ("How many permits have the status Refused?", [int((P.status == "Refused").sum())]),
    ("How many distinct wards appear in the permit records?", [int(P.ward.nunique())]),
    ("Which ward has the most permits, and how many permits does it have?", [top_ward.index[0], int(top_ward.iloc[0])]),
    ("What is the mean floor_area_m2 of Approved permits?", [round(P[P.status == "Approved"].floor_area_m2.mean(), 2)]),
    ("How many permit records have a blank decision_date?", [int(P.decision_date.isna().sum())]),
    ("How many permits were filed by applicants of type Company?", [int((P["applicant.type"] == "Company").sum())]),
    ("What is the total floor_area_m2 of permits in ward C?", [round(P[P.ward == "C"].floor_area_m2.sum(), 2)]),
]
ctx = "Ruritania open data supplied 2026-06-30. Counts mean records unless distinct values are requested. Report values to two decimal places."
with open(HERE.parent / "dev_synth.jsonl", "w") as f:
    for i, (q, exp) in enumerate(Q, 1):
        dom = "transport" if i <= 8 else "buildings_energy"
        f.write(json.dumps(dict(ID=f"syn{i:02d}", Domain=dom, Question=q, Context=ctx, Source_IDs=SIDS, expected=exp)) + "\n")
# ---------------------------------------------------------------- workbook questions (displayed values, 2 decimals)
def pct(a, b):
    return round(100 * (b - a) / a, 2)


DCTX = ("Use the numbers as they are visibly formatted in the supplied workbooks, rather than extra decimal places stored "
        "inside their cells. Keep intermediate calculations unrounded. Report percentages to two decimal places.")
g = {t: [disp(x) for x in v["Gesamt"]] for t, v in towns.items()}
i23, i24, i20 = YEARS.index(2023), YEARS.index(2024), YEARS.index(2020)
rise = {t: round(g[t][i24] - g[t][i23], 1) for t in g}; rp = {t: pct(g[t][i23], g[t][i24]) for t in g}
gwin, pwin = max(rise, key=rise.get), max(rp, key=rp.get)
of20 = {t: round(100 * g[t][i24] / g[t][i20], 2) for t in g}; close = min(of20, key=lambda t: abs(of20[t] - 100))
nw = [disp(x) for x in towns["Northtown"]["Wohnen"]]; nh = round(nw[i24] - nw[i23], 1)
b = {k: {a: [disp(x, 0 if SHEETS[k][2] == "0" else 1) for x in v] for a, v in SHEETS[k][1].items()} for k in SHEETS}
km_per = round(b["BUS03a"]["Ruritania"][-1] / b["BUS01a"]["Ruritania"][-1], 2)
km_cap = round(b["BUS03a"]["Capital"][-1] / b["BUS01a"]["Capital"][-1], 2)
j19 = {a: b["BUS01a"][a][0] for a in ("Capital", "Other areas")}; j25 = {a: b["BUS01a"][a][-1] for a in j19}
of19 = {a: round(100 * j25[a] / j19[a], 2) for a in j19}; nearer = min(of19, key=lambda a: abs(of19[a] - 100))
WQ = [
    ("Comparing Northtown and Southtown from 2023 to 2024, which town had the larger rise in total energy use in GWh, and which had the larger percentage rise?",
     [gwin, rise[gwin], pwin, rp[pwin]]),
    ("Which town's total energy use in 2024 is closer to its 2020 level: Northtown or Southtown? Give each town's 2024 total as a percentage of 2020.",
     [close] + [of20[t] for t in g]),
    ("Did Northtown's housing energy use rise by the same number of GWh as its total energy use from 2023 to 2024?",
     ["No", nh, rise["Northtown"]]),
    ("Can we report a zero for Southtown's 2021 transport energy use? A colleague has treated the workbook's [z] entry as zero.",
     ["No", "not applicable"]),
    ("Estimate the average distance travelled per bus passenger journey in Ruritania in the year ending March 2025 from the displayed passenger-kilometre and journey totals, in kilometres.",
     [km_per]),
    ("What was the average passenger-kilometres per passenger journey in the Capital in the year ending March 2025, using the displayed totals?",
     [km_cap]),
    ("Which is closer to its year-ending-March 2019 bus journey total in the year ending March 2025: the Capital or the Other areas? Give each as a percentage of 2019.",
     [nearer] + [of19[a] for a in of19]),
]
with open(HERE.parent / "dev_synth.jsonl", "a") as f:
    for i, (q, exp) in enumerate(WQ, len(Q) + 1):
        f.write(json.dumps(dict(ID=f"syn{i:02d}", Domain="transport" if "bus" in q else "buildings_energy", Question=q,
                                Context=DCTX, Source_IDs=WB_SIDS, expected=exp)) + "\n")
l7 = licences.set_index("reference").loc["LIC007"]
RQ = [("How many distinct references does the licence register contain?", [licences.reference.nunique()]),
      ("For LIC007 in the licence register, how many calendar days passed from its granted date to its expiry date?",
       [int((pd.Timestamp(l7.expiry_date) - pd.Timestamp(l7.granted_date)).days)])]
RCTX = "Ruritania licensing files supplied 2026-06-30. Counts mean records unless distinct references are requested."
with open(HERE.parent / "dev_synth.jsonl", "a") as f:
    for i, (q, exp) in enumerate(RQ, len(Q) + len(WQ) + 1):
        f.write(json.dumps(dict(ID=f"syn{i:02d}", Domain="urban_greenery", Question=q, Context=RCTX, Source_IDs=REG_SIDS,
                                expected=exp)) + "\n")
n_sa = int((trips.service_id == "SA").sum())
XQ = [("Before I join the hydrant point CSV to the GeoJSON, are any references present in only one file, and does either file contain duplicate reference values?",
       ["HY001", "HY049", "HY017"], HY_SIDS, RCTX),
      ("How many reference values in hydrants.csv are missing from hydrants.geojson?", [3], HY_SIDS, RCTX),
      ("Why is Southtown's 2021 transport energy use not reported in the energy workbook?", ["meter"], WB_SIDS, DCTX),
      ("How many trips in the Ruritania bus feed run on Saturdays?", [n_sa], SIDS, ctx)]
with open(HERE.parent / "dev_synth.jsonl", "a") as f:
    for i, (q, exp, sids_, c) in enumerate(XQ, len(Q) + len(WQ) + len(RQ) + 1):
        f.write(json.dumps(dict(ID=f"syn{i:02d}", Domain="transport" if "bus" in q else "urban_greenery", Question=q,
                                Context=c, Source_IDs=sids_, expected=exp)) + "\n")
print(f"wrote {len(Q) + len(WQ) + len(RQ) + len(XQ)} questions; files in {FILES}")
