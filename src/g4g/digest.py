"""X20 convention digest: the pack guides (methods / readme / analysis / dictionary / metadata notes) already sit in
the dossier in full, but the small model often misses the one rule that decides the answer (kW per 15-minute label
-> kWh = kW / 4; a power factor stored as a fraction; a code that means 'missing'; inclusive thresholds). Code
ranks the guide sentences by overlap with the question's content words plus convention cue words and repeats the
top few verbatim right above the task. Purely lexical, no model involved."""
from __future__ import annotations

import math
import os
import re
from collections import Counter

from g4g import kit as _kit

_STOP = set("""a an the of to in on for and or is are was were be been by with as at from that this these those it its
which what how many much do does did can could should would will we our you your i my me any all each per than then
there their them they if not no yes into over under between within about using use used give show tell please""".split())
_CUE = re.compile(r"(?i)\b(unit|units|kwh|kw|mwh|gwh|percent|percentage|fraction|ratio|divide|divided|multiply|"
                  r"round|rounded|decimal|inclusive|exclusive|exclude|excluded|include|missing|null|blank|code|coded|"
                  r"means|defined|definition|denote|convention|stored|recorded|label|labels|timestamp|local time|utc|"
                  r"interval|period|financial year|calendar|scope|only|not|never|must|always|negative|zero|-1|nodata|"
                  r"metre|meter|feet|ftus|crs|epsg|per|average|mean|median|sum|total|count)\b")
_DOC = re.compile(r"(?i)guide|readme|method|analysis|metadata|dictionary|notes|codes|catalogue|definitions|about")


def _sentences(text: str):
    text = re.sub(r"[ \t]+", " ", text)
    for block in re.split(r"\n\s*\n", text):
        block = block.strip()
        if not block:
            continue
        lines = block.split("\n")
        if all(l.lstrip().startswith(("-", "*", "|")) or len(l) < 200 for l in lines) and len(lines) > 1:
            for l in lines:                       # bullets / table rows / short lines: one unit each
                if len(l.strip()) > 25:
                    yield l.strip()
            continue
        for s in re.split(r"(?<=[.;!?])\s+(?=[A-Z0-9\"'(])", " ".join(lines)):
            if len(s.strip()) > 25:
                yield s.strip()


def digest(question: str, context: str = "", k: int = 6, max_chars: int = 1600) -> str:
    sents = []
    for sid, p in _kit.FILES.items():
        n = _kit.NAMES.get(sid, os.path.basename(p))
        ext = n.rsplit(".", 1)[-1].lower()
        if ext not in ("md", "txt", "json", "xml", "html") or (ext in ("json", "xml", "html") and not _DOC.search(n)):
            continue
        try:
            pp = _kit._path(sid)
            if os.path.getsize(pp) > 400_000:
                continue
            t = open(pp, encoding="utf-8", errors="replace").read()
        except Exception:
            continue
        if ext == "json":
            t = re.sub(r'[{}\[\]"]+', " ", t).replace("\\n", "\n")
        sents += [(n, s[:400]) for s in _sentences(t)]
    if not sents:
        return ""
    words = lambda s: [w for w in re.findall(r"[a-z0-9]+(?:[._-][a-z0-9]+)*", s.lower()) if w not in _STOP and len(w) > 1]
    toks = [words(s) for _, s in sents]
    df = Counter(w for ts in toks for w in set(ts)); N = len(sents)
    q = set(words(question)) | (set(words(context)) & set(df))
    scored = []
    for (n, s), ts in zip(sents, toks):
        c = Counter(ts)
        base = sum(math.log(1 + N / (1 + df[w])) for w in q if w in c)
        if base <= 0:
            continue
        cue = len(_CUE.findall(s))
        scored.append((base * (1 + 0.15 * min(cue, 6)), n, s))
    scored.sort(key=lambda x: -x[0])
    out, used, seen = [], 0, set()
    for sc, n, s in scored:
        key = s[:60].lower()
        if key in seen:
            continue
        seen.add(key)
        line = f"- [{n}] {s}"
        if used + len(line) > max_chars:
            continue
        out.append(line); used += len(line)
        if len(out) >= k:
            break
    return "\n".join(out)


def brief(question: str, context: str = "") -> None:
    s = digest(question, context)
    print(s if s else "no guide sentences")
