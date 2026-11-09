"""Per-family failure map of a run on a code-labelled split (cg*). usage: fail_map.py <run dir> <split jsonl> [judge file]
Prints per family: n, mean score, nofinal, mean calls/gen, exec-error turns, kit helpers used, and 2 sample answers vs refs."""
import json, re, sys
from collections import defaultdict
from pathlib import Path
run, split = Path(sys.argv[1]), sys.argv[2]
jf = run / (sys.argv[3] if len(sys.argv) > 3 else "judge.jsonl")
qs = {json.loads(l)["ID"]: json.loads(l) for l in open(split, encoding="utf-8")}
js = {}
if jf.exists():
    for l in jf.read_text(encoding="utf-8").splitlines():
        d = json.loads(l); js[d["id"]] = d
HELP = re.compile(r"\b(zonal|area_m2|las\w*|earliest_arrival|ifc_\w+|sql_\w+|find|read_workbook|read_csv_table|sheet_grid|geo\w*)\(")
fam = defaultdict(list)
for p in (run / "rec").glob("*.json"):
    r = json.loads(p.read_text(encoding="utf-8"))
    q = qs.get(r["id"])
    if not q: continue
    msgs = r.get("messages") or []
    code = " ".join(m["content"] for m in msgs if m.get("role") == "assistant" and isinstance(m.get("content"), str))
    tool = " ".join(m["content"] for m in msgs if m.get("role") == "user" and isinstance(m.get("content"), str))
    errs = len(re.findall(r"Traceback|Error:", tool))
    helpers = sorted(set(HELP.findall(code)))
    fam[q.get("family", "?")].append(dict(id=r["id"], s=(js.get(r["id"]) or {}).get("score"), st=r.get("status"),
        calls=r.get("calls", 0), gen=r.get("gen_tokens", 0), errs=errs, helpers=helpers,
        ans=(r.get("answer") or "")[:220], ref=q.get("Answer", "")[:160]))
for f, L in sorted(fam.items()):
    sc = [x["s"] for x in L if x["s"] is not None]
    hc = defaultdict(int)
    for x in L:
        for h in x["helpers"]: hc[h] += 1
    print(f"== {f}: n={len(L)} score={sum(sc)/max(1,len(sc)):.3f} nofinal={sum(x['st']!='ok' for x in L)} "
          f"calls={sum(x['calls'] for x in L)/len(L):.1f} gen={sum(x['gen'] for x in L)/len(L):.0f} "
          f"err_turns={sum(x['errs'] for x in L)/len(L):.1f} helpers={dict(hc)}")
    for x in sorted(L, key=lambda x: (x['s'] or 0))[:2]:
        print(f"   [{x['s']}] {x['id']}\n     ANS: {x['ans']}\n     REF: {x['ref']}")
