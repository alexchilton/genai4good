"""X1 output contract (code owns the output side; generic, no pack-specific content).

- numbers_in / unbacked: every number written in ANSWER must be backed by a code output, the question or the Context
  (within the written rounding, allowing common unit factors and fraction<->percent).
- code_evidence: evidence lines built from the executed turns (files opened, sheet/column/key names used, the answer
  sentence each output supports) plus the guide sentence that best matches the convention in the Context.
- fix_claims: evidence lines whose claim is missing or equals the locator get the answer sentence they support.
"""
from __future__ import annotations

import re

NUM_RE = re.compile(r"(?<![\w/.\-])(-?\d{1,3}(?:,\d{3})+(?:\.\d+)?|-?\d+(?:\.\d+)?)(\s?%)?(?![\w/])")
FACTORS = (1, 100, 0.01, 1000, 0.001, 1e6, 1e-6, 1e4, 1e-4)
GUIDE_WORDS = ("guide", "readme", "analysis", "metadata", "definition", "method", "notes")


def numbers_in(text: str):
    """(raw, value, decimals, is_percent) for each standalone number."""
    out = []
    for m in NUM_RE.finditer(text or ""):
        raw = m.group(1)
        try:
            v = float(raw.replace(",", ""))
        except ValueError:
            continue
        d = len(raw.split(".")[1]) if "." in raw else 0
        out.append((raw, v, d, bool(m.group(2))))
    return out


def _trivial(v: float, d: int) -> bool:
    return d == 0 and (abs(v) <= 12 or 1800 <= v <= 2100)       # small counts / ordinals and years


def corpus_values(texts) -> list[float]:
    vals = []
    for t in texts:
        vals += [v for _, v, _, _ in numbers_in(t)]
    return vals


def backed(v: float, d: int, vals: list[float]) -> bool:
    tol = 0.5 * 10 ** (-d) + 1e-9
    for c in vals:
        for f in FACTORS:
            if abs(c * f - v) <= tol:
                return True
    return False


def unbacked(answer: str, rec: dict, q: dict, limit: int = 8) -> list[str]:
    texts = [t.get("out", "") for t in rec.get("turns", []) if t.get("kind") == "code"]
    texts += [q.get("Question", ""), q.get("Context", "")]
    vals = corpus_values(texts)
    bad = []
    for raw, v, d, _ in numbers_in(answer):
        if _trivial(v, d) or backed(v, d, vals):
            continue
        if raw not in bad:
            bad.append(raw)
    return bad[:limit]


# ------------------------------------------------------------------------------------------- evidence by code
def sentences(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+(?=[A-Z0-9])", (text or "").strip()) if s.strip()]


def _support_sentence(answer: str, out: str) -> str:
    """The answer sentence that contains a number printed in this output (else the first sentence)."""
    sents = sentences(answer)
    if not sents:
        return ""
    vals = corpus_values([out])
    for s in sents:
        for _, v, d, _ in numbers_in(s):
            if not _trivial(v, d) and backed(v, d, vals):
                return s
    return sents[0]


def _profile_names(prof: dict) -> set[str]:
    names = set(prof.get("sheets", {}) or {})
    for lyr in (prof.get("layers") or {}).values():
        names |= set(lyr.get("fields", []))
    names |= set((prof.get("tables") or {}))
    return names


def _locator(src, code: str, prof: dict) -> str:
    quoted = re.findall(r"['\"]([^'\"\n]{1,60})['\"]", code)
    known = _profile_names(prof)
    parts = [src.name]
    sheets = [x for x in quoted if x in (prof.get("sheets") or {})]
    if sheets:
        parts.append("sheet " + ", ".join(dict.fromkeys(sheets)))
    cells = [x for x in quoted if re.fullmatch(r"[A-Z]{1,3}\d{1,6}(?::[A-Z]{1,3}\d{1,6})?", x)]
    if cells:
        parts.append("cells " + ", ".join(dict.fromkeys(cells)))
    cols = [x for x in quoted if x in known and x not in sheets]
    keys = re.findall(r"\[\s*['\"]([^'\"]{1,40})['\"]\s*\]\s*==\s*['\"]([^'\"]{1,60})['\"]", code)
    if keys:
        parts.append(", ".join(f"{k}={v}" for k, v in dict.fromkeys(keys)))
    elif cols:
        parts.append("fields " + ", ".join(list(dict.fromkeys(cols))[:4]))
    return ", ".join(parts)


def _guide_line(srcs, q: dict, read_text) -> str | None:
    want = set(re.findall(r"[a-z]{4,}", (q.get("Context", "") + " " + q.get("Question", "")).lower()))
    best, best_s = None, 0
    for s in srcs:
        if not any(w in s.name.lower() for w in GUIDE_WORDS):
            continue
        try:
            txt = read_text(s)
        except Exception:
            continue
        for sent in re.split(r"(?<=[.!?])\s+|\n+", txt):
            sent = sent.strip()
            if sent.startswith("#") or sent.startswith("|"):        # headings / table rows are not conventions
                continue
            sent = re.sub(r"^[-*•\d.)\s]+", "", sent).strip()
            if not (25 <= len(sent) <= 400) or len(sent.split()) < 6:
                continue
            if not re.search(r"[.!?:;]$", sent) and sent.istitle():
                continue
            score = len(want & set(re.findall(r"[a-z]{4,}", sent.lower())))
            if score > best_s:
                best, best_s = (s, sent), score
    if not best or best_s < 3:
        return None
    s, sent = best
    return f"- {s.id} | {s.name}, \"{sent[:90]}{'...' if len(sent) > 90 else ''}\" | states the convention applied: {sent[:200]}"


def code_evidence(rec: dict, srcs, answer: str, profile, read_text, q: dict | None = None, max_lines: int = 5) -> list[str]:
    by_name = sorted(((s.name, s) for s in srcs), key=lambda kv: -len(kv[0]))
    lines, used = [], set()
    for t in rec.get("turns", []):
        if t.get("kind") != "code" or re.search(r"Traceback|Error|TIMEOUT", t.get("out", "")):
            continue
        code, out = t.get("code", ""), t.get("out", "")
        hit = [s for s in srcs if s.id in code] + [s for n, s in by_name if n and n in code]
        for s in hit:
            if s.id in used:
                continue
            used.add(s.id)
            try:
                prof = profile(s)
            except Exception:
                prof = {}
            claim = _support_sentence(answer, out)
            lines.append(f"- {s.id} | {_locator(s, code, prof)} | {claim}")
    g = _guide_line(srcs, q or {}, read_text)
    if g and not any(g.split(" | ")[0] == l.split(" | ")[0] for l in lines):
        lines.append(g)
    return lines[:max_lines]


def fix_claims(lines: list[str], answer: str) -> list[str]:
    out = []
    for l in lines:
        parts = [p.strip() for p in l.lstrip("-").split("|")]
        if len(parts) < 3:
            continue
        sid, loc, claim = parts[0], parts[1], " | ".join(parts[2:])
        if not claim or claim == loc or "(no locator)" in loc:
            if "(no locator)" in loc:
                continue
            claim = _support_sentence(answer, loc) or claim
        out.append(f"- {sid} | {loc} | {claim}")
    return out


def merge_evidence(model_lines: list[str], code_lines: list[str], answer: str, max_lines: int = 6) -> list[str]:
    fixed = fix_claims(model_lines, answer)
    seen = {(l.split(" | ")[0], l.split(" | ")[1]) for l in fixed}
    for l in code_lines:
        key = (l.split(" | ")[0], l.split(" | ")[1])
        if key not in seen:
            fixed.append(l); seen.add(key)
    return fixed[:max_lines]
