"""Helpers that several fact modules used as identical copies. Copies that differ on purpose (other stem lengths,
stop lists) stay in their modules."""
import re

MONTHS = {m: i for i, m in enumerate("january february march april may june july august september october november december".split(), 1)}


def fmt(x, d=2):
    return f"{x:,.{d}f}"


def words(text):
    return {w for w in re.findall(r"[a-zà-ÿ0-9]{3,}", text.lower())}
