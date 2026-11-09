"""Decision model (Clef-style, stage 1): typed features of a candidate trajectory -> calibrated P(correct).
Shared by scripts/decide.py (offline training / evaluation on judged runs) and the harness (A5 best-of-k pick).
Non-generative: a gradient-boosted model over features computed by code."""
from __future__ import annotations

import os
import pickle
import re

NUM = re.compile(r"(?<![\w.])-?\d[\d,]*\.?\d*%?")
ABSENT = re.compile(r"(cannot|could not|unable to|not possible|no (?:usable|such|data|information|field|column|record)|"
                    r"does not (?:contain|include|provide|report|list|state)|not (?:available|present|found|included|"
                    r"provided|reported|stated|supplied)|there is no|insufficient)", re.I)
HEDGE = re.compile(r"\b(approximately|about|roughly|likely|probably|may|might|appears|seems|assum)", re.I)
YES = re.compile(r"^\W*(yes|no)\b", re.I)
DIFF_KEYS = ("n_err", "backed", "calls", "absent", "words", "n_nums", "last_err")


def nums(text: str) -> set:
    out = set()
    for m in NUM.findall(text or ""):
        t = m.replace(",", "").rstrip("%")
        try:
            out.add(round(float(t), 2))
        except ValueError:
            pass
    return out


def feats(r: dict) -> dict:
    turns = r.get("turns", [])
    code = [t for t in turns if t.get("kind") == "code"]
    outs = " ".join(t.get("out", "") for t in code)
    err = [t for t in code if re.search(r"Traceback|Error:|NOT VALID|TIMEOUT", t.get("out", ""))]
    ans = r.get("answer") or ""
    an, on = nums(ans), nums(outs)
    return {
        "calls": r.get("calls", 0), "gen_k": r.get("gen_tokens", 0) / 1000, "n_code": len(code), "n_err": len(err),
        "err_share": len(err) / max(1, len(code)),
        "last_err": 1.0 if code and re.search(r"Traceback|Error:|NOT VALID", code[-1].get("out", "")) else 0.0,
        "n_dup": sum(1 for t in turns if t.get("kind") == "dup"),
        "n_noaction": sum(1 for t in turns if t.get("kind") == "noaction"),
        "numcheck": float(any(t.get("kind") == "numcheck" for t in turns)),
        "absent_turn": float(any(t.get("kind") == "absent" for t in turns)),
        "nofinal": float(r.get("status") != "ok" or not ans),
        "absent": float(bool(ABSENT.search(ans[:400]))), "hedge": float(bool(HEDGE.search(ans))),
        "yesno": float(bool(YES.search(ans))), "words": len(ans.split()), "n_nums": len(an),
        "backed": len(an & on) / len(an) if an else 1.0,
        "unbacked": len(r.get("unbacked_final") or []), "n_ev": len(r.get("evidence") or []),
        "out_chars_k": len(outs) / 1000,
        "budget_hit": float(r.get("calls", 0) >= 14 or r.get("gen_tokens", 0) >= 11500),
    }


def pair_feats(a: dict, b: dict) -> dict:
    na, nb = nums(a.get("answer", "")), nums(b.get("answer", ""))
    ya, yb = YES.search(a.get("answer") or ""), YES.search(b.get("answer") or "")
    return {"num_jacc": len(na & nb) / len(na | nb) if (na | nb) else 1.0,
            "num_cover": len(na & nb) / len(na) if na else 1.0,
            "verdict_agree": float(bool(ya and yb and ya.group(1).lower() == yb.group(1).lower())),
            "verdict_conflict": float(bool(ya and yb and ya.group(1).lower() != yb.group(1).lower()))}


def cand_vector(r: dict, other: dict) -> dict:
    f = feats(r)
    f.update(pair_feats(r, other))
    fo = feats(other)
    f.update({"d_" + k: f[k] - fo[k] for k in DIFF_KEYS})
    return f


_MODEL = None


def _model():
    global _MODEL
    if _MODEL is None:
        p = os.environ.get("G4G_DECIDE", "")
        _MODEL = pickle.load(open(p, "rb")) if p and os.path.exists(p) else False
    return _MODEL


def heuristic(r: dict) -> float:
    f = feats(r)
    return f["backed"] - f["absent"] - 0.2 * f["last_err"] - f["nofinal"]


def pick(cands: list[dict]) -> tuple[int, list[float]]:
    """Index of the candidate to submit + its scores. Model (G4G_DECIDE pickle) if present, else the heuristic."""
    ok = [c for c in cands if c.get("answer")]
    if len(cands) == 1 or len(ok) <= 1:
        i = next((k for k, c in enumerate(cands) if c.get("answer")), 0)
        return i, [1.0 if k == i else 0.0 for k in range(len(cands))]
    m = _model()
    scores = []
    for k, c in enumerate(cands):
        other = cands[1 - k] if len(cands) == 2 else max((x for j, x in enumerate(cands) if j != k),
                                                           key=lambda x: len(x.get("answer") or ""))
        if m:
            v = cand_vector(c, other)
            x = [[v[key] for key in m["keys"]]]
            scores.append(float(m["cls"].predict_proba(x)[0, 1]) if c.get("answer") else -1.0)   # calibrated P(correct)
        else:
            scores.append(heuristic(c) if c.get("answer") else -9.0)
    best = max(range(len(cands)), key=lambda k: (scores[k], -k))
    return best, scores
