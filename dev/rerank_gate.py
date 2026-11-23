"""Gate for the fused sentence ranking: new top-4 report sentences against the probe's word-only top-4 (dev/rerank_probe.py
output), labelled hits for both, and a sample of the sentences the citation filter removes. No generative model.

    .venv/bin/python dev/rerank_gate.py probe.jsonl gate.jsonl
"""
import json, random, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tools")]
import pandas as pd
import catalog, textfacts
from match import found2

probe = {json.loads(l)["ID"]: json.loads(l) for l in open(sys.argv[1], encoding="utf8")}
test = pd.read_csv(catalog.RAW / "Test.csv", keep_default_na=False).set_index("ID")
cut, changed, gain, lose = [], 0, 0, 0
with open(sys.argv[2], "w", encoding="utf8") as fo:
    for i, p in probe.items():
        row = test.loc[i]
        sids = textfacts.scope(json.loads(row["Source_IDs"]), row["Context"])
        new4 = [x[0] for x in textfacts.sentence_facts(row["Question"], sids, limit=8)][:4]
        cut += [s for _, s, _, _ in textfacts.report_sentences(sids) if textfacts.CITATION.search(s)][:50]
        rec = {"ID": i, "q": p["q"], "old4": p["lex4"], "new4": new4, "same": new4 == p["lex4"]}
        changed += not rec["same"]
        if "labels" in p:
            rec["hit_old"] = p["hit_lex4"]; rec["hit_new"] = [e for e in p["labels"] if found2(e, " ".join(new4))]
            gain += len(set(map(str, rec["hit_new"])) - set(map(str, rec["hit_old"])))
            lose += len(set(map(str, rec["hit_old"])) - set(map(str, rec["hit_new"])))
        fo.write(json.dumps(rec, ensure_ascii=False) + "\n")
random.seed(0)
print(f"rows {len(probe)} top-4 changed {changed}; labelled elements +{gain} -{lose}; citation lines cut (sampled) {len(cut)}")
for s in random.sample(cut, min(40, len(cut))):
    print("  CUT:", s[:160])
