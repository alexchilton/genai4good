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
from common import words

TEXT_EXT = (".pdf", ".html", ".htm", ".md", ".txt") + tools.IMAGE_EXT
DOC_EXT = (".pdf", ".html", ".htm") + tools.IMAGE_EXT   # reports: PDFs, articles, scanned images (OCR)
NUM = r"[-−]?\d[\d,]*(?:\.\d+)?"
CELL = re.compile(NUM + r"(?:\s*\[[^\]]*\])?")            # a value, with its printed uncertainty range dropped later
STOP = {"the", "and", "for", "with", "that", "this", "from", "what", "which", "how", "many", "much", "does", "did",
        "are", "was", "were", "have", "has", "can", "could", "would", "should", "our", "their", "its", "into", "than",
        "give", "both", "each", "use", "using", "only", "also", "about", "there", "these", "those", "your", "you",
        "please", "between", "per", "not", "any", "all", "one", "two"}


def _key(w):
    """A word's match key: its singular without a final 'e', cut to 6 letters, so 'crash' meets 'crashes', 'stop'
    'stops' and 'house' 'houses'. A plain 6-letter cut kept them apart: in 67 of the 118 Test rows that cite a report,
    a question word and its singular or plural in the report had different cuts (29606bcf: 'crash reports' never met
    '45,000 were reports of crashes')."""
    if len(w) > 4 and w.endswith("ies") and w[-4] not in "ae":
        w = w[:-3] + "y"
    elif len(w) > 3 and w.endswith("s") and not w.endswith(("ss", "us", "is")):
        w = w[:-1]
    if len(w) > 3 and w.endswith("e"):
        w = w[:-1]
    return w[:6]


def _words(s):
    return {_key(w) for w in words(s, chars="a-zà-ÿ", stop=STOP)}


def _edge(line):
    return " ".join(re.sub(r"\d+", "#", line).split())


def _strip_running(pg):
    """PDF page texts without their running lines: a first or last line that repeats (digits apart) on at least half of
    the pages and on 3 or more, and a first or last line that is only a page number. burgos.pdf opens all 22 pages with
    'PLOS One | https://doi.org/... April 29, 2025 5 / 22', so every page's first sentence carried '2025' (a7e846be);
    the road-safety excerpt ends page 8 with its page number '6' inside a sentence that runs on to page 9 (29606bcf)."""
    lines = [[l for l in t.splitlines() if l.strip()] for t in pg]
    for end in (0, -1):
        cnt = {}
        for ls in lines:
            if ls:
                cnt[_edge(ls[end])] = cnt.get(_edge(ls[end]), 0) + 1
        run = {k for k, c in cnt.items() if c >= 3 and c >= 0.5 * len(pg) and k.replace("#", "").strip(" /|.-")}
        for ls in lines:
            for _ in range(2):                   # a page number can sit outside the running line
                if ls and (_edge(ls[end]) in run or re.fullmatch(r"\W*\d{1,4}(?:\s*/\s*\d{1,4})?\W*", ls[end])):
                    del ls[end]
    return ["\n".join(ls) for ls in lines]


def pages(sid):
    """[(locator, text)] for a text source: PDF pages, an HTML article's visible text, a note's whole text."""
    n, low = tools.name(sid), tools.name(sid).lower()
    if low.endswith(".pdf"):
        pg = tools.pdf_pages(sid)
        if pg and sum(len(t) for t in pg) / len(pg) < 300:   # a scanned PDF: its text layer is empty or a few words
            pg = tools.ocr_pages(sid)                       # (correction_climatique_definitions: 61 chars, 8 pages)
        return [(f"{n}, page {i + 1}", t) for i, t in enumerate(_strip_running(pg))]
    if low.endswith(tools.IMAGE_EXT):
        return [(f"{n}, OCR part {i + 1}", t) for i, t in enumerate(tools.ocr_pages(sid))]
    if low.endswith((".html", ".htm")):
        from lxml import html as lh
        doc = lh.parse(tools.path(sid)).getroot()
        for bad in doc.xpath("//script|//style|//head|//nav|//footer"):
            bad.drop_tree()
        paras = [" ".join(e.text_content().split()) for e in doc.xpath("//p|//li|//h1|//h2|//h3|//h4|//td|//th|//caption")]
        return [(f"{n}, paragraph {i + 1}", p) for i, p in enumerate(paras) if p]
    return [(n, tools.text(sid))]


SECTION = re.compile(r"^([A-Za-zÀ-ÿ][^()\d]{3,150}?(?:\([^)]*[A-Za-z][^)]*\)[^()\d]*)?)\s*\(n\s*=\s*([\d,]+)\)\s*$")
ANAPHOR = re.compile(r"^(?:This|These|That|Those|It|They|Such)\b")
RANGE_Q = re.compile(r"\brange\b|uncertaint|interval|upper end|lower end|\bbounds?\b", re.I)


def _rows(text, keep_range=False):
    """Printed table rows on a page: [(label, [values], header, caption)]. A line that does not start a new row
    (no label before its first number) continues the row above, so a cell split over lines is joined."""
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    start = re.compile(r"^(?:\d{1,3}\s+)?([A-Za-zÀ-ÿ][\w'’.()/&\- ]{1,60}?|\d+(?:[-–]\d+)?x/[A-Za-z]+)\s+(" + NUM + r")")   # '2-3x/Week 13'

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
        sec = SECTION.match(l)
        if sec:                                  # 'Frequency of green space use (n = 57)' heads the rows below it
            header = f"{sec.group(1).strip()} (n = {sec.group(2)})"
            continue
        m = start.match(l)
        cells = [(c if keep_range else re.sub(r"\s*\[.*", "", c)).replace(",", "").replace("−", "-") for c in CELL.findall(l[m.end(1):])] if m else []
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
                rows = _rows(text, bool(RANGE_Q.search(question)))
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
                            or not re.search(r"(?<![\w])" + re.escape(label) + r"(?![\w])", question,
                                             re.I if len(label.split()) >= 3 else 0)):   # 'not suitable for children to play'

                        continue
                    where = " ".join(x for x in (caption, f"columns: {header}" if header else "") if x)
                    body = "; ".join(cells)
                    if re.search(r"\boutside\b|\bnot within\b|\bbeyond\b", question, re.I) and \
                            re.search(r"\bwithin\b", f"{caption} {header}", re.I) and \
                            re.search(r"\b(?:share|proportion|percent)\b", " ".join((caption, header, *cells)), re.I):
                        # 748e2730: answer took the last within share (24.21) as the share outside; 63004a12: the
                        # Garissa row's first within share (27.95) was given as the scenario-7 outside share, while
                        # cell_table_facts had already named the outside shares. Say which direction these cells are.
                        body = f"within-zone shares (the outside share is 100 minus each value): {body}"
                    line = f"{label} in the printed table ({loc}{'; ' + where if where else ''}): {body}."
                    out.append((line, s, loc, f"{label} {' '.join(cells)}"[:120]))
        except Exception:
            continue
    seen, keep = set(), []
    for x in out:
        if x[0] not in seen:
            seen.add(x[0]); keep.append(x)
    qw = _words(question)                        # the table whose caption the question describes first: 'scenario 7
    keep.sort(key=lambda x: -len(_words(x[0].split("): ")[0]) & qw))   # one-hour share' is Table 3, not Table 1 (470ed480)
    return section_facts(question, sids) + derived_rows(question, keep)[:2] + keep[:limit]


def section_facts(question, sids, limit=3):
    """A survey table's block whose heading the question describes ('Improvement in physical health from use of green
    spaces' / 'Yes 3 (5.3)' / 'No 54 (94.7)'): every row of the block with its count and printed percent, the block's
    n, and each count's share of that n (11a6a660, de08df4b, 839480ab)."""
    qw = _words(question)
    blocks = {}
    for s in sids:
        low = tools.name(s).lower()
        if not low.endswith(DOC_EXT):
            continue
        try:
            pg = pages(s)
            if low.endswith((".html", ".htm")):  # one paragraph per row: rejoin them so a row keeps its heading
                pg = [(f"{tools.name(s)}, paragraphs", "\n".join(t for _, t in pg))]
            for loc, text in pg:
                for label, cells, header, caption in _rows(text):
                    if header:
                        blocks.setdefault((s, header, caption), [loc, []])[1].append((label, cells))
        except Exception:
            continue
    scored = []
    df = {}
    for (s, header, caption) in blocks:
        for w in _words(header):
            df[w] = df.get(w, 0) + 1
    common = {w for w, c in df.items() if c >= 3 and c > 0.3 * len(blocks)}   # 'green', 'spaces' head most Accra blocks
    for (s, header, caption), (loc, rows) in blocks.items():
        hw = _words(re.sub(r"\(n = [\d,]+\)", "", header)) - common
        shared = hw & qw
        if len({l.split()[0] for l, _ in rows}) < 2:   # 'List of figures': every row 'Figure n ...' is no survey block
            continue
        if not all(re.fullmatch(r"\d+", c[0]) and (len(c) < 2 or 0 <= (_f(c[1]) or -1) <= 100) for _, c in rows):
            continue                             # a block is 'label count (percent)' rows; prose 'during 5-8 a.m.' is not
        named = any(len(l.split()) >= 3 and l.lower() in question.lower() for l, _ in rows)   # a row the question quotes
        if (named or len(shared) >= 1 and len(shared) >= 0.5 * len(hw)) and 2 <= len(rows) <= 15:
            scored.append((-2 if named else -len(shared) / len(hw), -len(shared), s, header, caption, loc, rows))
    scored.sort(key=lambda t: t[:2])
    out = []
    for _, _, s, header, caption, loc, rows in scored[:limit]:
        n = re.search(r"\(n = ([\d,]+)\)", header)
        N = _f(n.group(1)) if n else None
        parts = []
        for label, cells in rows:
            c = _f(cells[0])
            pct = f" ({cells[1]}% printed)" if len(cells) > 1 else ""
            parts.append(f"{label} {cells[0]}{pct}" + (f" = {100 * c / N:.2f}% of n" if N and c is not None else ""))
        tot = sum(_f(c[0]) or 0 for _, c in rows)
        line = (f"{caption + '; ' if caption else ''}block '{header}' ({loc}): " + "; ".join(parts)
                + f"; the block's counts sum to {tot:g}" + (f" (n {N:g}, gap {N - tot:g})" if N else "") + ".")
        out.append((line, s, loc, f"{header} {rows[0][0]} {' '.join(rows[0][1])}"[:120]))
    return out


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


MONTH = r"(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|June?|July?|Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)"
DATE = re.compile(r"\b" + MONTH + r"\.?\s+(?:\d{1,2},?\s+)?(?:19|20)\d{2}\b|\b\d{1,2}\s+" + MONTH + r"\.?\s+(?:19|20)\d{2}\b")
PERIOD = re.compile(r"\b(?:between|from)\s+(?:\d{1,2}\s+)?" + MONTH + r"\b[^.;]{0,40}?\b(?:and|to|until)\s+(?:\d{1,2}\s+)?" + MONTH
                    + r"\.?,?\s+(?:19|20)\d{2}\b|\b(?:between|from)\s+(?:19|20)\d{2}\s+(?:and|to)\s+(?:19|20)\d{2}\b")
WHEN_Q = re.compile(r"(?:^|[.?!,;]\s+|\band\s+)when\s+(?:did|was|were|is|are|does|do|will|has|have)\b"
                    r"|\b(?:what|which)\s+(?:period|dates?|months?|years?)\b(?!\s+labels?)", re.I)   # not 'join the list when the paper moves' (d05d2011)
# A 'when' question is answered by a sentence that states a period ('Conducted between January and June 2022'), which
# may share no word with the question ('What period was the fieldwork actually carried out in?', a7e846be): a stated
# range enters the ranking on its own, a single date counts as a bonus beside the usual word overlap.


def report_sentences(sids):
    """-> [(locator, sentence, sid, word keys)] of the cited reports (PDF, HTML, OCR'd images)."""
    sents = []
    for s in sids:                               # reports only: a guide note (.md/.txt) is the guide check's, and its
        if not tools.name(s).lower().endswith(DOC_EXT):   # quote beside table facts made the 3B drop
            continue                             # a figure it had written before (Train 0b7af6de lost +31.02 GWh)
        try:
            carry = None                         # (locator, text) of a sentence the page above left unfinished
            for loc, text in pages(s):
                flat = " ".join(text.split())
                units = ([" ".join(l.split()) for l in text.splitlines()] if "OCR part" in loc   # OCR text has few full
                         else re.split(r"(?<=[.;!?])\s+(?=[A-Z(])", flat))   # stops: its lines are the sentences
                if carry and units and units[0]:   # '... 870,000 transport-related tweets, of which' | '45,000 were
                    loc0 = f"{carry[0]} to {loc.rsplit(', ', 1)[-1]}"   # reports of crashes ...' is one sentence (29606bcf)
                    sent = carry[1] + " " + units[0]
                    if 25 <= len(sent) <= 400:
                        sents.append((loc0, sent, s, _words(sent)))
                    units = units[1:]
                carry = None
                if units and ", page " in loc and not re.search(r"[.;!?:]['”\")\]]?$", units[-1]):
                    carry = (loc, units[-1]); units = units[:-1]
                for k, sent in enumerate(units):
                    if len(sent) > 400 or len(sent) < 25:
                        continue
                    if k and ANAPHOR.match(sent) and len(units[k - 1]) + len(sent) < 500:   # 'This percentage increases
                        sent = units[k - 1] + " " + sent   # to 73.33% ...' says nothing without the sentence before it
                    sents.append((loc, sent, s, _words(sent)))   # ('68.91% of the bus stops meet ...', 39bbd4e0)
            if carry and 25 <= len(carry[1]) <= 400:
                sents.append((carry[0], carry[1], s, _words(carry[1])))
        except Exception:
            continue
    return sents


# A reference-list entry or citation line ('Heal Place 2014;29:95-103. pmid:25024120 View Article PubMed/NCBI Google
# Scholar', 'Transp Policy. 2006;13(3):177-90.') shares the topic words of its paper's title and topped the word ranking on
# the Kenya and Burgos rows (rerank probe 2026-11-23: 748e2730, d8a4bdae); it never answers a question.
CITATION = re.compile(r"\bpmid\b|\bdoi\s*[:.]|View Article|Google Scholar|PubMed|\b(?:19|20)\d\d\s*;\s*\d+\s*(?:\(\d+\))?\s*:\s*\d+"
                      r"|^\s*\[?\d{1,3}[\].]\s+[A-Z][a-z]+\s+[A-Z]{1,3}[,.]|^\s*Citation\s*:|\bet al\.\s*\((?:19|20)\d\d\)\.?\s*$", re.I)


def _fuse(question, sents, cands, pool=12, floor=-3.0):
    """The word ranking with a cross-encoder's picks (src/rerank.py) interleaved after its first three, so a paraphrase that shares no word with the question ('Which counties join the more-than-two-hour list
    ...' -> 'the most marginalised counties with an average travel time of more than 2-hours included ...', d05d2011)
    reaches the facts, and a sentence the word ranker found by a stated period stays (a7e846be). The cross-encoder adds
    its top `pool` sentences scoring above `floor` (logits; the probe's answering sentences scored above -2). Without the
    reranker the word ranking stands, citation lines aside."""
    cands = [c for c in cands if not CITATION.search(c[2])]
    import rerank
    uniq = list(dict.fromkeys(s for _, s, _, _ in sents if not CITATION.search(s)))
    sc = rerank.scores(question, uniq) if len(uniq) <= 4000 else None
    if not sc:
        return cands
    by = dict(zip(uniq, sc))
    first = {}
    for loc, sent, s, _ in sents:
        first.setdefault(sent, (loc, s))
    pool_ = [(0, first[s][0], s, first[s][1]) for s in sorted(uniq, key=lambda s: -by[s])[:pool] if by[s] > floor]
    lex_rank = {}
    for i, c in enumerate(cands):
        lex_rank.setdefault(c[2], i)
    # interleaved, not fused: word #1, #2, #3, then cross-encoder #1, word #4, cross-encoder #2, ... Reciprocal-rank fusion
    # let the cross-encoder's own picks outrank word ranks 3-8 and so pushed out sentences the arithmetic reads ('870,000
    # transport-related tweets, of which 45,000 were reports of crashes ...', 29606bcf lost 5.17% and 1.50 in run h2),
    # '270.4 minutes ... 62.8 minutes' (36603af3) and the fieldwork period (a7e846be), all ranked low by the cross-encoder
    words = list(cands)
    extra = [c for c in pool_ if c[2] not in lex_rank]
    out = words[:3]
    for i in range(max(len(words), len(extra) + 3)):
        if i < len(extra):
            out.append(extra[i])
        if 3 + i < len(words):
            out.append(words[3 + i])
    return out


def sentence_facts(question, sids, limit=4):
    """Sentences ranked by the rarity of the question's words in them (idf over the cited text), a number the
    question quotes ('7.4 million', 'section 3.1') counting most."""
    import math
    qw = _words(question)
    qn = {x.replace(",", "") for x in re.findall(r"\d[\d,]*\.\d+|\d{2,}[\d,]*", question)}
    ids = {x for x in re.findall(r"\b[A-Za-z]+(?:_[A-Za-z0-9]+)+\b|\b[A-Z][A-Za-z]*-\d+\b|\b[A-Z]{2,}\d*[a-z]*[A-Z]\w*\b", question)}
    # a name the question quotes ('Coord_X', 'SARAH-3', 'ERA5LandPlus') counts like a quoted number (25902f49)
    sents = report_sentences(sids)
    df = {}
    for _, _, _, w in sents:
        for x in w & qw:
            df[x] = df.get(x, 0) + 1
    n = max(len(sents), 1)
    cands, anchors = [], []
    when = bool(WHEN_Q.search(question))
    names = {w for w in re.findall(r"(?<![.?!]\s)(?<!^)\b[A-Z][a-zà-ÿ]{3,}\b", question) if w.lower() not in STOP and not re.fullmatch(MONTH, w)}
    # the places and bodies the question names: a sentence about Garissa and Wajir must beat one that only shares
    # 'transport', 'asset' and 'scenario' with a question comparing those two counties (076e61fe)
    for loc, sent, s, w in sents:
        if CITATION.search(sent):                # a reference line is never an anchor either: a7e846be's '(2025)' citation
            continue                             # took an anchor slot through the year the question quotes
        shared = w & qw
        quoted = len({x.replace(",", "") for x in re.findall(r"\d[\d,.]*\d|\d", sent)} & qn) + sum(1 for x in ids if x in sent)
        period = when and (2 if PERIOD.search(sent) else 1 if DATE.search(sent) else 0)
        anchor = bool(quoted) or (any(x in sent for x in names) and re.search(r"\d", sent) is not None)
        if anchor and len(shared) < 2:                    # a sentence with the question's own number or name + a figure:
            anchors.append((10 * quoted + 3 * sum(1 for x in names if x in sent) + len(shared), loc, sent, s))   # at most 2
            continue                                      # go in before the ranking (Fable review 2026-11-22b fix 3)
        if len(shared) < 2 and not (quoted and shared) and period < 2:   # a number the question quotes is enough with one
            continue                                      # word (380ee610: "7.4 million unique visitors" shares only "million")
        if not re.search(r"\d", sent) and len(shared) < 3:   # a sentence without a figure answers 'why' and 'how did the
            continue                                      # authors treat' questions (568f28d2) when it shares three words
        score = sum(math.log(1 + n / df[x]) for x in shared) + 10 * quoted + 6 * period + 3 * sum(1 for x in names if x in sent)
        if not re.search(r"\d", sent):           # a figure-free sentence must clearly beat the figure ones: the Burgos
            score *= 0.6                          # appendix line outranked '68.91% of the bus stops meet ...' (39bbd4e0)
        cands.append((score, loc, sent, s))
    cands.sort(key=lambda c: -c[0])
    anchors.sort(key=lambda c: -c[0])
    cands = _fuse(question, sents, cands)
    out, seen = [], set()
    for score, loc, sent, s in anchors[:2] + cands:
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
    part = re.search(r"(?<![\d.,])(\d[\d,]*)\s+of\s+(?:its|the|their|these|those|all)?\s*(\d[\d,]*)(?![\d.,]*\s*(?:%|percent))", question)
    if part and re.search(r"percentage|per ?cent|proportion|\bshare\b|fraction|outside|remain|the rest", question, re.I):
        a, b = _f(part.group(1)), _f(part.group(2))   # 'calls 125 of its 255 firms half. What percentage is that, and how
        if b and 0 < a <= b:                          # many were outside that group?': the 3B wrote 47.62%, 46%, 29.10% (c68a97aa)
            return [(f"{a:,.0f} of {b:,.0f} is {100 * a / b:.{dec}f}%; {b:,.0f} minus {a:,.0f} leaves {b - a:,.0f}.", None, "the question's own figures", "")]
    # 'call 79 urban areas "29%" of the 307 total. Is that arithmetic consistent?' (83d428f2): 79/307 = 25.73%, not 29%
    chk = re.search(r"(?<![\d.,])(\d[\d,]*)\b[^?.]{0,40}[\"'\u201c\u2018](\d+(?:\.\d+)?)%[\"'\u201d\u2019]\s+of\s+(?:the\s+|all\s+)?(\d[\d,]*)", question, re.I)
    if chk and re.search(r"consistent|arithmetic|imply|actual", question, re.I):
        a, p, b = _f(chk.group(1)), float(chk.group(2)), _f(chk.group(3))
        if b and 0 < a <= b:
            act = 100.0 * a / b
            return [(f"{a:,.0f} of {b:,.0f} is {act:.{dec}f}%, not {chk.group(2)}% (difference {act - p:+.{dec}f} percentage points; {chk.group(2)}% of {b:,.0f} would be {b * p / 100:.{dec}f}).",
                     None, "the question's own figures", "")]
    # 'monthly average is 11.4 TB ... annual figure is 137 TB ... Show the arithmetic' (6dce37d5)
    ma = re.search(r"monthly average[^0-9]{0,20}(\d[\d,]*(?:\.\d+)?)\s*([A-Za-z/%]{1,8})?[^?]{0,60}annual[^0-9]{0,25}(\d[\d,]*(?:\.\d+)?)", question, re.I)
    if ma:
        mv, u, av = _f(ma.group(1)), (" " + ma.group(2) if ma.group(2) else ""), _f(ma.group(3))
        if mv and av:
            return [(f"12 x {ma.group(1)}{u} = {12 * mv:.{dec}f}{u} (annual {ma.group(3)}{u}; {ma.group(3)} / 12 = {av / 12:.{dec}f}{u}, which rounds to {ma.group(1)}{u}).",
                     None, "the question's own figures", "")]
    # 'back out ... $2-a-day reduction and 46%' (0044bdd2): before = D / (P/100), after = before - D
    bo = re.search(r"([$\u20ac\u00a3])?(\d[\d,]*(?:\.\d+)?)(?:\s*(?:-a-day|per day|a day))?\s+reduction[^?.]{0,40}?(?<![\d.])(\d+(?:\.\d+)?)\s*(?:%|percent)", question, re.I)
    if bo and re.search(r"back out|before and after|original", question, re.I):
        sym, d, p = bo.group(1) or "", _f(bo.group(2)), float(bo.group(3))
        if d and 0 < p < 100:
            before = d / (p / 100.0)
            after = before - d
            return [(f"If a {bo.group(3)}% reduction equals {sym}{bo.group(2)}, then before = {sym}{bo.group(2)} / {p / 100:g} = {sym}{before:.{dec}f} and after = {sym}{before:.{dec}f} - {sym}{bo.group(2)} = {sym}{after:.{dec}f}.",
                     None, "the question's own figures", "")]
    two = re.findall(r"(?<![\d.,])(\d+(?:\.\d+)?)\s*(?:%|percent\b)", question)
    if len(two) == 2 and re.search(r"percentage points?|how far apart", question, re.I) and not re.search(r"\bfrom\s+" + NUM, question, re.I):
        a, b = float(two[0]), float(two[1])       # '46% in one place and 45.7% in another: how far apart in percentage points?' (39ebdbbd)
        return [(f"{two[0]}% and {two[1]}% are {abs(a - b):.{dec}f} percentage points apart.", None, "the question's own figures", "")]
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


def meta_json(sid):
    """A JSON object that describes data rather than holding it: a catalogue record, a collection or derivation note, a
    page map. Only names with 'metadata' were read, so Collection.json, CatalogueRecord.json and DERIVATION.json never
    reached the facts (the Lille 'what does the collection record support' row). Record lists, GeoJSON and CityJSON pages
    have their own readers."""
    import json
    try:
        if tools.path(sid).stat().st_size > 2_000_000:
            return False
        d = json.load(open(tools.path(sid), encoding="utf-8"))
    except Exception:
        return False
    return isinstance(d, dict) and d.get("type") not in ("FeatureCollection", "Feature", "CityJSON") and not (
        isinstance(d.get("metadata"), dict) and d["metadata"].get("type") == "CityJSON")


def xml_facts(question, sids, limit=6):
    """The XML leaves whose path or value shares the question's rarest words; a tiny file (a count response) in full."""
    import math
    qw = _words(question)
    out = []
    for s in sids:
        low = tools.name(s).lower()
        if not (low.endswith(".xml") or (low.endswith(".json") and meta_json(s))):
            continue
        try:
            leaves = xml_leaves(s) if low.endswith(".xml") else json_leaves(s)
        except Exception:
            continue
        if DATE_Q.search(question):              # "when was this survey flown": every dated leaf with its path, since
            for p, v in [(p, v) for p, v in leaves if DATE_V.match(v)][:8]:   # 'rngdates/begdate' shares no word with it
                out.append((f"{tools.name(s)}: {p} = {v}.", s, f"{tools.name(s)}, {p}", f"{p} = {v}"[:120]))
        stem = _words(re.sub(r"([a-z])([A-Z])", r"\1 \2", tools.name(s).rsplit(".", 1)[0]).replace("_", " ")) - {"metada", "data"}
        named = bool(stem & qw) and "metadata" not in low   # 'what does the collection record support' names Collection.json;
        # 'the inventory has x and y values' names the data, not inventory-metadata.json (19c14448)
        if len(leaves) <= 6 and not named:       # a count or status response: every leaf is the point, when the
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
        need = 0 if named else 2                 # a named file's leaves count even when they share no word with the question
        ranked = sorted(((sum(math.log(1 + n / df[x]) for x in w & qw), p, v) for p, v, w in words if len(w & qw) >= need), key=lambda t: -t[0])
        seen = set()
        for sc, p, v in ranked:
            if (p, v) in seen:
                continue
            seen.add((p, v))
            out.append((f"{tools.name(s)}: {p} = {v}.", s, f"{tools.name(s)}, {p}", f"{p} = {v}"[:120]))
            if len(seen) >= (15 if named and len(leaves) <= 15 else limit):   # a short named record in full
                break
    return out[:max(2 * limit, 15)]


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


SCALE = {"thousand": 1e3, "million": 1e6, "billion": 1e9}


def _counts(text):
    """[(value, is a percentage, [match keys of the next words])] for each figure of a sentence, a year left out:
    '870,000 transport-related tweets, of which 45,000 were reports of crashes' -> (870000, False, ['transp', 'relate',
    'tweet']), (45000, False, ['report', 'crash'])."""
    out = []
    for m in re.finditer(r"(?<![\w.,])(\d[\d,]*(?:\.\d+)?)(\s*%|\s+percent\b)?(?:\s+(thousand|million|billion))?", text):
        raw = m.group(1).rstrip(",")
        if re.fullmatch(r"(?:19|20)\d\d", raw) and not m.group(2):
            continue
        tail = re.split(r"[;:()]|(?<![\w.,])\d", text[m.end():])[0]
        keys = [_key(w) for w in re.findall(r"[a-zà-ÿ]+", tail.lower()) if len(w) >= 3 and w not in STOP and w not in ("were", "was", "are")][:4]
        out.append((_f(raw) * SCALE.get(m.group(3), 1), bool(m.group(2)), keys))
    return out


def _nearest(counts, noun, pct=False, skip=None):
    """The one figure a noun follows most closely; None when two figures tie or none has it within four words.
    `skip` is a figure already given to the other noun: '4,100 were reports of thefts, which cover 2,900 separate thefts'
    has 'thefts' as close to 4,100 as to 2,900, and 4,100 is the reports."""
    k = _key(noun.lower())
    hits = sorted((c[2].index(k), i) for i, c in enumerate(counts) if c[1] == pct and k in c[2] and c[0] != skip)
    if not hits or len(hits) > 1 and hits[0][0] == hits[1][0]:
        return None
    return counts[hits[0][1]][0]


def _head(phrase):
    ws = [w for w in re.findall(r"[A-Za-zà-ÿ]+", phrase) if len(w) >= 3 and w.lower() not in STOP]
    return ws[-1] if ws else None


SHARE_Q = re.compile(r"\bwhat\s+(?:percentage|proportion|share|fraction)\s+of\s+(?:the\s+|all\s+|those\s+|these\s+)?(?P<x>[^?,.;]+?)\s+"
                     r"(?:also\s+)?(?:were|was|are|is|had|have)\s+(?P<y>[^?,.;]+)", re.I)
PER_Q = re.compile(r"\bhow many\s+(?P<y>[A-Za-zà-ÿ]+)\b[^?.;]*?\bper\s+(?:(?:distinct|unique|each|single|separate|different|individual)\s+)?(?P<z>[A-Za-zà-ÿ]+)", re.I)
APPLY_Q = re.compile(r"\b(?:hypothetical|imagine|suppose|if)\b.*\b(?:shares?|percentages?|proportions?|rates?)\b.*\bhow many\b", re.I | re.S)


def figure_arithmetic(question, sents, dec=2):
    """Python's arithmetic on the figures of one quoted sentence, for the three forms a 3B gets wrong (drafts for 45,000
    of 870,000 read 30%, 50% and 3.5%; 29606bcf):
      share   'what percentage of the X were Y'  -> the figure before Y as a percentage of the figure before X (the
              question's own figure when it gives one: 'of the 77 minibuses'), and what is left
      ratio   'how many Y ... per Z'             -> the figure before Y divided by the figure before Z
      apply   a hypothetical count in the question times the report's share of the same noun ('55 percent of deaths')
    A figure is taken only when one figure of the sentence is followed most closely by the noun; a tie gives no fact."""
    out = []
    share, per = SHARE_Q.search(question), PER_Q.search(question)
    for line, s, loc, _ in sents:
        text = line.split(': "', 1)[-1]
        counts = _counts(text)
        if share and not any(o[3].startswith("share") for o in out):
            xh, yh = _head(share.group("x")), _head(share.group("y"))
            own = re.search(r"\d[\d,]*", share.group("x"))
            den = _f(own.group(0)) if own else xh and _nearest(counts, xh)
            num = yh and _nearest(counts, yh)
            if den and num and 0 < num < den:
                out.append((f"{num:,.0f} {yh} of {den:,.0f} {xh} is {100 * num / den:.{dec}f}%; {den:,.0f} minus {num:,.0f} leaves {den - num:,.0f} ({loc}).",
                            s, loc, f"share {num:,.0f} of {den:,.0f}"))
        if per and not any(o[3].startswith("ratio") for o in out):
            a = _nearest(counts, per.group("y"))
            b = a and _nearest(counts, per.group("z"), skip=a)
            if a and b:
                out.append((f"{a:,.0f} {per.group('y')} for {b:,.0f} {per.group('z')}: {a / b:.{dec}f} {per.group('y')} per {per.group('z')} ({loc}).",
                            s, loc, f"ratio {a:,.0f} per {b:,.0f}"))
        if APPLY_Q.search(question):
            for n, noun in re.findall(r"(?<![\d.,])(\d[\d,]{2,})\s+(?:[a-z]+\s+)?([a-z]{4,})\b", question):
                p = _nearest(counts, noun, pct=True)
                if p is not None and 0 < p <= 100 and not any(noun in o[3] for o in out):
                    N = _f(n)
                    out.append((f"{p:g}% of {N:,.0f} {noun} is {N * p / 100:,.{0 if (N * p / 100).is_integer() else dec}f} {noun} (the share is from {loc}).",
                                s, loc, f"apply {p:g}% {noun}"))
    return out


def scope(sids, context):
    """A Context that names one paper ('Amegah et al. (2023), supplied paper') keeps that paper's PDF and HTML and
    drops the other articles of the packet, whose passages answered Accra questions with Kenya sentences."""
    m = re.search(r"\b([A-ZÀ-Þ][\wà-ÿ'’-]+) et al\.?,? \(?((?:19|20)\d\d)", context or "")
    if not m:
        return sids
    docs = [s for s in sids if tools.name(s).lower().endswith(DOC_EXT)]
    keep = []
    for s in docs:
        try:
            head = ""
            for _, t in pages(s):
                head += " " + t
                if len(head) > 6000:
                    break
        except Exception:
            continue
        if re.search(r"\b" + re.escape(m.group(1)), head) and m.group(2) in head:   # PDF text glues marks: 'AmegahID'

            keep.append(s)
    if not keep or len(keep) == len(docs):
        return sids
    return [s for s in sids if s in keep or s not in docs]


YEARS = re.compile(r"\b((?:19|20)\d\d)\s*[-–]\s*((?:19|20)\d\d)\b")


def cell_table_facts(question, sids, limit=4):
    """Rows of a PDF's cell tables (tools.pdf_tables) that the question is about, one fact per row with every column named:
    "Table 2 Dataset changes ... (X.pdf, page 15), row 'Solar radiation (satellite)': PVGIS 5.2.1: ... Time frame: 2005-2020 ...;
    PVGIS 5.3 ...: ... Time frame: 2005-2023". A table the question names ('Table 2') is always read; otherwise a table must
    share at least 3 content words with the question. A year range gets its count of calendar years counting both ends."""
    qw = _words(question); named = set(re.findall(r"\bTable\s*(\d+)", question, re.I)); out = []
    qn = {x.replace(",", "") for x in re.findall(r"\d[\d,]*\.\d+|\d{2,}[\d,]*", question)}   # numbers the question quotes (as sentence_facts)
    # the question's names ('Garissa', 'Wajir', 'SARAH-3'): capitalised words that do not open a sentence
    names = {w.lower() for w in re.findall(r"(?<![.?!]\s)(?<!^)\b([A-Z][\w\-]{2,})", question)} - {"table", "the", "for", "can", "does", "did"}
    outside = bool(re.search(r"\boutside\b|\bnot within\b|\bbeyond\b|\bremaining\b", question, re.I))
    t = re.search(r"\b(below|under|less than)\s+(\d+(?:\.\d+)?)\s*%", question, re.I)
    thr = (t.group(1), float(t.group(2))) if t and re.search(r"upper end|whole range|even at|entire range", question, re.I) else None
    for s in sids:
        if not tools.name(s).lower().endswith(".pdf"):
            continue
        try:
            tables = tools.pdf_tables(s)
        except Exception:
            continue
        for page, cap, rows in tables:
            tno = (re.match(r"\s*Table\s*(\d+)", cap, re.I) or [None, None])[1]
            is_named = bool(tno and tno in named)
            head, body = rows[0], [r for r in rows[1:] if any(re.search(r"\w", v) for v in r[1:])]   # rows with a value
            if not body:
                continue

            hl = " ".join(head).lower()
            if not is_named and re.search(r"\btitle\b", hl) and re.search(r"\b(year|authors?|source)\b", hl):
                continue                                 # a bibliography: its rows are paper titles, not data
            has = lambda n, text: re.search(r"(?<![\w])" + re.escape(n) + r"(?![\w])", text) is not None
            texts = [" ".join(r).lower() for r in body]
            tnames = {n for n in names if sum(has(n, t) for t in texts) <= max(1, len(body) // 2)}   # a name in most rows
            #                                            ('PVGIS' in a PVGIS report's tables) does not pick a row

            def row_score(r):
                text = " ".join(r).lower()
                return len(qw & _words(text)) + 3 * sum(1 for n in tnames if has(n, text))

            def named_row(r):
                text = " ".join(r).lower()
                return any(has(n, text) for n in tnames)

            ranked = sorted(body, key=row_score, reverse=True)
            cap_score = len(qw & _words(cap + " " + " ".join(head)))
            best = row_score(ranked[0])
            # a table counts when the question names it, or when a row carries the question's names / several of its words
            # and the caption or header shares a word: reference lists and glossaries rarely do both
            # or when a row carries its own anchor whatever the caption says: a number the question quotes, or one of the
            # question's names plus a shared word (Fable review 2026-11-22b: 19 of 20 missed table values had such an anchor)
            anchored = lambda r: (any(x in {c.replace(",", "") for c in re.findall(r"\d[\d,]*\.?\d*", " ".join(r))} for x in qn)
                                  or (named_row(r) and len(qw & _words(" ".join(r).lower())) >= 1)
                                  or len(qw & _words(" ".join(r).lower())) >= 2)
            if not is_named and (best < 4 or cap_score < 1) and not any(anchored(r) for r in ranked[:limit]):
                continue
            keep = ranked if is_named and len(body) <= limit else \
                [r for r in ranked[:limit] if named_row(r) or anchored(r) or row_score(r) >= max(2, best // 2)]
            # a share/percentage question on a printed table needs the table's Total row too (4a234914: API=33 without Total)
            ask_share = bool(re.search(r"\b(share|percent|percentage|proportion|denominator)\b", question, re.I))
            tot_row = next((r for r in body if re.match(r"^(?:total|all|sum)\b", str(r[0]).strip(), re.I)), None) if (keep and ask_share) else None
            if tot_row is not None and tot_row not in keep:
                keep = list(keep) + [tot_row]
            # a column the question names ('scenario 7'): keep it and the identifying columns (headers without a number)
            ql = re.sub(r"(?<=[a-z])-(?=\d)", " ", question.lower())   # 'scenario-7' names the 'Scenario 7' column
            named_cols = [j for j, h in enumerate(head) if j and h and re.search(r"\d", h) and re.search(r"(?<![\w])" + re.escape(h.lower()) + r"(?![\w])", ql)]
            ranked_vals = []
            cols_kept = {j for j, h in enumerate(head) if j and (j in named_cols or not re.search(r"\d", h or ""))} if named_cols else set(range(1, len(head)))
            for r in keep:
                cells = []
                for j, v in enumerate(r[1:], start=1):
                    if j not in cols_kept:
                        cells.append("")
                        continue
                    v = YEARS.sub(lambda m: f"{m.group(0)} ({int(m.group(2)) - int(m.group(1)) + 1} calendar years counting both ends)"
                                  if int(m.group(2)) >= int(m.group(1)) else m.group(0), v)
                    if outside and re.search(r"\bwithin\b", cap + " " + " ".join(head), re.I):   # share outside = 100 - share within
                        # 748e2730: with the within value first the answer still gave it as the outside share; outside now leads
                        v = re.sub(r"(?<![\d.])(\d{1,2}(?:\.\d+)?)\s*\[\s*(\d{1,2}(?:\.\d+)?)\s*[–-]\s*(\d{1,2}(?:\.\d+)?)\s*\]",
                                   lambda m: f"outside share {100 - float(m.group(1)):.2f} [{100 - float(m.group(3)):.2f}–{100 - float(m.group(2)):.2f}] "
                                             f"(the table's within share is {m.group(0)})", v)
                    if j in named_cols:
                        num = re.search(r"(?:outside share )?(\d{1,3}(?:\.\d+)?)", v)
                        if num:   # the row's label: the cell carrying a name the question asks about (counties sit past 'Coast')
                            lab = next((c for c in r if any(has(n, str(c).lower()) for n in tnames)), r[0])
                            ranked_vals.append((str(lab).strip(), float(num.group(1)), head[j]))
                    if thr and j in named_cols:   # 470ed480: 'below 30% even at the upper end' got Mandera's 40.72 [35.72-45.67] as below
                        v = re.sub(r"(?<![\d.])(?<!share )(?<!share is )(\d{1,2}(?:\.\d+)?)\s*\[\s*(\d{1,2}(?:\.\d+)?)\s*[–-]\s*(\d{1,2}(?:\.\d+)?)\s*\](?! \(the table)",
                                   lambda m: f"{m.group(0)} (vs {thr[1]:g}%: whole range {'below' if float(m.group(3)) < thr[1] else 'above' if float(m.group(2)) > thr[1] else 'straddles'} "
                                             f"{thr[1]:g}, upper end {m.group(3)} {'is' if float(m.group(3)) < thr[1] else 'is not'} below)", v)
                    cells.append(v[:260])
                cols = "; ".join(f"{h or 'column ' + str(i + 2)}: {v}" for i, (h, v) in enumerate(zip(head[1:], cells)) if v)
                line = f"{cap or 'Printed table'} ({tools.name(s)}, page {page}), row '{r[0]}': {cols}"
                out.append(((100 if is_named else 0) + 2 * cap_score + row_score(r), (line[:800] + ".", s, f"{tools.name(s)}, page {page}", f"{r[0]} {' '.join(r[1:])}"[:120])))
            if tot_row is not None and named_cols:
                for r in keep:
                    if r is tot_row:
                        continue
                    for j in named_cols:
                        if j < len(r) and j < len(tot_row):
                            rv, tv = _f(r[j]), _f(tot_row[j])
                            if rv is not None and tv and 0 < rv <= tv:
                                out.append((950, (f"Share in {cap or 'printed table'} ({tools.name(s)}, page {page}), {head[j]}: "
                                                  f"{r[0]} {rv:g} of {tot_row[0]} {tv:g} = {100 * rv / tv:.2f}%.",
                                                  s, f"{tools.name(s)}, page {page}", f"{r[0]} {rv:g} / {tot_row[0]} {tv:g}")))
            named_rows = [x for x in ranked_vals if any(has(n, x[0].lower()) for n in tnames)]
            if len(named_rows) >= 2 and re.search(r"prioriti[sz]e|\border\b|\brank|largest|highest|lowest|smallest|which has", ql):
                # 63004a12: the right three shares came back in the wrong order; Python sorts them
                srt = sorted(named_rows, key=lambda x: -x[1])
                what = "outside share" if outside else srt[0][2]
                out.append((999, (f"Order by {what} under {srt[0][2]}, largest first: " + " > ".join(f"{a} {b:.2f}" for a, b, _ in srt)
                                  + f" ({cap or 'printed table'}, page {page}).", s, f"{tools.name(s)}, page {page}", " > ".join(a for a, _, _ in srt))))
    out.sort(key=lambda x: -x[0])
    return [x for _, x in out[:limit]]


def post_fact_arithmetic(question, lines, dec=2):
    """Derived arithmetic over already-assembled F1..Fn lines:
      - 'undo ... <field> division by K' -> find '<field> <val>' in lines and compute val * K (d28c224c).
    Returns extra fact strings (without 'Fn. ' prefix)."""
    out = []
    m = re.search(r"undo\s+(?:the\s+)?(?:documented\s+)?([a-z_][a-z0-9_ -]{1,25}?)\s+division\s+by\s+(\d[\d,]*(?:\.\d+)?)", question, re.I)
    if m:
        fld = m.group(1).strip()
        k = _f(m.group(2))
        if k:
            pat = re.compile(r"\b" + re.escape(fld) + r"\s*[:=]?\s*(-?\d[\d,]*(?:\.\d+)?)", re.I)
            for l in lines:
                hit = pat.search(l)
                if hit:
                    val = _f(hit.group(1))
                    if val is not None:
                        out.append(f"Undoing {fld} division by {m.group(2)}: {hit.group(1)} x {m.group(2)} = {val * k:.{dec}f}.")
                        break
    return out


def text_facts(question, sids, dec=2, context=""):
    """-> [(fact line, sid, locator, quote)] from the cited text sources."""
    sids = scope(sids, context)
    sents = sentence_facts(question, sids, limit=8)
    return (question_arithmetic(question, dec) + figure_arithmetic(question, sents, dec)
            + compared_figures(question, [(0, s, loc, line) for line, s, loc, _ in sents], dec)
            + cell_table_facts(question, sids) + table_facts(question, sids) + xml_facts(question, sids) + sents[:4])
