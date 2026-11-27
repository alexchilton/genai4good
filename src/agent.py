"""Answer one question: plan and run the typed table operations (ops), check the guide passages (one JSON call), settle
the yes/no verdict (verdict), add the fact modules' lines (factmodules) and the report text facts (textfacts), and let
the model write the answer from the numbered facts (writer). The model and its per-question budget live in llm.
"""
import contextlib
import io
import json
import re
import signal

import codeagent
import compose
import facts as factlist
import ground
import guides
import ops
import factmodules
import textfacts
import verdict as verdicts
from llm import Budget, chat                     # re-exported: run_dev uses agent.chat / agent.Budget
from writer import WRITE_SHOTS, WRITE_SYS, _content, _nums, clean_refs, write_answer   # WRITE_*: re-exported for make_nb01
import tools

REF_BUDGET = 16000                              # characters of references per prompt
RESERVE = 1200                                  # tokens kept for the guide check and the answer after the code calls

CODE_SYS = """You answer questions about municipal data. Python has already found the relevant cells, rows and passages
and labelled them R1, R2, ... Write ONE short python block that computes the answer from them:
  v("R7")   -> the stored value of R7 (a number for numeric cells; a dict of column -> value for a table row or a
               feature, which also holds area_m2 / area_ha / area_km2 / length_m when it has a geometry; for a
               "column" reference a dict with n_rows, n_distinct, n_null, n_blank_or_null, counts {value: n} and,
               for numbers, sum / mean / min / max)
  s("R7")   -> the displayed value of R7 parsed as a number (use when the context says "as visibly formatted/displayed")
  t("R7")   -> the text of R7 (a guide passage, a note, a row) to quote as the reason for a yes/no or a caveat
For "Can we / Is that / Should we / Does X mean Y" questions, look for the guide or note passage that settles it and set
FACTS = {"verdict": "yes" or "no", "reason": t("R..")} with that passage in USED.
It must set FACTS (dict: every number, name and date the answer needs, unrounded unless the question says otherwise)
and USED (list of the R-ids the answer depends on). Use only the R-ids given; never type a value yourself.
If the references cannot answer the question, set FACTS = {"insufficient": "<what is missing>"} and USED to the R-ids
that show it.

EXAMPLE
QUESTION: What was the residential share of Helsinki's total energy use in 2024? Use stored cell values.
REFERENCES:
R4: [Tulokset!A15] row 'Helsinki' col 'Helsinki' = 'Helsinki'
R5: [Tulokset!AA15] row 'Helsinki' col '2024' = '2024' (stored 2024)
R18: [Tulokset!A22] row 'Yhteensä' col 'Helsinki' = 'Yhteensä'
R19: [Tulokset!AA22] row 'Yhteensä' col '2024' = '14,673' (stored 14673.107)
R22: [Tulokset!A24] row 'Asuminen' col 'Helsinki' = 'Asuminen'
R23: [Tulokset!AA24] row 'Asuminen' col '2024' = '6,669' (stored 6669.376)
```python
total = v("R19")          # Yhteensä = total
resid = v("R23")          # Asuminen = housing / residential
FACTS = {"helsinki_residential_share_pct": 100 * resid / total, "year": 2024}
USED = ["R19", "R23"]
```"""

GUIDE_SYS = """You check a question about municipal data against the guide passages that come with the data.
Many questions carry a premise or a plan ("Can we...", "Is that enough...", "Does X mean Y...", "A colleague says...").
The guide often says why it is wrong, what the data does not establish, or which rule applies.
Return JSON with:
  verdict: "yes", "no", "partly", "cannot_determine" (the supplied data and guides do not contain what is needed),
           or "numbers_only" (the question only asks for values, with no yes/no or judgement part)
  passage: the id of the passage that settles it, or "none" if no passage applies
  reason:  one sentence that states the rule or caveat in the passage's own words"""

ANSWER_SYS = """Write the final answer to the question in plain English: 1-4 plain sentences, no lists, no numbering.
Use ONLY the computed facts and the guide check; never introduce a number that is not in the computed facts.
If the user message says LEAD WITH, start with exactly that word, then the numbers, then the reason from the guide.
Give every number the question asks for, with its unit and the rounding the question or context asks for.
If something the question needs is missing from both, say exactly what is missing.
Do not mention Python, code, references, passages or the facts dictionary."""





def guide_quote(text, question, limit=400):
    """The guide's sentences that share most measure words with the question, in their own order, up to `limit`
    characters. A 300-character slice cut 41108499's note before "the calendar year 2024", and the 3B wrote 2025."""
    sents = [x.strip() for x in re.split(r"(?<=[.;])\s+", text) if x.strip()]
    qs = ops._stems(question)
    ranked = sorted(range(len(sents)), key=lambda i: -len(ops._stems(sents[i]) & qs))
    keep, n = set(), 0
    for i in ranked:
        if n + len(sents[i]) > limit and keep:
            continue
        keep.add(i); n += len(sents[i]) + 1
    return " ".join(sents[i] for i in sorted(keep))[:limit]



def run_code(code, refs, timeout=60):
    by = {r.rid: r for r in refs}

    def _ref(rid):
        if rid not in by:
            raise KeyError(f"{rid} does not exist; the references are {', '.join(list(by)[:60])}")
        return by[rid]

    def v(rid):                                   # a passage or a column list has no value: its text instead
        r = _ref(rid)
        return r.text if r.value is None else r.value

    def s(rid):
        x = re.sub(r"[^0-9.\-]", "", _ref(rid).text.split(" = ", 1)[-1].split(" (stored")[0].replace(",", ""))
        return float(x)
    import datetime, numpy as np, pandas as pd
    def t(rid):
        return _ref(rid).text

    g = {"v": v, "s": s, "t": t, "np": np, "pd": pd, "datetime": datetime}
    g.update({k: getattr(tools, k) for k in ("table", "vector", "cells", "cell", "layers")})

    def alarm(*_):
        raise TimeoutError(f"code ran longer than {timeout}s")
    signal.signal(signal.SIGALRM, alarm); signal.alarm(timeout)
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            exec(compile(code, "<model>", "exec"), g)
    finally:
        signal.alarm(0)
    if "FACTS" not in g:
        raise ValueError("the code did not set FACTS")
    used = [u for u in g.get("USED", []) if u in by]
    if not used and "insufficient" not in g["FACTS"]:
        raise ValueError("USED is empty: list the R-ids the answer depends on")
    if not re.search(r"""\b[vst]\(\s*["']R\d+["']\s*\)""", code) and "insufficient" not in g["FACTS"]:
        raise ValueError('the code reads no reference: every value must come from v("R.."), s("R..") or t("R..")')
    return g["FACTS"], used


def extract_code(text):
    m = re.findall(r"```(?:python)?\n(.*?)```", text, re.S)
    return m[-1] if m else text


DECIMALS = {}
WORD_N = {"zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5}


def context_decimals(text):
    """'to two decimal places' -> 2; facts are printed at the reporting precision the Context asks for."""
    m = re.search(r"\bto (zero|one|two|three|four|five|\d) decimal", text, re.I)
    return None if not m else (int(m.group(1)) if m.group(1).isdigit() else WORD_N[m.group(1).lower()])


COMPLEMENT = re.compile(r"\b(outside|excluding|except|other than|rest of)\b", re.I)


def named_places(question, options, picked):
    """The model's place pick, corrected by what the question says verbatim: a place it names is always in; a place
    named only inside 'the rest of X' / 'outside X' / 'excluding X' means the option holding X and a complement word,
    not X (2e0fb2b9, run 11: "London or the rest of England" was picked as England + England outside London)."""
    out = list(picked)
    for o in options:
        hits = [m for m in re.finditer(r"(?<![\w])" + re.escape(o) + r"(?![\w])", question, re.I)]
        if not hits:
            continue
        plain = [m for m in hits if not COMPLEMENT.search(question[max(0, m.start() - 16):m.start()])]
        if plain:
            out.append(o)
        else:
            comp = [x for x in options if x != o and o.lower() in x.lower() and COMPLEMENT.search(x)]
            out += comp[:1]
            out = [x for x in out if x != o]
    return list(dict.fromkeys(out))


def answer(row, m, log=print):
    budget = Budget()
    d = context_decimals(row["Question"] + " " + row["Context"])
    DECIMALS.clear(); DECIMALS.update({"n": d} if d is not None else {})
    sids = json.loads(row["Source_IDs"])
    op_facts, op_evidence, _ = ops.plan_and_run(row, sids, chat, budget, guides.passages(row["Question"], row["Context"], sids), log)
    facts, used, failed = op_facts or {}, [], not op_facts   # no free-form code: with no table the guide check answers
    evidence = list(op_evidence)
    yes_no = verdicts.has_yes_no(row["Question"])
    check = guide_check(row, sids, facts, budget, log, yes_no)
    if check.get("passage_obj") is not None:
        p = check["passage_obj"]
        evidence.append(f"{p.sid} | {p.locator} | {p.text[:120]}")
    verdicts.settle_guide(row["Question"], check, log)
    VERDICT = {"yes": "Yes.", "no": "No.", "cannot_determine": "The supplied data cannot settle this."}
    lead = VERDICT.get(check.get("verdict"), "") if yes_no else ""
    reason = str(check.get("reason", "")).strip() if (yes_no or check.get("passage_obj") is not None) else ""
    fallback = compose.answer_text(facts, row["Question"], DECIMALS.get("n", 2), lead, reason)
    verdict, reason, pv, prof = verdicts.first_verdict(row["Question"], check, facts, yes_no, reason)
    rfacts, lfacts = factmodules.computed_facts(row, sids, DECIMALS.get("n"), log)
    verdict, reason = verdicts.final_verdict(row["Question"], verdict, reason, yes_no, pv, rfacts + lfacts, log)
    ents = []
    opts = factlist.entity_options(facts)
    if len(opts) > 2 and factlist.COMPARE.search(row["Question"]):
        ents = named_places(row["Question"], opts, [lab for lab, _ in ground.pick(chat, budget, row["Question"], opts, "places or groups", 4, log)])
        log(f"  places after the named-place check: {ents}")
    sheets = factlist.sheet_options(facts)
    sheet = ""
    if len(sheets) > 1:                          # several sheets hold the same rows (journeys, per head, concessionary share)
        got = ground.pick(chat, budget, row["Question"], sheets, "tables (each line says what the table measures)", 1, log)
        sheet = got[0][0] if got else ""
    lines = factlist.fact_list(facts, row["Question"], row["Context"], DECIMALS.get("n", 2), verdict,
                               reason if verdict else "", ents, sheet)
    if check.get("passage_obj") is not None and not verdict:
        lines.append(f"F{len(lines) + 1}. Guide: \"{guide_quote(check['passage_obj'].text, row['Question'])}\"")
    full = {}                                    # evidence line -> the whole fact it stands for (its claim is cut at 120)
    for x, sid, loc, quote, *_ in rfacts:
        lines = [l for l in lines if "No computed value answers" not in l]
        lines.append(f"F{len(lines) + 1}. {x}")
        evidence.insert(0, f"{sid} | {tools.name(sid)}, {loc} | {quote}"); full[evidence[0]] = x
    for x, sid, loc, quote, *_ in lfacts:
        lines = [l for l in lines if "No computed value answers" not in l]
        lines.append(f"F{len(lines) + 1}. {x}")
        evidence.insert(0, f"{sid} | {loc} | {quote}"); full[evidence[0]] = x
    try:
        tfacts = textfacts.text_facts(row["Question"], sids, DECIMALS.get("n", 2), row["Context"])   # PDF / HTML / note figures
    except Exception as e:
        tfacts = []; log(f"  textfacts: failed {type(e).__name__}: {str(e)[:120]}")
    tev = []                                     # text facts come best first; inserting each at 0 reversed them, so the
    for x, sid, loc, quote in tfacts:            # evidence line was the weakest quote (377d1f5b cited F14, not F12)
        if len(lines) >= 14:
            break
        lines = [l for l in lines if "No computed value answers" not in l]
        lines.append(f"F{len(lines) + 1}. {x}")
        if sid:
            tev.append(f"{sid} | {loc} | {quote}"); full[tev[-1]] = x
    for x in textfacts.post_fact_arithmetic(row["Question"], lines, DECIMALS.get("n", 2)):
        lines.append(f"F{len(lines) + 1}. {x}")
    evidence[:0] = tev
    for x, sid, loc, quote in guides.code_facts(row["Question"], row["Context"], sids):
        if x not in " ".join(lines):
            lines.append(f"F{len(lines) + 1}. {x}")
            evidence.insert(0, f"{sid} | {loc} | {quote}"); full[evidence[0]] = x
    def run_agent(lines):                        # the model computes what the fact modules missed (src/codeagent.py)
        added = 0
        try:
            for x, sid, loc, claim in codeagent.run(row, sids, lines, budget, m, log):
                lines = [l for l in lines if "No computed value answers" not in l]
                lines.append(f"F{len(lines) + 1}. {x}"); added += 1
                if sid:
                    evidence.insert(0, f"{sid} | {loc} | {claim[:120]}"); full[evidence[0]] = x
        except Exception as e:
            log(f"  agent: failed {type(e).__name__}: {str(e)[:120]}")
        return lines, added

    def write(lines):
        log("  facts:\n    " + "\n    ".join(lines))
        t = clean_refs(write_answer(row, lines, verdict, budget, fallback, log))
        t = verdicts.drop_restated_claim(row["Question"], t, log)
        return verdicts.tidy_lead(row["Question"], t, log)

    ran = codeagent.ON and codeagent.wanted(lines)
    if ran:
        lines, _ = run_agent(lines)
    text_ = write(lines)
    if codeagent.ON and not ran and codeagent.retry_after(text_):   # GATE=refusal: the modules' answer refused
        log("  agent: modules-only answer refused, running the agent")
        lines, added = run_agent(lines)
        if added:
            text_ = write(lines)
    want_ = answer_wants(text_)
    if want_ and not any(numbers_hit(full.get(e) or e.split(" | ", 1)[-1], want_) for e in evidence):
        names = {}                               # a fact line prints the file it came from; that names the source to cite
        for sid in sids:
            try:
                names[sid] = tools.name(sid)
            except Exception:
                pass
        for f_line in fact_evidence(lines, text_, names)[:3]:
            evidence.insert(0, f_line); full[f_line] = f_line.split(" | ", 2)[-1]
    evidence = order_evidence(evidence, text_, full)
    check.pop("passage_obj", None)
    return dict(answer=text_, evidence=evidence[:12], facts=facts, used=used, nrefs=0, code_failed=failed,
                guide=check, calls=budget.calls, tokens=budget.tokens)






def answer_wants(answer):
    """The answer's figures with the decimals it printed them at. A year names the period, not the cell (2e0fb2b9
    cited BUS01d), so it is not a value the evidence must print; a figure inside a URL ('?limit=1') is part of a link,
    not a graded value."""
    return [(float(x), len(x.split(".")[1]) if "." in x else 0) for x in _nums(re.sub(r"https?://\S+", " ", answer))
            if not re.fullmatch(r"(19|20)\d{2}", x)]


def match_number(h, v, d):
    """Does the figure `h` printed in an evidence line show the answer's value `v`? Each is compared at the answer's own
    decimals, and a percentage may be printed as a fraction (0.7092 for 70.92%). At zero decimals the figure must be
    integral: 'longitude 3.071877' is not the answer's '3 address links' and 'X5 3.50' is not 'X8 is 4', yet rounding
    matched both and the re-cut anchored on the coordinate (0bdc7a8d, 24e7193a). A claim the judge can read has to
    print the value itself."""
    if round(h, d) == round(v, d):
        return d > 0 or float(round(h, 6)).is_integer()
    return round(100 * h, d) == round(v, d) and (d > 0 or float(round(100 * h, 6)).is_integer())


def numbers_hit(text, want, match=match_number):
    """How many of the answer's distinct values the text prints."""
    have = []
    for x in _nums(text):
        try:
            have.append(float(x))
        except ValueError:
            continue
    return sum(any(match(h, v, d) for h in have) for v, d in want)


def order_evidence(evidence, answer, full=None):
    """The evidence line that reaches Zindi is the first one: put first the line holding most of the answer's numbers
    (each compared at the answer's own decimals); ties keep the operation order. A line is judged on the whole fact it
    stands for (`full`), not its 120-character claim, and the first line's claim is then re-cut around the answer's
    number: in run h1 the first line held none of the answer's numbers on 25 of 128 rows, mostly because the claim stopped
    before them ('ethekwini_north_2021.tif inside eThekwini: 204,420.86 ha of valid cells ...' for 'Mangroves 40.68 ha',
    0c8afc53)."""
    full = full or {}
    want = answer_wants(answer)
    evidence = [e for e in evidence if not ("rows where all rows" in e and "| lookup in" in e)]   # an unfiltered lookup
                                                           # shows an arbitrary first row (1bbb3964 cited tpo-groups.csv)

    def body(line):
        return full.get(line) or line.split(" | ", 1)[-1]

    def hits(line):
        return numbers_hit(body(line), want)
    if want:
        out = sorted(evidence, key=lambda e: -hits(e))
        if out and out[0] in full:
            fact = full[out[0]]
            claim = out[0].split(" | ", 2)[-1]
            if hits(out[0]) > numbers_hit(claim, want) or cut_inside_token(claim, fact):
                out[0] = recut(out[0], fact, want, match_number)
            out[0] = finish(out[0], fact)          # a claim that stops inside a word or a numeral is completed
        return out
    aw = _content(answer)                        # an answer without figures (87 Test rows): the line that shares most of its
    return sorted(evidence, key=lambda e: -len(_content(e.split(" | ", 1)[-1]) & aw))   # words; ties keep the order


def cut_inside_token(claim, fact):
    """True when the claim is a prefix of its fact that stops in the middle of a word or a numeral, the way a module's
    'quote[:120]' cut does ('... the inventory adds a TLM3D_ namespace (72,900 records', '24.05[21.43'): the judge reads
    the fragment as a truncated value (15 rows in run h8), so such a claim is re-cut around the answer's figure."""
    text = " ".join(re.sub(r"^Quoted from [^:]*:\s*", "", fact).split())
    core = claim.strip().lstrip(".").strip()
    if len(core) < 20:
        return False
    p = text.find(core)
    if p < 0:
        return False
    e = p + len(core)
    return e < len(text) and bool(re.match(r"[\w.,]", text[e]))


def recut(line, fact, want, match, width=120):
    """The evidence line with its claim re-cut from the whole fact: the window of `width` characters that prints the
    most of the answer's figures, starting a little before one of them, on word boundaries ('...Mangroves (code 95)
    40.68 ha ...'). The first matching figure used to win, so a page of rows cited the first row and dropped the value
    the answer repeats: 23b0c7c2's claim printed 'recorded fatal 37' but not 905.89, 24e7193a's printed X5 3.50 but not
    16.08."""
    sid_loc = line.rsplit(" | ", 1)[0]
    text = " ".join(re.sub(r"^Quoted from [^:]*:\s*", "", fact).split())
    best = None
    for m in re.finditer(r"(?<![\w.])-?\d[\d,]*(?:\.\d+)?", text):
        try:
            h = float(m.group(0).replace(",", ""))
        except ValueError:
            continue
        if not any(match(h, v, d) for v, d in want):
            continue
        a = max(0, m.start() - 40)
        a = text.rfind(" ", 0, a) + 1 if a else 0
        win = text[a:a + width]
        if a + width < len(text) and " " in win:
            win = win[:win.rfind(" ")]
        score = (numbers_hit(win, want, match), -m.start())     # most values printed first, then the earliest figure
        if best is None or score > best[0]:
            best = (score, win, a)
    if best is None:
        return line
    _, win, a = best
    return f"{sid_loc} | {'...' if a else ''}{win.strip()}"


def finish(line, fact, limit=240):
    """Complete a claim whose source fact continues the word or numeral it stops in ('... the inventory adds a TLM3D_
    namespace (72,900 records'): a truncated token reads as a different value, and a claim that ends inside a phrase
    gives the judge nothing to check. Only adds characters, never moves the claim's start."""
    sid_loc, sep, claim = line.rpartition(" | ")
    if not sep:
        return line
    core = claim.strip().lstrip(".").strip()
    if len(core) < 20:
        return line
    text = " ".join(re.sub(r"^Quoted from [^:]*:\s*", "", fact).split())
    p = text.find(core)
    if p < 0:
        return line
    e0 = p + len(core)
    e = e0
    while e < len(text) and e - p < limit and re.match(r"[\w.,]", text[e]):
        e += 1
    if e == e0:
        return line
    return f"{sid_loc} | {claim}{text[e0:e]}"


def fact_evidence(lines, answer, names):
    """Evidence lines for Python's own fact lines when no operation quote prints the answer's numbers: the judge reads
    only the first evidence line, and a derived fact ('Records: 100 (file Records.json)') is sometimes the only place
    the number it grades appears (4278567c: 'There are 100 building records' cited Collection.json's detail_query URL,
    and 0bdc7a8d's '5 from BAN, 3 from bdnb, 8 links' cited a building record's coordinates). `names`: source id ->
    the file name a fact line prints after '(file ...)'. Returns [] when no fact line names a source."""
    want = answer_wants(answer)
    if not want:
        return []
    out = []
    for x in lines:
        x = re.sub(r"^F\d+\.\s*", "", str(x)).strip()
        if not x or x.startswith(("Verdict", "Guide:", "No computed value")):
            continue
        if not numbers_hit(x, want):
            continue
        m = re.search(r"\(file ([^)]+)\)", x)
        fname = m.group(1).strip() if m else ""
        sid = next((s for s, n in names.items() if n and n.lower() == fname.lower()), "")
        if not sid:                              # record facts name their file inline ('... in details.json: ...'),
            for s, n in sorted(names.items(), key=lambda kv: -len(kv[1] or "")):   # so cite a source only when its
                if n and re.search(r"(?<![\w.-])" + re.escape(n) + r"(?![\w])", x, re.I):   # own file name is printed
                    sid, fname = s, n
                    break
        if not sid:
            continue
        claim = re.sub(r"\s*\(file [^)]*\)\s*\.?\s*$", "", x).strip().rstrip(".") + "."
        head = claim.split(":", 1)[0] if ":" in claim else ""
        loc = f"{fname}, {head}" if head and fname.lower() not in head.lower() else (head or fname)
        if len(claim) > 130:                     # the whole line must fit make_submission's 240 chars; end on a clause
            c = claim[:130]
            j = c.rfind("; ")
            claim = (c[:j] + ".") if j > 60 else c[:c.rfind(" ")].rstrip(" ,;:") + "."
        out.append(f"{sid} | {loc[:80]} | {claim}")
    return out


def facts_text(facts):
    """Typed-operation facts as Python-written sentences; free-code facts as slimmed JSON."""
    if any(k.startswith("result_") or k in ("changes_between_the_cells_read", "quotients_of_the_values_read") for k in facts):
        return "\n".join(ops.fact_lines(facts, DECIMALS.get("n", 4)))
    return json.dumps(slim(facts), default=str)


def slim(x, depth=0):
    """Facts for a prompt: long strings cut, big dicts and lists shortened, so the numbers stay inside the budget."""
    if isinstance(x, dict):
        items = list(x.items())[:40]
        return {k: slim(v, depth + 1) for k, v in items if not (isinstance(v, str) and len(v) > 300)}
    if isinstance(x, (list, tuple)):
        return [slim(v, depth + 1) for v in list(x)[:30]]
    if isinstance(x, str):
        return x[:200]
    return x


def guide_check(row, sids, facts, budget, log=print, yes_no=True):
    """One JSON call: verdict, the settling guide passage (an enum of the passage ids) and a one-sentence reason."""
    ps = guides.passages(row["Question"], row["Context"], sids)
    if not ps or not budget.ok():
        return {"verdict": "numbers_only" if (facts or not yes_no) else "cannot_determine", "reason": "", "passage": "none", "n_passages": len(ps)}
    schema = {"type": "object", "properties": {
        "verdict": {"type": "string", "enum": ["yes", "no", "cannot_determine"] if yes_no else ["numbers_only"]},
        "passage": {"type": "string", "enum": [p.pid for p in ps] + ["none"]},
        "reason": {"type": "string"}}, "required": ["verdict", "passage", "reason"]}
    user = (f"QUESTION: {row['Question']}\nCONTEXT: {row['Context']}\n"
            f"COMPUTED FACTS: {facts_text(facts)[:1500] if facts else 'none'}\nGUIDE PASSAGES:\n"
            + "\n".join(f"{p.pid} [{p.locator}]: {p.text}" for p in ps))
    out = ground.json_call(chat, [{"role": "system", "content": GUIDE_SYS}, {"role": "user", "content": user}], budget, 300,
                           schema, log, "guide check")
    if out is None:
        return {"verdict": "cannot_determine", "reason": "", "passage": "none", "n_passages": len(ps)}
    by = {p.pid: p for p in ps}
    out["passage_obj"] = by.get(out.get("passage"))
    out["n_passages"] = len(ps)
    log(f"  guide: {out.get('verdict')} {out.get('passage')} {str(out.get('reason'))[:160]}")
    return out
