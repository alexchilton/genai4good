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
