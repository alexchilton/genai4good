"""B2 decision model, stage 1 (Clef-style, CPU): calibrated P(correct) for a candidate answer from typed features of
its trajectory; used to pick between candidates (best-of-k) and to gate actions. Trained on judged on-policy runs
(T1 pools: two seeds per question), evaluated by question-grouped cross-validation.

usage: python decide.py --pairs runs/t1c3/d1_rft_poolA_s1:runs/t1c3/d1_rft_poolA_s2 ... [--save runs/decide/m1.pkl]
Reports per pool and overall: mean score of seed 1, seed 2, random pick, oracle pick, heuristic picks, model pick;
AUC and Brier of P(score >= 0.8)."""
from __future__ import annotations

import argparse
import json
import os
import pickle
import re
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from g4g.decision import cand_vector  # noqa: E402


def load(run: str) -> tuple[dict, dict]:
    sc = {}
    jp = Path(run) / "judge.jsonl"
    if not jp.exists():
        jp = Path(run) / "judge_j1n.jsonl"
    for l in open(jp, encoding="utf-8"):
        d = json.loads(l)
        sc[d["id"]] = d.get("score")
    recs = {}
    for p in (Path(run) / "rec").glob("*.json"):
        r = json.load(open(p, encoding="utf-8"))
        recs[r["id"]] = r
    return recs, sc


def build(pairs):
    rows, groups, y, pool_of, side = [], [], [], [], []
    for pa in pairs:
        a, b = pa.split(":")
        ra, sa = load(a)
        rb, sb = load(b)
        pool = os.path.basename(a.rstrip("/")).rsplit("_s", 1)[0]
        for qid in sorted(set(ra) & set(rb) & set(sa) & set(sb)):
            if sa[qid] is None or sb[qid] is None:
                continue
            for k, (r, o, s) in enumerate(((ra[qid], rb[qid], sa[qid]), (rb[qid], ra[qid], sb[qid]))):
                f = cand_vector(r, o)
                rows.append(f); groups.append(f"{pool}:{qid}"); y.append(float(s)); pool_of.append(pool); side.append(k)
    keys = list(rows[0])
    X = np.array([[r[k] for k in keys] for r in rows], dtype=float)
    return X, np.array(y), np.array(groups), np.array(pool_of), np.array(side), keys


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pairs", nargs="+", required=True)
    ap.add_argument("--save", default="")
    ap.add_argument("--thr", type=float, default=0.8)
    a = ap.parse_args()
    X, y, g, pool, side, keys = build(a.pairs)
    from sklearn.model_selection import GroupKFold
    from sklearn.metrics import roc_auc_score, brier_score_loss
    import lightgbm as lgb
    yb = (y >= a.thr).astype(int)
    p_cls = np.zeros(len(y)); p_reg = np.zeros(len(y))
    for tr, te in GroupKFold(n_splits=5).split(X, y, g):
        m = lgb.LGBMClassifier(n_estimators=300, learning_rate=0.03, num_leaves=15, min_child_samples=20,
                               subsample=0.8, subsample_freq=1, colsample_bytree=0.8, verbose=-1)
        m.fit(X[tr], yb[tr]); p_cls[te] = m.predict_proba(X[te])[:, 1]
        r = lgb.LGBMRegressor(n_estimators=300, learning_rate=0.03, num_leaves=15, min_child_samples=20,
                              subsample=0.8, subsample_freq=1, colsample_bytree=0.8, verbose=-1)
        r.fit(X[tr], y[tr]); p_reg[te] = r.predict(X[te])
    print(f"n={len(y)} candidates, {len(set(g))} questions; P(score>={a.thr}) AUC {roc_auc_score(yb, p_cls):.3f} "
          f"Brier {brier_score_loss(yb, p_cls):.3f} (base rate {yb.mean():.3f}); regression r {np.corrcoef(p_reg, y)[0, 1]:.3f}")
    ki = {k: i for i, k in enumerate(keys)}

    def pick(score_fn, name, pools=None):
        res = {}
        for pl in sorted(set(pool)) + ["ALL"]:
            sel = (pool == pl) if pl != "ALL" else np.ones(len(y), bool)
            idx = np.where(sel)[0]
            by = {}
            for i in idx:
                by.setdefault(g[i], []).append(i)
            vals = []
            for q, ii in by.items():
                if len(ii) != 2:
                    continue
                s = [score_fn(i) for i in ii]
                vals.append(y[ii[0]] if s[0] >= s[1] else y[ii[1]])     # ties -> the seed-1 candidate
            res[pl] = np.mean(vals) if vals else float("nan")
        return res

    rng = np.random.default_rng(0)
    rand = rng.random(len(y))
    table = {
        "seed1": pick(lambda i: 1 - side[i], "seed1"),
        "seed2": pick(lambda i: side[i], "seed2"),
        "random": pick(lambda i: rand[i], "random"),
        "oracle": pick(lambda i: y[i], "oracle"),
        "h:fewer_err": pick(lambda i: -X[i, ki["n_err"]] - 0.1 * X[i, ki["calls"]], "h1"),
        "h:backed-absent": pick(lambda i: X[i, ki["backed"]] - X[i, ki["absent"]] - 0.2 * X[i, ki["last_err"]], "h2"),
        "model:cls": pick(lambda i: p_cls[i], "cls"),
        "model:reg": pick(lambda i: p_reg[i], "reg"),
    }
    pools = sorted(set(pool)) + ["ALL"]
    print("policy".ljust(18) + "".join(p[:16].rjust(17) for p in pools))
    for k, v in table.items():
        print(k.ljust(18) + "".join(f"{v[p]:17.3f}" for p in pools))
    if a.save:
        import lightgbm as lgb
        m = lgb.LGBMRegressor(n_estimators=300, learning_rate=0.03, num_leaves=15, min_child_samples=20,
                              subsample=0.8, subsample_freq=1, colsample_bytree=0.8, verbose=-1).fit(X, y)
        mc = lgb.LGBMClassifier(n_estimators=300, learning_rate=0.03, num_leaves=15, min_child_samples=20,
                                subsample=0.8, subsample_freq=1, colsample_bytree=0.8, verbose=-1).fit(X, yb)
        Path(a.save).parent.mkdir(parents=True, exist_ok=True)
        pickle.dump({"reg": m, "cls": mc, "keys": keys, "thr": a.thr}, open(a.save, "wb"))
        imp = sorted(zip(m.feature_importances_, keys), reverse=True)[:12]
        print("saved", a.save, "top features:", ", ".join(f"{k}:{v}" for v, k in imp))


if __name__ == "__main__":
    main()
