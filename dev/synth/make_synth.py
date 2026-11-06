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
man = pd.DataFrame([dict(Source_ID=f"SRC_synth{i:02d}", File=f"dev/synth/files/{f}", Original_File=f) for i, f in
                    enumerate(["ruritania_gtfs.zip", "permits.json", "permits_metadata.json", "README.txt"], 1)])
man.to_csv(HERE / "manifest.csv", index=False)
SIDS = json.dumps(list(man.Source_ID))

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
print(f"wrote {len(Q)} questions; files in {FILES}")
