"""Figures from report text: PDF pages, HTML articles, Markdown and plain-text notes (54 of 600 Test questions cite only
these, more cite them beside tables). No model call.

Three kinds of fact line, each with its own evidence (file, page, the quoted text):
  table rows   a printed table's rows whose label the question names ('7 Garissa 3.5 3.2 4.1 3.7 14.5' under its
               header and caption); a cell split over lines ('27.95[25.44–\\n29.7]') is joined first
  sentences    the sentences that carry a number and share most words with the question
  arithmetic   two figures the question itself gives ('from 69% to 54%'): the change in points and in percent
"""
import re

import tools

TEXT_EXT = (".pdf", ".html", ".htm", ".md", ".txt")
NUM = r"[-−]?\d[\d,]*(?:\.\d+)?"
CELL = re.compile(NUM + r"(?:\s*\[[^\]]*\])?")            # a value, with its printed uncertainty range dropped later
STOP = {"the", "and", "for", "with", "that", "this", "from", "what", "which", "how", "many", "much", "does", "did",
        "are", "was", "were", "have", "has", "can", "could", "would", "should", "our", "their", "its", "into", "than",
        "give", "both", "each", "use", "using", "only", "also", "about", "there", "these", "those", "your", "you",
        "please", "between", "per", "not", "any", "all", "one", "two"}


def _words(s):
    return {w[:6] for w in re.findall(r"[a-zà-ÿ]{3,}", s.lower()) if w not in STOP}


def pages(sid):
    """[(locator, text)] for a text source: PDF pages, an HTML article's visible text, a note's whole text."""
    n, low = tools.name(sid), tools.name(sid).lower()
    if low.endswith(".pdf"):
        return [(f"{n}, page {i + 1}", t) for i, t in enumerate(tools.pdf_pages(sid))]
    if low.endswith((".html", ".htm")):
        from lxml import html as lh
        doc = lh.parse(tools.path(sid)).getroot()
        for bad in doc.xpath("//script|//style|//head|//nav|//footer"):
            bad.drop_tree()
        paras = [" ".join(e.text_content().split()) for e in doc.xpath("//p|//li|//h1|//h2|//h3|//h4|//td|//th|//caption")]
        return [(f"{n}, paragraph {i + 1}", p) for i, p in enumerate(paras) if p]
    return [(n, tools.text(sid))]


def _rows(text):
    """Printed table rows on a page: [(label, [values], header, caption)]. A line that does not start a new row
    (no label before its first number) continues the row above, so a cell split over lines is joined."""
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    start = re.compile(r"^(?:\d{1,3}\s+)?([A-Za-zÀ-ÿ][\w'’.()/&\- ]{1,60}?)\s+(" + NUM + r")")
    merged, out = [], []
    for l in lines:
        if start.match(l) or not merged:
            merged.append(l)
        elif re.match(r"^[\d\[\]–\-.,\s]+$", l) or l.endswith(("–", "-")) or merged[-1].endswith(("–", "-")):
            merged[-1] += l if merged[-1].endswith(("–", "-")) else " " + l
        else:
            merged.append(l)
    header, caption = "", ""
    for l in merged:
        if re.match(r"^(?:Table|Tab\.)\s*\d+", l, re.I):
            caption, header = l[:200], ""
            continue
        m = start.match(l)
        cells = [re.sub(r"\s*\[.*", "", c).replace(",", "").replace("−", "-") for c in CELL.findall(l[m.end(1):])] if m else []
        if m and len(cells) >= 2:
            out.append((m.group(1).strip(), cells, header, caption))
        elif not re.search(r"\d", l) and 2 <= len(l.split()) <= 25:
            header = l[:200]                     # the last number-free line above a run of rows names its columns
    return out


def table_facts(question, sids, limit=6):
    first = (re.match(r"\W*(\w+)", question) or [None, ""])[1]
    named = set(re.findall(r"\bTable\s*(\d+)", question, re.I))   # "Table 2 ... the male and female rows" (0f0bc4fc)
    out = []
    for s in sids:
        if not tools.name(s).lower().endswith(TEXT_EXT):
            continue
        try:
            for loc, text in pages(s):
                rows = _rows(text)
                for label, cells, header, caption in rows:
                    tno = (re.match(r"(?:Table|Tab\.)\s*(\d+)", caption, re.I) or [None, None])[1]
                    if not label[0].isupper() or label.lower() in STOP:
                        continue
                    if tno in named:                 # the table the question names: its rows in any case, or all of a
                        same = [r for r in rows if r[3] == caption]   # short table
                        if len(same) <= 8 or re.search(r"(?<![\w])" + re.escape(label.lower()) + r"(?![\w])", question.lower()):
                            pass
                        else:
                            continue
                    elif (len(label) < 3 or len(cells) < 3 or label.lower() in STOP or label.split()[0] == first
                            or not label[0].isupper()   # a named row, as the question spells it: not 'Between', 'and'
                            or not re.search(r"(?<![\w])" + re.escape(label) + r"(?![\w])", question)):
                        continue
                    where = " ".join(x for x in (caption, f"columns: {header}" if header else "") if x)
                    line = f"{label} in the printed table ({loc}{'; ' + where if where else ''}): {'; '.join(cells)}."
                    out.append((line, s, loc, f"{label} {' '.join(cells)}"[:120]))
        except Exception:
            continue
    seen, keep = set(), []
    for x in out:
        if x[0] not in seen:
            seen.add(x[0]); keep.append(x)
    return derived_rows(question, keep)[:2] + keep[:limit]


def _f(x):
    try:
        return float(str(x).replace(",", ""))
    except ValueError:
        return None


def derived_rows(question, found):
    """Python's arithmetic on named rows of one printed table: the lower and higher on a 'Total' column, and for a
    caption 'N = 1914' the rows' sum, the gap to N and each row's share of both (076e61fe, 0f0bc4fc)."""
    by = {}
    for line, s, loc, quote in found:
        m = re.match(r"(.+?) in the printed table \((.+?)\): (.+)\.$", line)
        if m:
            by.setdefault(m.group(2), []).append((m.group(1), [_f(c) for c in m.group(3).split("; ")], s, loc))
    out = []
    for key, rows in by.items():
        if len(rows) < 2:
            continue
        s, loc = rows[0][2], rows[0][3]
        hdr = (re.search(r"columns: (.*)$", key) or [None, ""])[1]
        if re.search(r"\b(?:Total|Overall|All)\s*$", hdr) and all(r[1] and r[1][-1] is not None for r in rows):
            lo = min(rows, key=lambda r: r[1][-1]); hi = max(rows, key=lambda r: r[1][-1])
            out.append((f"On the table's last column (Total), lower: {lo[0]} ({lo[1][-1]:g}); higher: {hi[0]} ({hi[1][-1]:g}) ({loc}).", s, loc,
                        f"Total {lo[0]} {lo[1][-1]:g}, {hi[0]} {hi[1][-1]:g}"))
        n = re.search(r"\bN\s*=\s*([\d,]+)", key)
        if n and all(r[1] and r[1][0] is not None for r in rows):
            N, tot = _f(n.group(1)), sum(r[1][0] for r in rows)
            shares = "; ".join(f"{r[0]} {r[1][0]:g} is {100 * r[1][0] / tot:.2f}% of {tot:g} and {100 * r[1][0] / N:.2f}% of {N:g}" for r in rows)
            out.append((f"{' + '.join(r[0] for r in rows)} = {tot:g}; the caption's N = {N:g}; N minus that sum = {N - tot:g}; {shares} ({loc}).",
                        s, loc, f"N = {N:g}, rows sum {tot:g}"))
    return out


def sentence_facts(question, sids, limit=4):
    """Sentences ranked by the rarity of the question's words in them (idf over the cited text), a number the
    question quotes ('7.4 million', 'section 3.1') counting most."""
    import math
    qw = _words(question)
    qn = {x.replace(",", "") for x in re.findall(r"\d[\d,]*\.\d+|\d{2,}[\d,]*", question)}
    ids = {x for x in re.findall(r"\b[A-Za-z]+(?:_[A-Za-z0-9]+)+\b|\b[A-Z][A-Za-z]*-\d+\b|\b[A-Z]{2,}\d*[a-z]*[A-Z]\w*\b", question)}
    # a name the question quotes ('Coord_X', 'SARAH-3', 'ERA5LandPlus') counts like a quoted number (25902f49)
    sents = []
    for s in sids:                               # reports only: a guide note (.md/.txt) is the guide check's, and its
        if not tools.name(s).lower().endswith((".pdf", ".html", ".htm")):   # quote beside table facts made the 3B drop
            continue                             # a figure it had written before (Train 0b7af6de lost +31.02 GWh)
        try:
            for loc, text in pages(s):
                flat = " ".join(text.split())
                for sent in re.split(r"(?<=[.;!?])\s+(?=[A-Z(])", flat):
                    if not re.search(r"\d", sent) or len(sent) > 400 or len(sent) < 25:
                        continue
                    sents.append((loc, sent, s, _words(sent)))
        except Exception:
            continue
    df = {}
    for _, _, _, w in sents:
        for x in w & qw:
            df[x] = df.get(x, 0) + 1
    n = max(len(sents), 1)
    cands = []
    for loc, sent, s, w in sents:
        shared = w & qw
        quoted = len({x.replace(",", "") for x in re.findall(r"\d[\d,.]*\d|\d", sent)} & qn) + sum(1 for x in ids if x in sent)
        if len(shared) < 2 and not (quoted and shared):   # a number the question quotes is enough with one word (380ee610:
            continue                                      # "7.4 million unique visitors" shares only "million")
        score = sum(math.log(1 + n / df[x]) for x in shared) + 10 * quoted
        cands.append((score, loc, sent, s))
    cands.sort(key=lambda c: -c[0])
    out, seen = [], set()
    for score, loc, sent, s in cands:
        if sent in seen:
            continue
        seen.add(sent)
        out.append((f"Quoted from {loc}: \"{sent}\"", s, loc, sent[:120]))
        if len(out) >= limit:
            break
    return out


TS = re.compile(r"\b(\d{1,2}):(\d{2}):(\d{2}(?:\.\d+)?)\s*(Z|[+-]\d{2}:?\d{2})(?![\w:])")


def timestamp_gap(question):
    """Two clock times with UTC offsets in the question ('13:02:07.609+01:00' and '12:02:07.655Z'): both in UTC and
    the separation in seconds, at the precision written (4283d79d)."""
    ts = list(TS.finditer(question))
    if len(ts) != 2:
        return []
    def utc(m):
        h, mi, s, z = int(m.group(1)), int(m.group(2)), float(m.group(3)), m.group(4)
        off = 0 if z == "Z" else (1 if z[0] == "+" else -1) * (int(z[1:3]) * 60 + int(z[-2:]))
        return h * 3600 + mi * 60 + s - off * 60
    a, b = utc(ts[0]), utc(ts[1])
    d = max(len(m.group(3).split(".")[1]) if "." in m.group(3) else 0 for m in ts)
    hms = lambda x: f"{int(x // 3600) % 24:02d}:{int(x % 3600 // 60):02d}:{x % 60:0{3 + d if d else 2}.{d}f}"
    return [(f"In UTC: {ts[0].group(0)} is {hms(a)}Z and {ts[1].group(0)} is {hms(b)}Z; separation {abs(b - a):.{d}f} s.", None, "the question's own timestamps", "")]


def question_arithmetic(question, dec=2):
    """'goes from 69% to 54% ... in percentage points and as a relative percentage change'."""
    tg = timestamp_gap(question)
    if tg:
        return tg
    m = re.search(r"from\s+(" + NUM + r")\s*(%|percent)?\s+to\s+(" + NUM + r")\s*(%|percent)?", question, re.I)
    if not m or not re.search(r"percentage points?|relative|percent(?:age)? change|how much (?:did|has)", question, re.I):
        return []
    if all(re.fullmatch(r"(?:19|20)\d\d", m.group(i).strip(",")) for i in (1, 3)) and not (m.group(2) or m.group(4)):
        return []                                # "from 2023 to 2024" names two years, not two figures (44e888ea)
    a, b = float(m.group(1).replace(",", "")), float(m.group(3).replace(",", ""))
    pct = bool(m.group(2) or m.group(4))
    line = f"From {m.group(1)}{'%' if pct else ''} to {m.group(3)}{'%' if pct else ''}: change {b - a:+.{dec}f}" + (
        " percentage points" if pct else "") + (f"; relative change {100 * (b - a) / a:+.{dec}f}%" if a else "") + "."
    return [(line, None, "the question's own figures", "")]


def xml_leaves(sid, cap=20000):
    """[(path, value)] for every element text and attribute of an XML file: 'FeatureCollection@numberOfFeatures' =
    '300258' (a WFS hit count), 'ServiceIdentification/Title' = 'Baumbestand Berlin'. Namespaces dropped."""
    from lxml import etree
    out = []
    for ev, el in etree.iterparse(tools.path(sid), events=("end",), recover=True, huge_tree=True):
        if not isinstance(el.tag, str):
            continue
        tag = etree.QName(el).localname
        par = el.getparent()
        path = (etree.QName(par).localname + "/" if par is not None and isinstance(par.tag, str) else "") + tag
        for k, v in el.attrib.items():
            k = etree.QName(k).localname
            if k not in ("schemaLocation", "codeList") and v.strip():
                out.append((f"{path}@{k}", v.strip()[:200]))
        if el.text and el.text.strip() and not len(el):
            out.append((path, " ".join(el.text.split())[:300]))
        if len(out) >= cap:
            break
    return out


def json_leaves(sid, cap=20000):
    """[(path, value)] for a metadata JSON (not a records table): 'extent/temporal/begin' = '2021-04-01'."""
    import json
    out = []
    def walk(x, path):
        if len(out) >= cap:
            return
        if isinstance(x, dict):
            for k, v in x.items():
                walk(v, f"{path}/{k}" if path else str(k))
        elif isinstance(x, list):
            for v in x[:200]:
                walk(v, path)
        elif x not in (None, "") and not isinstance(x, bool):
            out.append(("/".join(path.split("/")[-3:]), " ".join(str(x).split())[:300]))
    walk(json.load(open(tools.path(sid), encoding="utf-8")), "")
    return out


DATE_Q = re.compile(r"\bwhen\b|\bdate[sd]?\b|\bflown\b|\breleased?\b|\bpublished\b|\bacquired\b|\bcollected\b", re.I)
DATE_V = re.compile(r"^(?:19|20)\d\d(?:[-/]?\d\d){0,2}(?:[T ][\d:.]+Z?)?$|^\d{1,2} \w+ (?:19|20)\d\d$")


def xml_facts(question, sids, limit=6):
    """The XML leaves whose path or value shares the question's rarest words; a tiny file (a count response) in full."""
    import math
    qw = _words(question)
    out = []
    for s in sids:
        low = tools.name(s).lower()
        if not (low.endswith(".xml") or (low.endswith(".json") and "metadata" in low)):
            continue
        try:
            leaves = xml_leaves(s) if low.endswith(".xml") else json_leaves(s)
        except Exception:
            continue
        if DATE_Q.search(question):              # "when was this survey flown": every dated leaf with its path, since
            for p, v in [(p, v) for p, v in leaves if DATE_V.match(v)][:8]:   # 'rngdates/begdate' shares no word with it
                out.append((f"{tools.name(s)}: {p} = {v}.", s, f"{tools.name(s)}, {p}", f"{p} = {v}"[:120]))
        if len(leaves) <= 6:                     # a count or status response: every leaf is the point, when the
            if not re.search(r"\bhow many\b|\bcount|\bnumber of\b|\btotal\b|\bfull\b|\bservice\b|\bfeatures?\b", question, re.I):
                continue                         # question is about counts (19c14448 is about coordinates)
            out += [(f"{tools.name(s)}: {p} = {v}.", s, f"{tools.name(s)}, {p}", f"{p} = {v}"[:120]) for p, v in leaves]
            continue
        words = [(p, v, _words(re.sub(r"([a-z])([A-Z])", r"\1 \2", p) + " " + v)) for p, v in leaves]
        df = {}
        for _, _, w in words:
            for x in w & qw:
                df[x] = df.get(x, 0) + 1
        n = max(len(words), 1)
        ranked = sorted(((sum(math.log(1 + n / df[x]) for x in w & qw), p, v) for p, v, w in words if len(w & qw) >= 2), key=lambda t: -t[0])
        seen = set()
        for sc, p, v in ranked:
            if (p, v) in seen:
                continue
            seen.add((p, v))
            out.append((f"{tools.name(s)}: {p} = {v}.", s, f"{tools.name(s)}, {p}", f"{p} = {v}"[:120]))
            if len(seen) >= limit:
                break
    return out[:2 * limit]


UNIT_W = r"(?:minutes?|hours?|km|metres?|m|%|per ?cent|people|million|GWh|kWh|MW|days?)"
CMP_Q = re.compile(r"how much (shorter|longer|higher|lower|larger|smaller|greater|less|more|faster|slower)\b(.*?)\bthan\b\s*(?:in\s+)?(?:the\s+)?([\w -]{3,40}?)(?:,|\?|\bin\b|$)", re.I)


def compared_figures(question, sents, dec=2):
    """'how much shorter is the mean travel time in the pragmatic scenario than in walking only': the figure next to
    each term in the quoted sentences, then the difference and the percentage, when both carry the same unit (36603af3)."""
    m = CMP_Q.search(question)
    if not m:
        return []
    a_term = re.sub(r"^.*\bin (?:the )?", "", m.group(2)).strip(" ,") or m.group(2).strip()
    terms = [a_term.split(" scenario")[0].strip(), m.group(3).strip()]
    def near(term):                              # the figure in the same clause as the term; a clause ends at ';' or
        best = {}                                # at ' and ' before a number ('270.4 minutes ... (walking only) and 62.8')
        qw = _words(question)
        for _, s, loc, text in sents:
            share = len(_words(text) & qw)       # the sentence about the question's measure first ('Nationally, the mean')
            for clause in re.split(r";\s+|\s+and\s+(?=\d)", re.sub(r"\s*\[[^\]]*\]", "", text)):
                for t in re.finditer(re.escape(term), clause, re.I):
                    for v in re.finditer(r"(" + NUM + r")\s*(" + UNIT_W + r")\b", clause):
                        if re.search(r"(?:more|less|fewer) than\s*$|(?:over|under|at least|at most|within|up to)\s*$", clause[:v.start()]):
                            continue                 # 'more than 120 minutes' is a threshold, not the figure
                        key, u = (-share, abs(v.start() - t.start())), v.group(2).lower()
                        if u not in best or key < best[u][0]:   # the best figure per unit: the pair must share one
                            best[u] = (key, _f(v.group(1)), u, s, loc)   # ('3.2 million' beside '270.4 minutes')
        return best
    A, B = near(terms[0]), near(terms[1])
    common = sorted(set(A) & set(B), key=lambda u: (A[u][0][0] + B[u][0][0], A[u][0][1] + B[u][0][1]))
    if not common or not B[common[0]][1]:
        return []
    a, b = A[common[0]], B[common[0]]
    diff = b[1] - a[1]
    return [(f"{terms[0]}: {a[1]:g} {a[2]}; {terms[1]}: {b[1]:g} {b[2]}; difference {abs(diff):.{dec}f} {a[2]} "
             f"({100 * abs(diff) / b[1]:.{dec}f}% of {terms[1]}).", a[3], a[4], f"{terms[0]} {a[1]:g}, {terms[1]} {b[1]:g}")]


def text_facts(question, sids, dec=2):
    """-> [(fact line, sid, locator, quote)] from the cited text sources."""
    sents = sentence_facts(question, sids, limit=8)
    return (question_arithmetic(question, dec) + compared_figures(question, [(0, s, loc, line) for line, s, loc, _ in sents], dec)
            + table_facts(question, sids) + xml_facts(question, sids) + sents[:4])
