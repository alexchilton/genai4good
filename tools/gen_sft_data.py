"""Generate clean, non-Test SFT training data for Alex's writer (q25_3b_vt) using a local 27B teacher on H200.
Sources: ONLY runs/d1/*_cons.jsonl (synthetic/Train-derived questions, verified 0 overlap with Test.csv).
Each example teaches the exact WRITE_SYS + WRITE_SHOTS format: (QUESTION, CONTEXT, FACTS) -> 1-2 plain analyst
sentences with exact numbers/units, zero speculation, zero self-contradictions, and complete sub-ask coverage.
"""
import argparse
import concurrent.futures
import csv
import glob
import json
import os
import random
import re
import sys
import time
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
import types
sys.modules["llm"] = types.SimpleNamespace(chat=None, CAN_THINK=False)
import writer

TEACHER_SYS = """You are creating gold training examples for a municipal data analyst assistant.
Given a synthetic QUESTION and CONTEXT, invent a realistic, self-consistent numbered FACTS block (F1..F5) in the exact style of a Python data-extraction pipeline, and then write the GOLD ANSWER.

FACTS style examples:
- F1. Verdict on the yes/no part: No. Reason: [z] means not applicable, not a measured zero.
- F2. North District, Total electricity: 2021 = 1,234.50 GWh, 2022 = 1,300.25 GWh; change +65.75 GWh (percent change +5.33%).
- F3. Records where status is active: 1,420 (file register.csv).
- F4. Table 2 (report.pdf, page 11), row 'API': 2024: 33; row 'Total': 2024: 194. Share: 33 of 194 = 17.01%.
- F5. Quoted from survey.pdf, page 8: "Among respondents, 145 (26.7%) cited lack of play areas."

Include 1 realistic distractor fact (e.g. a different year, column, or unfiltered total) so the student learns to pick only the right facts.
Sometimes make the question a conceptual trap (e.g. non-blank does not mean > 0 because of zeros; trailing zeros do not confirm closure; a raster cell count is not a count of individual trees/buildings; rounding 45.7% to 46% is not a contradiction; a raw metric vs admissible metric).

GOLD ANSWER rules (MUST obey every single one):
1. Write 1 or 2 plain sentences (3 only if the question has three parts). No lists, no headings, no markdown.
2. If F1 gives a Verdict on the yes/no part (Yes or No), the answer's FIRST word MUST be that verdict (Yes or No), followed by the reason from the facts.
3. Answer EVERY part of the question in order (every asked number, date, name, and yes/no part).
4. Copy every number and unit EXACTLY as written in the FACTS. Never invent, round, or speculate beyond the FACTS.
5. Never mention Python, FACTS, F-numbers, file names, sheets, cells, or "the guide".
6. Never contradict yourself or invent reasons/definitions not in the FACTS.

Return strictly valid JSON: {"facts": ["F1. ...", "F2. ...", ...], "answer": "..."}"""

SCHEMA = {
    "type": "object",
    "properties": {
        "facts": {"type": "array", "items": {"type": "string"}},
        "answer": {"type": "string"},
    },
    "required": ["facts", "answer"],
}


def call_teacher(url, model, q, ctx):
    req_body = {
        "model": model,
        "messages": [
            {"role": "system", "content": TEACHER_SYS},
            {"role": "user", "content": f"QUESTION: {q}\nCONTEXT: {ctx or 'Use the supplied frozen files.'}"},
        ],
        "temperature": 0.6,
        "max_tokens": 900,
        "chat_template_kwargs": {"enable_thinking": False},
        "response_format": {"type": "json_schema", "json_schema": {"name": "ex", "schema": SCHEMA}},
    }
    req = urllib.request.Request(
        url.rstrip("/") + "/chat/completions",
        json.dumps(req_body).encode("utf-8"),
        {"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=180) as resp:
        out = json.load(resp)
    content = out["choices"][0]["message"].get("content") or ""
    content = re.sub(r"(?s)^.*?</think>\s*", "", content) if "</think>" in content else content
    return json.loads(content)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--vllm-json", required=True)
    ap.add_argument("--d1-glob", required=True)
    ap.add_argument("--test-csv", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--limit", type=int, default=1200)
    ap.add_argument("--workers", type=int, default=24)
    ap.add_argument("--seed", type=int, default=42)
    a = ap.parse_args()

    cfg = json.load(open(a.vllm_json, encoding="utf-8"))
    url, model = cfg["url"], cfg["model"]

    # Hard anti-leakage guard: load all Test.csv IDs and normalized questions
    test_ids, test_qs = set(), set()
    with open(a.test_csv, encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            test_ids.add(r["ID"].strip())
            test_qs.add(re.sub(r"\W+", " ", r["Question"].lower()).strip())

    pool = []
    seen_q = set()
    for p in sorted(glob.glob(a.d1_glob)):
        for line in open(p, encoding="utf-8"):
            if not line.strip():
                continue
            r = json.loads(line)
            qid = str(r.get("ID") or r.get("id") or "")
            q = str(r.get("Question") or r.get("question") or "").strip()
            ctx = str(r.get("Context") or r.get("context") or "").strip()
            norm_q = re.sub(r"\W+", " ", q.lower()).strip()
            if not q or qid in test_ids or norm_q in test_qs or norm_q in seen_q:
                continue
            seen_q.add(norm_q)
            pool.append((qid, q, ctx))

    random.seed(a.seed)
    random.shuffle(pool)
    pool = pool[: a.limit]
    print(f"Loaded {len(pool)} clean non-Test synthetic questions (verified 0 overlap with {len(test_ids)} Test rows)", flush=True)

    # Build the exact WRITE_SYS + WRITE_SHOTS prefix so SFT matches inference byte-for-byte
    base_msgs = [{"role": "system", "content": writer.WRITE_SYS}]
    for u, ans in writer.WRITE_SHOTS:
        base_msgs.append({"role": "user", "content": u})
        base_msgs.append({"role": "assistant", "content": ans})

    def work(item):
        qid, q, ctx = item
        try:
            d = call_teacher(url, model, q, ctx)
            flines = [str(x).strip() for x in d.get("facts", []) if str(x).strip()]
            ans = " ".join(str(d.get("answer", "")).split())
            if len(flines) < 2 or len(ans) < 15 or len(ans) > 550:
                return None
            # Normalize F-numbering
            norm_f = []
            for idx, fl in enumerate(flines, 1):
                fl = re.sub(r"^F\d+\.\s*", "", fl)
                norm_f.append(f"F{idx}. {fl}")
            fblock = "\n".join(norm_f)
            # Run our exact deterministic writer guards to keep only 100% clean gold examples
            pruned, dropped = writer._prune(ans, fblock, q, ctx)
            if dropped or not pruned or writer.contradiction(ans, fblock) or writer.wrong_order(ans):
                return None
            # Never mention forbidden meta-words
            if re.search(r"\b(python|FACTS|F[1-9]\b|the guide)\b", ans):
                return None
            # Check verdict alignment if F1 is a verdict
            vm = re.match(r"^F1\. Verdict on the yes/no part:\s*(Yes|No)\b", norm_f[0], re.I)
            if vm and not re.match(rf"^{vm.group(1)}\b", ans, re.I):
                return None
            user_msg = f"QUESTION: {q}\nCONTEXT: {ctx or 'Use the supplied frozen files.'}\nFACTS:\n{fblock}"
            msgs = base_msgs + [{"role": "user", "content": user_msg}, {"role": "assistant", "content": ans}]
            return {"id": qid, "messages": msgs}
        except Exception:
            return None

    t0 = time.time()
    kept = 0
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    with open(a.out, "w", encoding="utf-8") as fout:
        with concurrent.futures.ThreadPoolExecutor(max_workers=a.workers) as ex:
            for k, res in enumerate(ex.map(work, pool), 1):
                if res is not None:
                    fout.write(json.dumps(res, ensure_ascii=False) + "\n")
                    kept += 1
                if k % 100 == 0 or k == len(pool):
                    print(f"[{k}/{len(pool)}] kept={kept} ({100*kept/k:.1f}%) elapsed={(time.time()-t0)/60:.1f}m", flush=True)
    print(f"DONE: wrote {kept} clean guard-verified SFT examples to {a.out}", flush=True)


if __name__ == "__main__":
    main()
