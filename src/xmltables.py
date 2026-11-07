"""XML records as tables (NeTEx editions: StopPlace, LiftEquipment, EscalatorEquipment ...), so the table operations
count and filter them, plus a comparison of two editions of the same file family.

Every element type that carries an `id` attribute and occurs at least twice becomes one table: its attributes (status,
version ...), the text of its leaf children up to two levels down ('Location/Longitude'), and the id and Name of the
nearest ancestor that has an id (the station an equipment item belongs to). Namespaces are dropped. Cached per file.
"""
import collections
import json
import re

import pandas as pd

import catalog
import tools

CACHE = catalog.ROOT / "data" / "cache" / "xml"


def _local(tag):
    return tag.split("}")[-1] if isinstance(tag, str) else None


def element_tables(sid, min_count=2):
    """{element type: DataFrame} (cached)."""
    CACHE.mkdir(parents=True, exist_ok=True)
    c = CACHE / f"{sid}.pkl"
    if c.exists():
        return pd.read_pickle(c)
    from lxml import etree
    tree = etree.parse(str(tools.path(sid)), etree.XMLParser(huge_tree=True, recover=True))
    rows = collections.defaultdict(list)
    for e in tree.iter():
        name = _local(e.tag)
        if not name or e.get("id") is None:
            continue
        r = {k.split("}")[-1]: v for k, v in e.attrib.items()}
        for ch in e:
            cn = _local(ch.tag)
            if not cn or ch.get("id") is not None:
                continue
            if len(ch) == 0:
                if (ch.text or "").strip():
                    r.setdefault(cn, ch.text.strip())
            else:
                for g in ch:
                    gn = _local(g.tag)
                    if gn and len(g) == 0 and (g.text or "").strip() and g.get("id") is None:
                        r.setdefault(f"{cn}/{gn}", g.text.strip())
                    elif gn and len(g):
                        for h in g:
                            hn = _local(h.tag)
                            if hn and len(h) == 0 and (h.text or "").strip():
                                r.setdefault(f"{cn}/{gn}/{hn}", h.text.strip())
        p = e.getparent()
        while p is not None and p.get("id") is None:
            p = p.getparent()
        if p is not None:
            r["_parent_type"], r["_parent_id"] = _local(p.tag), p.get("id")
            pn = next((x for x in p if _local(x.tag) == "Name"), None)
            if pn is not None and (pn.text or "").strip():
                r["_parent_name"] = pn.text.strip()
        rows[name].append(r)
    out = {k: pd.DataFrame(v) for k, v in rows.items() if len(v) >= min_count}
    pd.to_pickle(out, c)
    return out


def is_record_xml(sid):
    try:
        return sum(len(d) for d in element_tables(sid).values()) >= 20
    except Exception:
        return False


def edition_facts(question, sids, dec=2):
    """-> [(fact line, sid, locator, quote)]: two XML files of one family (same element types): per element type the
    question names, ids in the older and newer edition, added, removed, shared and the net change (1dc0217e)."""
    xs = [s for s in sids if tools.name(s).lower().endswith(".xml") and is_record_xml(s)]
    if len(xs) < 2 or not re.search(r"edition|version|added|removed|disappear|grew|change|new(?:er)?|old(?:er)?|between", question, re.I):
        return []
    xs = sorted(xs, key=lambda s: tools.name(s))[:2]      # names carry the date (NeTEx_20261018 / NeTEx_20261102)
    a, b = element_tables(xs[0]), element_tables(xs[1])
    qs = {w[:5] for w in re.findall(r"[a-z]{4,}", re.sub(r"(?<=[a-z])(?=[A-Z])", " ", question).lower())}
    out, ua, ub, hit = [], set(), set(), []
    for t in sorted(set(a) & set(b)):
        words = {w[:5] for w in re.findall(r"[a-z]{4,}", re.sub(r"(?<=[a-z])(?=[A-Z])", " ", t).lower())}
        if not words & qs:
            continue
        ia, ib = set(a[t]["id"].astype(str)), set(b[t]["id"].astype(str))
        ua |= {(t, i) for i in ia}; ub |= {(t, i) for i in ib}; hit.append(t)
        out.append((f"{t} ids: {tools.name(xs[0])} {len(ia):,}, {tools.name(xs[1])} {len(ib):,}; added {len(ib - ia):,}, removed {len(ia - ib):,}, "
                    f"in both {len(ia & ib):,}; net change {len(ib) - len(ia):+,}.", xs[1], f"{tools.name(xs[1])}, {t}", f"added {len(ib - ia)} removed {len(ia - ib)}"))
    parents = {p for t in hit for p in b[t].get("_parent_type", pd.Series(dtype=str)).dropna().unique()}
    leaf = [t for t in hit if t not in parents]   # EquipmentPlace holds the lifts: counting it doubled the total
    ua = {x for x in ua if x[0] in leaf}; ub = {x for x in ub if x[0] in leaf}
    hit = leaf
    if len(hit) > 1:                              # "the equipment total": every matching type together
        out.insert(0, (f"{' + '.join(hit)} together: {tools.name(xs[0])} {len(ua):,}, {tools.name(xs[1])} {len(ub):,}; added {len(ub - ua):,}, "
                       f"removed {len(ua - ub):,}, in both {len(ua & ub):,}; net change {len(ub) - len(ua):+,}.", xs[1], f"{tools.name(xs[1])}, {' + '.join(hit)}",
                       f"added {len(ub - ua)} removed {len(ua - ub)}"))
    return out
