"""Mechanical failure patterns over one full run (no labels, no model): answers from logs/test_<tag>.jsonl (or shards),
facts and writer events from the shard logs. Prints a count per pattern with example IDs; --show <pattern> prints rows.

    python dev/mine_run.py <records.jsonl glob> <shard log glob> [--show PATTERN] [--n 8]
"""
import glob, json, re, sys
from collections import defaultdict

REFUSE = re.compile(r"does not (?:give|provide|contain|include|specify|state|report|mention)|do not (?:give|provide|contain|include|specify)"
                    r"|cannot be determined|no information|not (?:provided|available|specified|stated)", re.I)
NUM = re.compile(r"(?<![\w.])-?\d[\d,]*(?:\.\d+)?(?!\w*_)")
LEAD = re.compile(r"(?:^|(?<=[.!?]\s))(Yes|No)\b[.,]", re.I)
NUMQ = re.compile(r"\bhow (?:many|much|long|far|large)\b|\bwhat (?:percentage|share|proportion|number|total|value|count)\b|\bhow big\b", re.I)


def nums(t):
    return {x.replace(",", "") for x in NUM.findall(t or "") if not re.fullmatch(r"(19|20)\d\d", x.replace(",", ""))}


recs = {}
for f in glob.glob(sys.argv[1]):
    for l in open(f, encoding="utf8"):
        r = json.loads(l); recs[r.get("id") or r.get("ID")] = r
logs = {}
for f in glob.glob(sys.argv[2]):
    cur = None
    for l in open(f, encoding="utf8", errors="replace"):
        m = re.match(r"=== ROW (\S+)", l)
        if m:
            cur = m.group(1); logs[cur] = []
        elif cur:
            logs[cur].append(l.rstrip("\n"))
qs = {}
try:
    import pandas as pd
    t = pd.read_csv(sys.argv[3] if len(sys.argv) > 3 and not sys.argv[3].startswith("--") else "data/raw/Test.csv", keep_default_na=False)
    qs = dict(zip(t.ID, t.Question))
except Exception:
    pass

pat = defaultdict(list)
for i, r in recs.items():
    a = r.get("answer", ""); ev = r.get("evidence", []); L = logs.get(i, [])
    q = qs.get(i, "")
    facts = "\n".join(x.strip() for x in L if re.match(r"\s+F\d+\.", x))
    leads = [m.group(1).lower() for m in LEAD.finditer(a)]
    if len(leads) > 1:
        pat["multi_lead"].append(i)
        if len(set(leads)) > 1:
            pat["conflicting_leads"].append(i)
    if any("ask added" in x for x in L):
        pat["ask_added"].append(i)
    if REFUSE.search(a):
        pat["refusal_style"].append(i)
        if nums(a) & nums(facts):
            pat["refusal_beside_fact_number"].append(i)
        elif facts and nums(facts):
            pat["refusal_facts_have_numbers"].append(i)
    if NUMQ.search(q) and not nums(a):
        pat["number_q_no_number"].append(i)
        if nums(facts):
            pat["number_q_no_number_facts_have"].append(i)
    first = ev[0] if ev else ""
    if nums(a) and not (nums(first.split(" | ", 1)[-1]) & nums(a)):
        pat["evidence1_holds_no_answer_number"].append(i)
        if any(nums(e.split(" | ", 1)[-1]) & nums(a) for e in ev[1:]):
            pat["evidence_other_line_has_it"].append(i)
    if re.search(r"\bconsulted\b", first):
        pat["evidence_consulted"].append(i)
    if any("[failed a check]" in x for x in L) and any("sampled draft" in x for x in L):
        pat["sampled_failed"].append(i)
    if any(x.strip().startswith("bound: dropped") for x in L):
        pat["bound_dropped"].append(i)
    if any("contradiction:" in x for x in L):
        pat["contradiction_fix"].append(i)
    if any("write (no-value)" in x for x in L):
        pat["no_value_write"].append(i)
    if not facts.strip():
        pat["no_facts"].append(i)
    if len(a) < 40:
        pat["very_short"].append(i)
    sents = re.split(r"(?<=[.!?])\s+", a)
    if len(sents) != len(set(s.strip().lower() for s in sents)):
        pat["repeated_sentence"].append(i)

show = sys.argv[sys.argv.index("--show") + 1] if "--show" in sys.argv else None
n = int(sys.argv[sys.argv.index("--n") + 1]) if "--n" in sys.argv else 8
print(f"rows {len(recs)}, logs {len(logs)}")
for k, v in sorted(pat.items(), key=lambda kv: -len(kv[1])):
    print(f"{k:38s} {len(v):4d}  e.g. {' '.join(x[:8] for x in v[:5])}")
if show:
    for i in pat[show][:n]:
        r = recs[i]
        print(f"\n### {i}\nQ: {qs.get(i, '')}\nA: {r.get('answer')}\nEV1: {(r.get('evidence') or [''])[0][:200]}")
        for x in logs.get(i, []):
            if re.match(r"\s+(F\d+\.|write|ask added|sampled|bound|contradiction|refusal|pick_draft|guide:)", x):
                print("   ", x.strip()[:260])
