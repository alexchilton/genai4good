"""Facts-only probe for the cross-encoder rerank of report sentences (docs/queue.md G3). No generative model.

For every Test row that cites a report (PDF/HTML/image): the word ranker's top sentences (as text_facts keeps them) and the
cross-encoder's top sentences over all report sentences. Labelled rows (dev/test_expected*.jsonl) also get which label values
each set holds. Writes one JSON line per row for hand-reading.

    G4G_RERANK=1 .venv/bin/python dev/rerank_probe.py out.jsonl [--k 3]
"""
import json, sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tools")]
import pandas as pd
import catalog, tools, textfacts, rerank
from match import found2

out_path = sys.argv[1]
K = int(sys.argv[sys.argv.index("--k") + 1]) if "--k" in sys.argv else 3
labels = {}
for f in ("dev/test_expected.jsonl", "dev/test_expected_2.jsonl"):
    for l in open(ROOT / f, encoding="utf8"):
        r = json.loads(l); labels[r["ID"]] = r["expected"] if isinstance(r["expected"], list) else [r["expected"]]
test = pd.read_csv(catalog.RAW / "Test.csv", keep_default_na=False)
t0 = time.time(); n = 0
with open(out_path, "w", encoding="utf8") as fo:
    for _, row in test.iterrows():
        sids = textfacts.scope(json.loads(row["Source_IDs"]), row["Context"])
        if not any(tools.name(s).lower().endswith(textfacts.DOC_EXT) for s in sids):
            continue
        q = row["Question"]
        lex = [x[3] for x in textfacts.sentence_facts(q, sids, limit=8)]   # quote field: sentence[:120]
        lexfull = [x[0] for x in textfacts.sentence_facts(q, sids, limit=8)]
        sents = textfacts.report_sentences(sids)
        uniq = list(dict.fromkeys(s for _, s, _, _ in sents))
        sc = rerank.scores(q, uniq) or []
        top = sorted(zip(sc, uniq), key=lambda x: -x[0])[:K]
        rec = {"ID": row["ID"], "q": q, "n_sents": len(uniq), "lex4": lexfull[:4], "lex8": lexfull[4:8],
               "ce": [(round(s, 2), t, any(t[:120] in L for L in lexfull[:4])) for s, t in top]}
        if row["ID"] in labels:
            ex = labels[row["ID"]]
            rec["labels"] = ex
            rec["hit_lex4"] = [e for e in ex if found2(e, " ".join(lexfull[:4]))]
            rec["hit_ce"] = [e for e in ex if found2(e, " ".join(t for _, t in top))]
        fo.write(json.dumps(rec, ensure_ascii=False) + "\n"); n += 1
print(f"{n} report rows, {time.time() - t0:.0f}s", file=sys.stderr)
