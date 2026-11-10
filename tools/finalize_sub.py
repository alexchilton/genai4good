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
ap.add_argument("--max-bytes", type=int, default=250000)  # 9 Nov: all failed files >= 276 KB, passing ones 230-247 KB -> likely 256 KiB limit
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
def build(acap, ccap, lcap=80):
  out = ["# Submission\n\n"]; stats = dict(degenerate=0, bad_sid=0, no_ev=0, missing_id=0, answers_cut=0)
  for i in order:
    an, ev = src.get(i, ("", []))
    if i not in src: stats["missing_id"] += 1
    x = plain(" ".join(an.split())); x = re.sub(r"^(?:[-*#>]+\s+|\d+[.)]\s+)+", "", x)   # a leading bullet/heading marker would read as markup
    if len(re.findall(r"[A-Za-z]", x)) < 3 and not re.fullmatch(r"(?i)no\.?", x):   # a bare 'No.' is a verdict, not junk (m10 ffb8fe3f lost it)
        x = ("The value is " + x + ".") if re.search(r"\d", x) else "The supplied sources do not allow a reliable answer to be given for this question."; stats["degenerate"] += 1
    c = cut(x, acap); stats["answers_cut"] += c != x; x = c
    ok = sids(i); sid = loc = cl = None
    for l in ev:
        p = [plain(v) for v in l.lstrip("- ").split("|", 2)]
        if len(p) == 3 and p[0].replace(" ", "") in ok: sid, loc, cl = p[0].replace(" ", ""), p[1].replace("|", "/"), p[2].replace("|", "/"); break
    if sid is None:
        stats["bad_sid" if ev else "no_ev"] += 1; sid, loc, cl = ok[0], "source files", "consulted; see the answer"
    if len(loc) > lcap: loc = loc[:lcap]; loc = (loc[:loc.rfind(" ")] if " " in loc else loc).rstrip(" ,;:")
    loc = loc or "source files"
    if len(re.findall(r"[A-Za-z0-9]", cl)) < 3: cl = "consulted: " + loc
    cl = cut(cl, ccap)
    line = f"- {sid} | {loc} | {cl}"
    if len(line) > 240:
        room = 240 - len(f"- {sid} | {loc} | ") - 3; cl = cl[:max(room, 10)]; cl = (cl[:cl.rfind(" ")] if " " in cl else cl).rstrip(" ,;:")
        line = f"- {sid} | {loc} | {cl}..."[:240]
    out.append(f"## {i}\n\n{x}\n\n### Evidence\n{line}\n\n")
  return "".join(out), stats
# size fit: shorten evidence claims first (they mostly repeat the answer), then lower the answer cap
for acap, ccap, lcap in [(a.answer_cap, 240, 80), (a.answer_cap, 120, 80), (a.answer_cap, 80, 60), (a.answer_cap, 50, 40)] + [(c, 50, 40) for c in range(a.answer_cap - 20, 199, -20)]:
    text, stats = build(acap, ccap, lcap)
    if len(text.encode()) <= a.max_bytes: break
print(f"size fit: answer cap {acap}, claim cap {ccap}, locator cap {lcap}")
open(a.dst, "w", encoding="utf-8", newline="\n").write(text)
# validate the written file
w = open(a.dst, "rb").read().decode("utf-8"); errs = []
if re.findall(r"^## (\S+)\s*$", w, re.M) != order: errs.append("ID headers differ from sample")
blk = re.split(r"^## ", w, flags=re.M)[1:]
for b in blk:
    i, _, r = b.partition("\n"); an, _, ev = r.partition("### Evidence"); el = [l for l in ev.strip().splitlines() if l.strip()]
    an = an.strip()
    if len(el) != 1: errs.append(f"{i[:8]}: {len(el)} evidence lines")
    elif el[0].count("|") != 2 or len(el[0]) > 240 or el[0][2:].split(" | ")[0] not in sids(i.strip()): errs.append(f"{i[:8]}: bad evidence line")
    if len(an) > a.answer_cap or "\n" in an or re.search(r"(?m)^\s*(-|#|\*)\s", an) or not (re.search(r"[A-Za-z]{3}", an) or re.fullmatch(r"(?i)no\.?", an)): errs.append(f"{i[:8]}: bad answer")
if len(w.encode()) > a.max_bytes: errs.append(f"file is {len(w.encode())} bytes > {a.max_bytes}")
if any(ord(ch) > 127 for ch in w) or re.search(r"[<>*~\"&`$\{}\[\]]", w.replace("### Evidence", "").replace("## ", "")): errs.append("forbidden characters present")
print(f"{a.dst}: {len(blk)} blocks, {len(w.encode())//1024} KB, fixes {stats}, validation {'OK' if not errs else 'FAILED'}")
for e in errs[:10]: print("  -", e)
sys.exit(1 if errs else 0)
