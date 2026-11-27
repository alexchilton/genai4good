"""Answer-completeness measurement over one full run (no model, no labels).

For every row: split the question into asks (writer.asks), tie each ask to its relevant fact line
(writer.relevant_fact), and ask whether the answer carries that fact's numbers. Prints a count per
failure class with example rows; --show CLASS prints those rows.

    python dev/ask_completeness.py <run dir with test_<tag>.jsonl + shard*.log> [--show CLASS] [--n 10]
"""
import glob, json, re, sys, types, os
from collections import defaultdict, Counter

sys.modules.setdefault("llm", types.SimpleNamespace(chat=None, CAN_THINK=False))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
import writer  # noqa: E402

run = sys.argv[1]
show = sys.argv[sys.argv.index("--show") + 1] if "--show" in sys.argv else None
N = int(sys.argv[sys.argv.index("--n") + 1]) if "--n" in sys.argv else 10

recs = {}
for f in glob.glob(os.path.join(run, "test_*.jsonl")):
    for l in open(f, encoding="utf8"):
        r = json.loads(l); recs[r["id"]] = r
logs = {}
for f in glob.glob(os.path.join(run, "shard*.log")):
    cur = None
    for l in open(f, encoding="utf8", errors="replace"):
        m = re.match(r"=== ROW (\S+)", l)
        if m:
            cur = m.group(1); logs[cur] = []
        elif cur:
            logs[cur].append(l.rstrip("\n"))

import pandas as pd
t = pd.read_csv(os.path.join(os.path.dirname(run), "Test.csv"), keep_default_na=False)
qs = dict(zip(t.ID, t.Question))

TWO_QTY = re.compile(r"\bhow (?:many|much)\b[\s\S]*\band\b[\s\S]*\bhow (?:many|much)\b", re.I)
DATE_ASK = re.compile(r"\b(?:what|which|on what)\b[^?]*\b(?:date|day|when)\b|\bwhen\b", re.I)
YEAR_ASK = re.compile(r"\b(?:what|which|in what)\b[^?]*\byear\b", re.I)
FULLDATE = re.compile(r"\b\d{4}-\d{2}-\d{2}\b|\b\d{1,2} (?:January|February|March|April|May|June|July|August|September|October|November|December)\s+\d{4}", re.I)

pat = defaultdict(list)


def ans_nums(a):
    return set(writer._nums(a))


for i, r in recs.items():
    q = qs.get(i, ""); a = r.get("answer", "") or ""
    facts = "\n".join(x.strip() for x in logs.get(i, []) if re.match(r"\s+F\d+\.", x))
    if not q:
        continue
    A = writer.asks(q)
    an = ans_nums(a)
    multi = len(A) > 1
    misses = []
    for ask in A:
        hit = writer.relevant_fact(facts, ask)
        nums = set(writer._nums(hit or ""))
        if not hit or not nums:
            continue
        if not (nums & an):
            misses.append((ask, hit, nums))
    if misses:
        pat["ask_unanswered" + ("" if multi else "_single")].append(i)
        if len(misses) == len(A):
            pat["all_asks_unanswered" if multi else "single_ask_fact_numbers_missing"].append(i)
        if writer.PCT_ASK.search(q) and "%" not in a:
            pat["pct_missing_no_percent_sign"].append(i)
        if any(DATE_ASK.search(m[0]) for m in misses) and not FULLDATE.search(a):
            pat["date_ask_no_full_date"].append(i)
    if TWO_QTY.search(q) and len(A) == 1:
        pat["two_counts_in_one_sentence"].append(i)
        nums = set(writer._nums(facts))
        # both counts present in facts?
        if len(an & nums) < 2:
            pat["two_counts_answer_has_lt2_fact_numbers"].append(i)
    if writer.PCT_ASK.search(q) and "%" not in a and re.search(r"\d+(?:\.\d+)?\s*%|percent", facts, re.I):
        pat["pct_asked_no_percent_in_answer"].append(i)
    if YEAR_ASK.search(q) and re.search(r"\b(19|20)\d\d\b", a) and not FULLDATE.search(a) and FULLDATE.search(facts):
        pat["year_asked_fact_has_full_date"].append(i)

for k, v in sorted(pat.items(), key=lambda kv: -len(kv[1])):
    print(f"{len(v):4d}  {k}")
    if show == k:
        for i in v[:N]:
            q = qs.get(i, ""); a = recs[i].get("answer", "")
            facts = "\n".join(x.strip() for x in logs.get(i, []) if re.match(r"\s+F\d+\.", x))
            print(f"\n== {i[:8]}  Q: {q[:300]}\n   A: {a[:400]}\n   F: {facts[:500]}")
