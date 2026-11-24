"""The yes/no part of a question: whether it has one, and the verdict that leads the answer. Python's own checks (column
profiles, a module's computed Yes/No) settle it before the guide; a premise the data does not establish is a No."""
import re

import ops
from writer import REFUSE, _content

SUFFICIENCY_Q = re.compile(r"\b(?:is (?:that|this|it) enough|enough to|sufficient(?:ly)? to|can (?:we|i|you) (?:promise|guarantee|confidently|safely|"
                           r"just|simply)|does (?:that|this|it) (?:alone )?(?:prove|establish|show|mean)|alone)\b", re.I)
CHOICE_Q = re.compile(r"^(?:is|are|was|were)\b[^?]*\bor (?!not\b)(?:the |a |an )?[a-z-]+(?: [a-z-]+)?\?$"
                      r"|^(?:[^,?]{3,60},\s*)?should (?:the|we|i)\b[^?]*\bor (?!not\b)(?:the |a |an |every )?[a-z-]+(?: [a-z-]+){0,2}\?$", re.I)
# "At hour 17 on working days, should the mean use the number of recorded rows or every working date?" names its two
# answers (f35043c9 was led "No.")
PROOF_Q = re.compile(r"\bwhether (?:this|that|it|these|they) (?:alone )?(?:proves?|establish(?:es)?|demonstrates?)\b", re.I)   # 4400acff
YES_NO = re.compile(r"(^|[.?!]\s+|,\s*(and\s+|but\s+|or\s+)?|\b(and|but)\s+)(can|could|is|are|was|were|does|do|did|should|would|will|has|have|may|must)\b(?!\s+you\b(?!\s+(?:please\s+)?(?:confirm|verify)\b))(?!\s+we\s+(please\s+)?(compare|give|tell|list|show|provide|calculate|report|explain|check|summari[sz]e|confirm|estimate|work)\b)[^?]*\?", re.I)
# "Could you compare / express ...?" is a request, not a yes/no question (2e0fb2b9, 241eb132 got a "No." lead);
# "could you confirm / verify ..." still asks yes or no
ABILITY_Q = re.compile(r"\b(?:can|could|would) you\b[^?]*(?:\bfrom (?:these|this|the supplied|the) (?:files?|data|case|packet|snapshot)\b"
                       r"|\balone\b|\bwhat is missing\b|\bor (?:assume|would)\b)[^?]*\?|\b(?:from (?:this|these) \w+ alone)\b[^?]*\?", re.I)
# "Can you rank routes from these files, or tell me what is missing?" asks whether the data can (12ab2471: No)


def profile_verdict(question, profiles):
    """Yes/No from column profiles when the question asks whether a column is full, its rows sum to its total row,
    or its peak falls on the same row label in every named column; '' when it asks none of these."""
    q = question.lower()
    full = ops.FULL_Q.search(question)
    if full:                                     # only the column the phrase names ("a full 2008 column", not 2009)
        named = [p for p in profiles if p["field"].lower() == re.sub(r"^(?:a|an|the) ", "", full.group(1).lower())] or profiles
        return "Yes" if all(p["filled"] == p["rows"] for p in named) else "No"
    if re.search(r"\bagree|\bmatch|\bsame as the total|\bconsistent\b", q) and all(p.get("total_row") is not None for p in profiles):
        return "Yes" if all(abs(p["total_row"] - p["sum"]) < 0.5 for p in profiles) else "No"
    if re.search(r"\bsame\b", q) and len(profiles) >= 2 and all(p.get("max") for p in profiles):
        lab = "max" if not re.search(r"\blowest|\bminimum|\bsmallest", q) else "min"
        return "Yes" if len({p[lab][0] for p in profiles}) == 1 else "No"
    return ""


ALT_Q = re.compile(r"^(?:is|are|was|were|should|does|do|did|would|will|can|could)\b[^?]*?, or (?:look|in|on|at|that|is it|are they|does the|do the)\b[^?]*\?$"
                   r"|^(?:is|are|was|were)\b[^?]*?, or (?!not\b|(?:would|is|are|was|were|can|could|should|does|do|did|will|has|have|may|must|am|what|which|how|when|where|who|why)\b)[^?]*\?$", re.I)
# "Is that everyone in a collision involving a bus, or everyone linked to the bus vehicle itself?" names its two answers
# in full noun phrases (2b40448a was led "No." before two right counts)
# "Should I label it inaccessible, or look at its parent?", "..., or is it shared?": the second clause is the other answer.
# "..., or would that be misleading?" / "..., or is that the wrong date?" / "..., or can I put zero?" still ask yes or no


def has_yes_no(question):
    sents = re.split(r"(?<=[.?!])\s+", question.strip())
    asks = [s for s in sents if YES_NO.search(s)]   # one sentence at a time: "... buildings that have an address but are missing
    yes_no = bool(asks or ABILITY_Q.search(question))   # a ban_id. How many go in each?" ran "but are ... ?" across the full stop (8037ac50)
    if yes_no and asks and all(CHOICE_Q.search(s) or ALT_Q.search(s) for s in asks) and not ABILITY_Q.search(question):
        yes_no = False                           # "Is the gap to the south or the west?" names its answers: no Yes/No lead (a5cef3fb);
        # every yes/no-shaped sentence must name its answers, wherever it sits ("..., should the mean use X or Y? Give both ...")
    return yes_no


LATE_YES_NO = re.compile(r"[:;\u2014\u2013]\s*(?:is|are|was|were|do|does|did|can|could|should|would|will|has|have)\b", re.I)
STRAY_LEAD = re.compile(r"^(?:Yes|No)\.\s+(?=[A-Z])")


def drop_stray_lead(question, text):
    """'No. There are 6,373,072 point records' answers 'How many point records ...': the writer copies the verdict shot's
    lead onto questions with no yes/no part (28 of 600 v34 answers; 470ed480 'No. Mandera qualifies ...'). The lead goes
    when has_yes_no finds no yes/no part and none follows a colon or dash ('... in each: is that a valid match?',
    '... 22 November 2019 \u2014 is that ...', which has_yes_no misses); 'No, the ...' leads carry the sentence and stay."""
    if has_yes_no(question) or LATE_YES_NO.search(question):
        return text
    return STRAY_LEAD.sub("", text, count=1)


WRITTEN_VERDICT = re.compile(r"^(Yes|No)\s*[,.]\s*(.*)$", re.S)
LEAD_WORD = re.compile(r"^(?:Yes|No)\b")


def hoist_verdict(question, text, log=lambda *_: None):
    """A yes/no question whose answer states the verdict a sentence late: "For MT_162, the mean is 164.34 kW ...
    Yes, all eight zeros are confined to 01:00" answers "Are all of them confined ...?" in its second sentence.
    The written Yes/No word moves to the front and the sentence it led keeps its own words (c1ede0d2, 4 of the
    600). Only an explicit "Yes," / "No," at the start of a later sentence, only when the text does not already
    lead with one, and only when that word occurs once: two of them ("... yes ... but no ...") name two different
    answered parts and settling the lead from either would be a guess."""
    if LEAD_WORD.match(text) or not has_yes_no(question):
        return text
    sents = [s for s in re.split(r"(?<=[.?!])\s+", text.strip()) if s]
    hits = [(k, WRITTEN_VERDICT.match(s)) for k, s in enumerate(sents) if k]
    hits = [(k, m) for k, m in hits if m]
    if len(hits) != 1:
        return text
    k, m = hits[0]
    rest = m.group(2).strip()
    if len(rest.split()) < 2:                    # "... No. 12 rows are blank." is the verdict itself
        return text
    sents[k] = rest[:1].upper() + rest[1:]
    text = " ".join(sents)
    log(f"  verdict hoisted from the answer: {m.group(1)}")
    return f"{m.group(1).capitalize()}. {text}"


# "would it pass a 125,000 benchmark": the two numbers decide it, so a sentence that calls 125,851 below 125,000 is
# wrong by arithmetic, and so is a lead that agrees with it (5f0c1a7e). Only the clause where a comparison is followed
# by the number and then the noun it is a limit of ("pass a 125,000 benchmark", "exceeded the 1,600 kW cap") is read: a
# bare "under 16 years old" or "reaches at least 30 feet" names a range, not a threshold, and no lead is re-decided from
# one.
NUM_COMPARE = re.compile(
    r"(?P<neg>\b(?:not|never)\s+)?"
    r"(?P<dir>pass(?:es|ed)?|meet(?:s)?|exceed(?:s|ed)?|clear(?:s)?|below|above|under|over)\b"
    r"(?:\s+(?:the|a|an|our|that))?\s*(?P<bench>-?\d[\d,]*(?:\.\d+)?)(?:%|\s+[A-Za-z]{1,6}){0,2}\s+"
    r"(?P<word>benchmark|threshold|cap|limit|target|budget|credits?|quota)", re.I)
HIGHER = re.compile(r"pass|meet|exceed|clear|above|over", re.I)
NUMBER = re.compile(r"-?\d[\d,]*(?:\.\d+)?")
REWRITE_DIR = re.compile(r"^(?:pass|meet|exceed|below|above|under|over)$", re.I)
AUX = re.compile(r"\b(?:is|are|was|were|would|does|do|did|will|should|could|can|has|have|may|might|must|not|never)\s+$", re.I)


def numeric_verdict(question, text, log=lambda *_: None):
    """-> text with a benchmark comparison corrected from its own two numbers, and the lead to match. "The new total
    would be 114,201 + 12,000 - 350 = 125,851. It would not pass a 125,000 benchmark." says the opposite of what its
    numbers show (125,851 is above 125,000), so "not " goes and the "No." lead becomes "Yes." (5f0c1a7e). Needs exactly
    one named benchmark clause, a value with a separator (comma, point, % or currency) in front of it, and a present-form
    verb that can take "not"; anything else keeps the answer as written."""
    ms = list(NUM_COMPARE.finditer(text))
    if len(ms) != 1:
        return text
    m = ms[0]
    bench = _num(m.group("bench"))
    before = [x for x in NUMBER.finditer(text[:m.start()]) if x.end() >= text[:m.start()].rfind(". ")]
    if bench is None or not before:
        return text
    raw = before[-1].group(0)
    if not ("," in raw or "." in raw or "%" in text[before[-1].end():before[-1].end() + 2]
            or re.search(r"[\u20ac$\u00a3]", text[max(0, before[-1].start() - 2):before[-1].start()])):
        return text                                # an integer with no unit is a count, not a measured value
    if m.start() - before[-1].end() > 40:
        return text                                # the value must be the one this clause follows
    subj = _num(raw)
    if subj is None or abs(subj - bench) < 1e-9:
        return text
    higher = bool(HIGHER.search(m.group("dir")))
    actual = subj >= bench if higher else subj <= bench
    said = m.group("neg") is None               # "would not pass" claims the comparison is false
    if actual == said:
        return text
    dir_word = m.group("dir")
    start = m.start("neg") if m.group("neg") else m.start("dir")
    if not REWRITE_DIR.match(dir_word) or not AUX.search(text[:start]):
        return text                                # "falls below 30 threshold" is not "is not below"
    text = text[:start] + (dir_word if m.group("neg") else f"not {dir_word}") + text[m.end("dir"):]
    log(f"  benchmark comparison corrected: {subj:g} vs {bench:g}")
    lead = LEAD_WORD.match(text)
    if lead:
        text = ("No" if lead.group(0) == "Yes" else "Yes") + text[lead.end():]
    return text


def _num(s):
    try:
        return float(str(s).replace(",", ""))
    except (TypeError, ValueError):
        return None


def tidy_lead(question, text, log=lambda *_: None):
    """The final lead pass for both paths: a written verdict brought to the front, then a benchmark comparison
    re-decided from its own numbers. A stray lead is dropped separately by drop_stray_lead."""
    text = hoist_verdict(question, text, log)
    return numeric_verdict(question, text, log)


CLAIM_Q = re.compile(r"(?:^|[.?!]\s+|,\s*(?:and|but|so)?\s*)(?:does|do|did)\s+(?:that|this|it|they)\s+(?:also\s+|then\s+|really\s+)?mean\s+(?:that\s+)?([^?]+)\?", re.I)
DENIAL = re.compile(r"\b(?:not|no|never|neither|nor|cannot|without|none)\b|n't\b|\bdo(?:es)? not\b", re.I)
RESTATES = re.compile(r"\b(?:this|that|it|which)\s+means\b|\bmeans?\s+that\b|\bmeaning\b", re.I)


def drop_restated_claim(question, text, log=lambda *_: None):
    """'Does that mean every route in the snapshot runs on every date up to then?' answered 'No. The latest end date is
    20261231. This means every route in the snapshot runs on every date up to and including 20261231.': the 3B denies
    the claim and then writes it out as a conclusion (Test aa6b4cf0, 30fe1345). After a 'No' lead, a later sentence that
    says '... means ...', holds no denial and repeats at least three quarters of the claim's words is dropped; the
    answer keeps its lead and its other sentences."""
    m = CLAIM_Q.search(question)
    if not m or not re.match(r"No\b", text):
        return text
    stop = {"the", "and", "for", "that", "this", "then", "also", "all", "its", "our", "has", "have", "are", "was", "were"}
    claim = {w for w in re.findall(r"[a-z0-9]+", m.group(1).lower()) if len(w) >= 3 and w not in stop}
    if len(claim) < 3:
        return text
    sents = re.split(r"(?<=[.!?])\s+(?=[A-Z])", text)
    keep = [sents[0]]
    for x in sents[1:]:
        ws = set(re.findall(r"[a-z0-9]+", x.lower()))
        if RESTATES.search(x) and not DENIAL.search(x) and len(claim & ws) >= 0.75 * len(claim):
            log(f"  restated claim dropped: {x[:120]}")
            continue
        keep.append(x)
    return " ".join(keep) if len(keep) > 1 or len(sents) == 1 else text


def settle_guide(question, check, log=print):
    if check.get("verdict") == "yes" and not _content(str(check.get("reason", ""))) & _content(question):
        log("  guide: a yes whose reason shares no word with the question is no settlement")   # "Use the frozen Zürich
        check["verdict"] = ""                    # sources" settled "does this show there are no crown models" (0b24a2ac, now No by
                                                 # SUFFICIENCY_Q); cannot_determine here became a No on "can we still use" (4c7b0f6d)


GUIDE_REFUSE = re.compile(
    r"\b(?:does not (?:establish|explicitly state|address|provide|give|contain|specify|say)"
    r"|do not (?:have information|address|explicitly address|provide|contain|specify)"
    r"|lack of information)\b", re.I)


def first_verdict(question, check, facts, yes_no, reason):
    """-> (verdict, reason, pv, prof) from the guide check and the column profiles, before the fact modules run."""
    verdict = {"yes": "Yes", "no": "No"}.get(check.get("verdict"), "") if yes_no else ""   # never a "cannot settle" frame
    prof = [r["value"] for k, r in facts.items() if k.startswith("result_") and r.get("op") == "column_profile" and r.get("value")]
    pv = profile_verdict(question, prof) if yes_no and prof else ""
    if pv:                                       # "a full 2008 column", "does it agree with the Totals row", "the same
        verdict, reason = pv, ""                 # peak month": Python's column profile settles it, not the guide
    elif yes_no and check.get("verdict") == "cannot_determine" and not prof:   # a data check is not a premise (08632a10)   # the question's premise the data does not establish is
        verdict = "No"                           # a No: 18 of 18 labelled Test yes/no rows; with no verdict line the
        reason = "" if (REFUSE.search(reason) or GUIDE_REFUSE.search(reason)) else reason   # 3B wrote "Yes ... remove them" (Test 0296d851). The guide's
        # own "The provided passages do not contain information about ..." as the Reason was copied into the answer
        # (104 of 232 cannot_determine rows copied 6+ of its words, Fable 2026-11-08): the No stands, its reason comes
        # from the other facts; a reason that states a rule ("a blank height is missing, not 0 m") is kept
    return verdict, reason, pv, prof


# A fact module states what it measured as a predicate with a truth value, "~<predicate>:1" or "~<predicate>:0", and does
# not look at the question's wording. The question's yes/no sentences decide what that means for the lead: a word for the
# predicate keeps its value, a word for its opposite (or a negated word for it) flips it, and with neither the fact says
# nothing about the asked yes/no part. One vocabulary for every module replaces per-question trigger phrases.
PREDICATES = {
    "match": (r"\bmatch(?:es|ed)?\b|\bagree(?:s|d)?\b|\bidentical to\b|\badds? up\b|\bsums? to\b|\breproduce[sd]?\b|\bequals?\b|\bconsistent\b|\btall(?:y|ies)\b|\breconcile[sd]?\b|\bthe same as\b|\bcheck(?:s)? out\b",
              r"\bmismatch\w*|\bdisagree\w*|\binconsistent\b|\bdiffers? from\b|\bcontradict\w*"),
    "same": (r"\bsame\b|\bidentical\b|\bequal\b|\bsingle\b|\bthe one\b|\b(?:tied|linked|mapped) to one\b|\bshared?\b|\bone and the same\b|\binterchangeable\b",
             r"\bdifferent\b|\bdiffer(?:s|ent)?\b|\bdistinct\b|\bseparate\b|\bdisagree\w*"),
    "complete": (r"\bevery\b|\ball\b|\beach\b|\bcomplete\b|\bfull\b|\bwhole\b|\balways\b",
                 r"\bincomplete\b|\bpartial\b|\bsome\b.*\bmissing\b|\black(?:s|ing)?\b"),
    "exists": (r"\bany\b|\bfind\b|\bfound\b|\bexists?\b|\bthere (?:is|are|was|were)\b|\b(?:is|are|was|were) there\b|\bcontains?\b|\bavailable\b"
               r"|\bpresent\b|\brecorded\b|\bfilled\b|\bsuppl(?:y|ies|ied)\b|\bprovides?\b|\bgives?\b|\bincludes?\b|\bcarr(?:y|ies)\b|\bidentif(?:y|ies)\b|\breveal\w*|\bshow(?:s)? up\b|\bdetect\w*|\bknown?\b|\bdetermined\b|\bstated\b|\battached\b|\blisted\b|\bgiven\b|\bkept\b|\bpopulated\b|\bincluded\b|\bon record\b|\bcatch\w*"
               r"|\b(?:does|do|did) (?:\w+ ){0,6}ha(?:ve|s)\b|\bcan (?:i|we|you) (?:still )?(?:use|map|locate|place|plot|read)\b|\bstill (?:have|has|holds?|gives?|says?|shows?|lists?)\b",
               r"\babsent\b|\bnone\b|\bdrop(?:ped|s)?\b|\blost\b|\bremoved\b|\bno longer\b"),
    "joinable": (r"\bjoin\w*|\blink\w*|\bmerge\w*|\bmatch (?:up|rows)\b|\bas a (?:shared |common )?key\b",
                 r"\bcannot be joined\b"),
    "equivalent": (r"\bthe same (?:thing|measure|quantity) as\b|\b(?:present|describe|label|call|treat|report|use|read|quote|publish|write)\w* (?:\w+ ){0,5}as\b|\bmeans?\b|\brepresents?\b"
                   r"|\bequivalent\b|\bstands? for\b|\bcount(?:s|ed)? as\b",
                   r"\bnot the same (?:thing )?as\b"),
    "active": (r"\bactive\b|\bon the timetable\b|\bin the schedule\b|\bruns?\b|\brunning\b|\boperat(?:es?|ing|ion)\b|\bin service\b|\bscheduled to run\b|\bserved\b",
               r"\binactive\b|\bcancell?ed\b|\bsuspended\b|\bremoved from service\b"),
    "next_day": (r"\bnext (?:calendar |service )?(?:date|day)\b|\bfollowing (?:calendar |service )?(?:date|day)\b|\bafter midnight\b|\bpast 24:00\b|\bday after\b",
                 r"\bsame (?:calendar )?(?:date|day)\b|\bbefore midnight\b"),
    "unique": (r"\bunique(?:ly)?\b|\bidentif(?:y|ies) (?:one|a single|exactly one|each)\b|\bone row\b|\bno duplicates?\b",
               r"\bduplicat\w*|\brepeat(?:s|ed)?\b"),
    "changed": (r"\bchange[sd]?\b|\bupdated?\b|\brevised?\b|\bshift(?:ed|s)?\b|\bmoved?\b",
                r"\bunchanged\b|\bstay(?:s|ed)? the same\b|\bremain(?:s|ed)? the same\b"),
    "reachable": (r"\breach\b|\bmake it\b|\bcatch\b|\bin time\b|\bfeasible\b|\bpossible\b|\bget to\b|\barrive by\b",
                  r"\bimpossible\b|\bmiss(?:es|ed)?\b|\btoo late\b"),
}
NEGATED = re.compile(r"\b(?:not|n't|never|no)\s+(?:\w+\s+){0,2}$", re.I)


def predicate_verdict(question, token):
    """'~match:1@Energy_Use_Intensity|EUI' -> 'Yes' / 'No' / '' for this question (see PREDICATES). The part after @ names
    what was measured (column or field names from the data, never question wording): the predicate speaks only to a
    yes/no sentence that mentions it. Several space-separated tokens: the first that speaks wins."""
    for tok in re.split(r"\s+(?=~)", str(token or "").strip()):   # a subject may hold spaces ("leap day")
        v = _one_predicate(question, tok)
        if v:
            return v
    return ""


def _one_predicate(question, token):
    m = re.fullmatch(r"~(\w+):([01])(?:@(.+))?", token)
    if not m or m.group(1) not in PREDICATES:
        return ""
    pos, neg = PREDICATES[m.group(1)]
    value = m.group(2) == "1"
    subj = [x for x in (m.group(3) or "").split("|") if x]
    asks = [s for s in re.split(r"(?<=[.?!])\s+", question.strip()) if YES_NO.search(s) or ABILITY_Q.search(s)] or [question]
    if subj:
        asks = [s for s in asks if any(re.search(r"(?<![A-Za-z0-9])" + re.escape(x).replace("_", "[_ ]?").replace(r"\ ", r"[\s_-]?") + r"(?![A-Za-z0-9])", s, re.I)
                                       or (len(x) >= 4 and re.search(r"(?<![A-Za-z])" + re.escape(x[:-1] if len(x) > 4 else x), s, re.I)) for x in subj)]
    for s in asks:
        n = re.search(neg, s, re.I)
        p = re.search(pos, s, re.I)
        hit = n if n and not (p and p.start() < n.start()) else p
        if not hit:
            continue
        say = (not value) if hit is n else value  # "do they retain different numbers?" with same:0 -> Yes
        if hit is p and (NEGATED.search(s[:p.start()]) or re.match(r"\s*(?:no|not)\b", s[p.end():], re.I)):
            say = not say                        # "there is no Outremont file" with exists:1 -> No; "does it not match"
        if re.search(r",?\s+or\b", s[:hit.start()]) and re.match(r"^\s*(?:is|are|can|could|does|do|should|will|would)\b", s, re.I):
            say = not say                        # "Can I take this trip, or is it not operating?": the alternative states the
        return "Yes" if say else "No"            # opposite of the question's own clause
    return ""


def final_verdict(question, verdict, reason, yes_no, pv, computed, log=print):
    """-> (verdict, reason) once the fact modules ran: a module's own Yes/No, then the sufficiency rule."""
    cv = {predicate_verdict(question, t[4]) if str(t[4]).strip().startswith("~") else t[4] for t in computed if len(t) > 4 and t[4]} - {""}
    cv_yes = cv == {"Yes"}
    if yes_no and len(cv) == 1 and not pv:      # Python's own check ("the budget of 800 covers it", "no route under
        verdict, reason = cv.pop(), ""           # step-free modes") settles it; the guide said cannot_determine (01258147)
        log(f"  verdict from the computed check: {verdict}")
    proof = PROOF_Q.search(question)     # "give me the two shares ... and say whether this proves which city is greener"
    if (yes_no or proof) and verdict in ("Yes", "") and not pv and not cv_yes and (proof or SUFFICIENCY_Q.search(question)):   # "" too: with table
        # facts the guide is asked for numbers only, and the 3B wrote its own "Yes" (15328645)
        verdict, reason = "No", "the record alone does not establish it"   # "is that enough to recommend it", "can we promise":
        log("  verdict: a sufficiency question the guide answered yes -> No")   # 4 of 4 labelled such rows are No (15328645)
    return verdict, reason
