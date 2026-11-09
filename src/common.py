"""Helpers that several fact modules used as identical copies. Copies that differ on purpose (other stem lengths,
stop lists) stay in their modules."""
import re

MONTHS = {m: i for i, m in enumerate("january february march april may june july august september october november december".split(), 1)}


def fmt(x, d=2):
    return f"{x:,.{d}f}"


def words(text, chars="a-zà-ÿ0-9", min_len=3, stem=None, stop=frozenset(), ordered=False):
    """The word set (or list, `ordered`) of a text: runs of `chars`, at least `min_len` long, not in `stop`, cut to their
    first `stem` letters. Each fact module passes the settings it matched with before the copies were merged."""
    ws = [w for w in re.findall(f"[{chars}]+", str(text).lower()) if len(w) >= min_len and w not in stop]
    if stem:
        ws = [w[:stem] for w in ws]
    return ws if ordered else set(ws)


def sentences(text):
    """Split at '. ', '! ', '? ' before a capital, never inside an open quotation: 'marked “Fire Eng. Ho.” in block L'
    is one sentence (the writer's split kept "For the fire-engine house marked “Fire Eng." as a whole answer, Test 0f22c57c)."""
    out, start, depth, straight = [], 0, 0, 0
    for m in re.finditer(r"[“”]|(?<!\d)\"|(?<=[.!?])\s+(?=[A-Z])", text):   # 7" is inches, not a quote
        ch = m.group(0)
        if ch == "“":
            depth += 1
        elif ch == "”":
            depth = max(depth - 1, 0)
        elif ch == '"':
            straight ^= 1
        elif not depth and not straight:
            out.append(text[start:m.start()]); start = m.end()
    out.append(text[start:])
    return out


COMPARE_Q = __import__("re").compile(r"\bwhich\b[^?]*\b(?:higher|larger|greater|more|lower|smaller|fewer|less|bigger)\b"
                                     r"|\b(?:higher|larger|greater|bigger|lower|smaller|more|fewer)\b[^?]*\bthan\b|\bcompare|\bbetween\b[^?]*\band\b", __import__("re").I)


def compare_line(metric, values, unit="", d=2):
    """'raw >= 6 m area: North quay 19,654.38 m2 > Eastern blocks 15,779.44 m2; highest: North quay.' The 3B read two
    values right and named the wrong one as larger (f1a37565, 539eea94), so Python states the order."""
    vs = sorted(values, key=lambda t: -t[1])
    u = f" {unit}" if unit else ""
    order = " > ".join(f"{k} {fmt(v, d)}{u}" for k, v in vs) if len({v for _, v in vs}) == len(vs) else \
        "; ".join(f"{k} {fmt(v, d)}{u}" for k, v in vs)
    top = [k for k, v in vs if v == vs[0][1]]
    return (f"Comparison, {metric}: {order}; highest: {top[0]}, lowest: {vs[-1][0]}." if len(top) == 1
            else f"Comparison, {metric}: {order}; tie between {' and '.join(top)}.")
