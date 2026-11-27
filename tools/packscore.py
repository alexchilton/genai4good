"""Scoring of a pack answer against its gold (tools/run_packs.py, tools/rescore_packs.py)."""
import re

NUM = re.compile(r"-?\d[\d,]*(?:\.\d+)?")


def gold_numbers(text):
    """The gold answer's figures that carry information: decimals and numbers of 2+ digits, years kept only when the
    answer is mostly dates is not worth the trouble, so 4-digit years 1900-2099 are left out."""
    out = []
    for mt in NUM.finditer(text):
        x, i, j = mt.group(), mt.start(), mt.end()
        before = text[max(0, i - 2):i]
        if re.search(r"[A-Za-z0-9_]$", before) or re.fullmatch(r"[A-Za-z0-9]-", before) or \
                (j < len(text) and re.match(r"[A-Za-z_]", text[j])):
            continue                             # a piece of an ID: APP-2024-009, S03, T06, BE-270323, 2b
        if x.startswith("-") and re.search(r"[A-Za-z0-9]$", text[max(0, i - 1):i]):
            continue
        if re.fullmatch(r"0\d+", x):
            continue                             # '06', '003': codes, not quantities
        v = x.replace(",", "")
        if "." not in v and len(v.lstrip("-")) < 2:
            continue
        if re.fullmatch(r"(19|20)\d\d", v):
            continue
        out.append(v)
    return list(dict.fromkeys(out))


def hit(v, text):
    dec = len(v.split(".")[1]) if "." in v else 0
    want = abs(float(v))
    for x in NUM.findall(text):
        try:
            n = abs(float(x.replace(",", "")))
        except ValueError:
            continue
        if round(n, dec) == round(want, dec):
            return True
    return False


def lead(text):
    m = re.match(r"\s*(yes|no)\b", text, re.I)
    return m.group(1).lower() if m else None


def score(gold, ans):
    gn = gold_numbers(gold)
    got = [hit(v, ans) for v in gn]
    gl, al = lead(gold), lead(ans)
    parts = got + ([gl == al] if gl else [])
    return (sum(parts) / len(parts) if parts else None), gn, got, gl, al
