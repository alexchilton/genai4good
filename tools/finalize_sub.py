"""STANDING RULE: every submission file that may be uploaded goes through this script (and only its output is uploaded).
Why: Zindi's scorer rejects files with 'junk' rows ("unexpected error during scoring"); what scored for another team: exactly 1 evidence
line <= 240 chars, 3 fields 'SRC_id | locator | claim' with no extra '|', one-paragraph answer <= ~600 chars with no '- ' or '#' lines,
a real source id on every row, ~230 kB. Our C4W_safe / min / cap / one / tight / plain files (3-6 evidence lines, markup characters,
a '/' answer, raw XML in a locator) all failed.
Rules applied: ASCII only; markup/comparison symbols -> words ('<=' at most, '<' less than, '&' and, quotes -> '); '{}' '\' backtick '$' neutralised;
answers one paragraph <= 580 chars cut at a sentence end; degenerate answers (< 3 letters, except a bare 'No.') replaced by a plain sentence; exactly 1 evidence line
(the first) with a real SRC id belonging to the question (else the question's first Source_ID + 'consulted'), locator <= 80, line <= 240,
no stray '|'; every sample ID exactly once in sample order.
usage: python finalize_sub.py in.md out.md --sample SampleSubmission.md --test Test.csv [--answer-cap 580]"""
import argparse, ast, csv, re, sys, unicodedata
ap = argparse.ArgumentParser(); ap.add_argument("src"); ap.add_argument("dst")
ap.add_argument("--sample", required=True); ap.add_argument("--test", required=True); ap.add_argument("--answer-cap", type=int, default=580)
ap.add_argument("--max-bytes", type=int, default=250000)  # 0 = no byte cap (24 Nov: 493 KiB scored cleanly on Zindi)
ap.add_argument("--max-ev", type=int, default=1)          # >1 = precision-filtered multi-evidence lines per row
a = ap.parse_args()
REP = {"\u00b2": "2", "\u00b3": "3", "\u2013": "-", "\u2014": "-", "\u2212": "-", "\u2018": "'", "\u2019": "'", "\u201c": "'", "\u201d": "'", "\u00b0": " deg",
       "\u00d7": "x", "\u00f7": "/", "\u2265": " at least ", "\u2264": " at most ", "\u00b1": "+/-", "\u2026": "...", "\u00b5": "u", "\u20ac": "EUR ", "\u00a3": "GBP ",
       "\u2192": " to ", "\u2248": "about ", "\u00a0": " ", "\u2030": " per mille"}
def plain(s):
    for k, v in REP.items(): s = s.replace(k, v)
    s = unicodedata.normalize("NFKD", s); s = "".join(c for c in s if not unicodedata.combining(c))
    s = s.replace("{", "(").replace("}", ")").replace("\\", "/").replace("`", "'").replace("$", "USD ")
    s = s.replace("<=", " at most ").replace(">=", " at least ").replace("->", " to ").replace("=>", " to ")
    s = re.sub(r"\s*<\s*", " less than ", s); s = re.sub(r"\s*>\s*", " greater than ", s)
    s = s.replace("&", " and ").replace("*", "").replace("~", "about ").replace("^", "").replace("#", "no. ")
    s = s.replace("[", "(").replace("]", ")").replace('"', "'")
    s = re.sub(r"\(\s*\)", "", s); s = re.sub(r"[^\x20-\x7e]", " ", s)
    return re.sub(r" {2,}", " ", s).strip()
def cut(x, n):
    if len(x) <= n: return x
    c = x[:n]; m = max(c.rfind(". "), c.rfind("? "), c.rfind("! "))
    if c.endswith((".", "?", "!")): m = max(m, n - 1)
    if m >= 0.4 * n: return c[:m + 1].strip()
    return (c[:c.rfind(" ")] if " " in c else c).rstrip(" ,;:") + "..."
Q = {r["ID"]: r for r in csv.DictReader(open(a.test, encoding="utf-8"))}
def sids(i):
    s = Q[i]["Source_IDs"]
    try: v = ast.literal_eval(s)
    except Exception: v = re.findall(r"SRC_\w+", s)
    return [x for x in v if isinstance(x, str)] or re.findall(r"SRC_\w+", s)
order = re.findall(r"^## (\S+)\s*$", open(a.sample, encoding="utf-8").read(), re.M)
t = open(a.src, encoding="utf-8").read(); src = {}
for b in re.split(r"^## ", t, flags=re.M)[1:]:
    i, _, r = b.partition("\n"); an, _, ev = r.partition("### Evidence"); src[i.strip()] = (an, [l for l in ev.strip().splitlines() if l.strip()])
NUM_RE = re.compile(r"\b\d[\d,]*(?:\.\d+)?\b")
WORD_RE = re.compile(r"[a-z]{4,}")
STOP_W = {"that", "this", "with", "from", "have", "were", "been", "they", "their", "there", "which", "where", "when", "what", "does", "into", "than", "then", "also", "only", "both", "each", "more", "most", "some", "such", "about", "after", "before", "between", "under", "over", "records", "rows", "file", "data", "table", "value", "values", "total"}
def _nums(s):
    return {x.replace(",", "") for x in NUM_RE.findall(s) if len(x.replace(",", "").replace(".", "")) >= 2 and not re.fullmatch(r"(19|20)\d\d", x)}
def _words(s):
    return {w for w in WORD_RE.findall(s.lower()) if w not in STOP_W}
def build(acap, ccap, lcap=80):
  out = ["# Submission\n\n"]; stats = dict(degenerate=0, bad_sid=0, no_ev=0, missing_id=0, answers_cut=0)
  line_cap = 360 if a.max_ev > 1 else 240
  for i in order:
    an, ev = src.get(i, ("", []))
    if i not in src: stats["missing_id"] += 1
    x = plain(" ".join(an.split())); x = re.sub(r"^(?:[-*#>]+\s+|\d+[.)]\s+)+", "", x)   # a leading bullet/heading marker would read as markup
    if len(re.findall(r"[A-Za-z]", x)) < 3 and not re.fullmatch(r"(?i)no\.?", x):   # a bare 'No.' is a verdict, not junk (m10 ffb8fe3f lost it)
        x = ("The value is " + x + ".") if re.search(r"\d", x) else "The supplied sources do not allow a reliable answer to be given for this question."; stats["degenerate"] += 1
    c = cut(x, acap); stats["answers_cut"] += c != x; x = c
    ok = sids(i); cands = []; seen = set()
    for idx, l in enumerate(ev):
        p = [plain(v) for v in l.lstrip("- ").split("|", 2)]
        if len(p) != 3: continue
        sid = p[0].replace(" ", "")
        if sid not in ok: continue
        loc, cl = p[1].replace("|", "/"), p[2].replace("|", "/")
        if len(loc) > lcap: loc = loc[:lcap]; loc = (loc[:loc.rfind(" ")] if " " in loc else loc).rstrip(" ,;:")
        loc = loc or "source files"
        if len(re.findall(r"[A-Za-z0-9]", cl)) < 3: cl = "consulted: " + loc
        cl = cut(cl, ccap)
        key = (sid, loc.lower())
        if key in seen: continue
        seen.add(key); cands.append((idx, sid, loc, cl))
        if a.max_ev == 1: break
    if not cands:
        stats["bad_sid" if ev else "no_ev"] += 1
        cands = [(0, ok[0], "source files", "consulted; see the answer")]
    chosen = [cands[0]]
    if a.max_ev > 1 and len(cands) > 1:
        ans_n, ans_w = _nums(x), _words(x)
        cov_n = ans_n & _nums(cands[0][3] + " " + cands[0][2])
        cov_s = {cands[0][1]}
        rest = cands[1:]
        while len(chosen) < a.max_ev and rest:
            scored = []
            for j, (_, sid, loc, cl) in enumerate(rest):
                new_n = len((ans_n & _nums(cl + " " + loc)) - cov_n)
                new_s_w = len(ans_w & _words(cl + " " + loc)) if sid not in cov_s else 0
                if new_n > 0 or new_s_w >= 2:
                    scored.append(((new_n, 1 if sid not in cov_s else 0, new_s_w, -j), j))
            if not scored: break
            pick = rest.pop(max(scored)[1])
            chosen.append(pick); cov_n |= (ans_n & _nums(pick[3] + " " + pick[2])); cov_s.add(pick[1])
    lines = []
    for _, sid, loc, cl in chosen:
        line = f"- {sid} | {loc} | {cl}"
        if len(line) > line_cap:
            room = line_cap - len(f"- {sid} | {loc} | ") - 3; cl2 = cl[:max(room, 10)]; cl2 = (cl2[:cl2.rfind(" ")] if " " in cl2 else cl2).rstrip(" ,;:")
            line = f"- {sid} | {loc} | {cl2}..."[:line_cap]
        lines.append(line)
    out.append(f"## {i}\n\n{x}\n\n### Evidence\n" + "\n".join(lines) + "\n\n")
  return "".join(out), stats
# size fit: shorten evidence claims first (they mostly repeat the answer), then lower the answer cap
if a.max_bytes <= 0:
    acap, ccap, lcap = a.answer_cap, 220, 120
    text, stats = build(acap, ccap, lcap)
else:
    for acap, ccap, lcap in [(a.answer_cap, 240, 80), (a.answer_cap, 120, 80), (a.answer_cap, 80, 60), (a.answer_cap, 50, 40)] + [(c, 50, 40) for c in range(a.answer_cap - 20, 199, -20)]:
        text, stats = build(acap, ccap, lcap)
        if len(text.encode()) <= a.max_bytes: break
print(f"size fit: answer cap {acap}, claim cap {ccap}, locator cap {lcap}")
open(a.dst, "w", encoding="utf-8", newline="\n").write(text)
# validate the written file
w = open(a.dst, "rb").read().decode("utf-8"); errs = []
if re.findall(r"^## (\S+)\s*$", w, re.M) != order: errs.append("ID headers differ from sample")
blk = re.split(r"^## ", w, flags=re.M)[1:]
line_cap = 360 if a.max_ev > 1 else 240
for b in blk:
    i, _, r = b.partition("\n"); an, _, ev = r.partition("### Evidence"); el = [l for l in ev.strip().splitlines() if l.strip()]
    an = an.strip()
    if not (1 <= len(el) <= a.max_ev): errs.append(f"{i[:8]}: {len(el)} evidence lines")
    elif any(l.count("|") != 2 or len(l) > line_cap or l[2:].split(" | ")[0] not in sids(i.strip()) for l in el): errs.append(f"{i[:8]}: bad evidence line")
    if len(an) > a.answer_cap or "\n" in an or re.search(r"(?m)^\s*(-|#|\*)\s", an) or not (re.search(r"[A-Za-z]{3}", an) or re.fullmatch(r"(?i)no\.?", an)): errs.append(f"{i[:8]}: bad answer")
if a.max_bytes > 0 and len(w.encode()) > a.max_bytes: errs.append(f"file is {len(w.encode())} bytes > {a.max_bytes}")
if any(ord(ch) > 127 for ch in w) or re.search(r"[<>*~\"&`$\{}\[\]]", w.replace("### Evidence", "").replace("## ", "")): errs.append("forbidden characters present")
print(f"{a.dst}: {len(blk)} blocks, {len(w.encode())//1024} KB, fixes {stats}, validation {'OK' if not errs else 'FAILED'}")
for e in errs[:10]: print("  -", e)
sys.exit(1 if errs else 0)
