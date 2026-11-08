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
