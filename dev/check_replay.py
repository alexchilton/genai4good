"""Replay Python's draft checks over the drafts a run logged (no model): which check rejects each draft, so a check
that throws away good drafts shows up as a count. Drafts in the log are cut at 200/300 chars; a cut last sentence is
left out.

    python dev/check_replay.py "<shard log glob>" Test.csv [--show CHECK] [--n 8]
"""
import glob, re, sys, types
from collections import Counter, defaultdict
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.modules.setdefault("llm", types.SimpleNamespace(chat=None, CAN_THINK=False))
import os; os.environ.setdefault("G4G_RERANK", "0")
import pandas as pd
import writer

t = pd.read_csv(sys.argv[2], keep_default_na=False); Q = dict(zip(t.ID, t.Question)); C = dict(zip(t.ID, t.Context))
rows = defaultdict(lambda: {"facts": [], "drafts": []})
for f in glob.glob(sys.argv[1]):
    cur = None; infacts = False
    for l in open(f, encoding="utf8", errors="replace"):
        m = re.match(r"=== ROW (\S+)", l)
        if m:
            cur = m.group(1); continue
        if not cur:
            continue
        s = l.strip()
        if re.match(r"F\d+\.\s", s):
            rows[cur]["facts"].append(s)
        elif s.startswith("arithmetic:") and "->" in s:
            rows[cur]["facts"].append("Python: " + s.split("->")[-1].strip())
        m = re.match(r"(write|sampled draft \d+): (.*?)(\s+\[(?:failed a check|\d+ sentence\(s\)[^\]]*)\])?$", s)
        if m:
            rows[cur]["drafts"].append((m.group(1), m.group(2), bool(m.group(3))))

def checks(text, facts, q, ctx, verdict):
    out = []
    pruned, dropped = writer._prune(text, facts, q, ctx)
    if dropped:
        out.append("prune")
    if writer.contradiction(text, facts):
        out.append("contradiction")
    if writer.bound_numbers(text, facts, verdict) != text:
        out.append("bound")
    if writer.wrong_order(text):
        out.append("wrong_order")
    return out

cnt = Counter(); ex = defaultdict(list)
for i, r in rows.items():
    facts = "\n".join(r["facts"]); fl = re.search(r"Verdict on the yes/no part: (Yes|No)", facts)
    verdict = fl.group(1) if fl else ""
    for kind, raw, flagged in r["drafts"]:
        ss = writer.sentences(raw)
        if len(raw) >= 199 and ss and not re.search(r"[.!?]$", ss[-1]):
            ss = ss[:-1]
        text = " ".join(ss)
        if not text:
            continue
        for c in checks(text, facts, Q.get(i, ""), C.get(i, ""), verdict):
            cnt[c] += 1; ex[c].append((i, kind, text))
print(f"rows {len(rows)}, drafts {sum(len(r['drafts']) for r in rows.values())}")
for k, v in cnt.most_common():
    print(f"{k:14s} {v:4d} drafts in {len({x[0] for x in ex[k]})} rows")
if "--show" in sys.argv:
    k = sys.argv[sys.argv.index("--show") + 1]; n = int(sys.argv[sys.argv.index("--n") + 1]) if "--n" in sys.argv else 8
    seen = set()
    for i, kind, text in ex[k]:
        if i in seen: continue
        seen.add(i)
        if len(seen) > n: break
        facts = "\n".join(rows[i]["facts"]); fl = re.search(r"Verdict on the yes/no part: (Yes|No)", facts)
        print(f"\n### {i[:8]} {kind}\nQ: {Q.get(i,'')[:300]}\nD: {text}")
        if k == "bound":
            print("KEPT:", writer.bound_numbers(text, facts, fl.group(1) if fl else ""))
        if k == "contradiction":
            print("CLASH:", writer.contradiction(text, facts))
        if k == "prune":
            print("PRUNED:", writer._prune(text, facts, Q.get(i, ""), C.get(i, ""))[0])
