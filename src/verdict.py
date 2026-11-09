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


ALT_Q = re.compile(r"^(?:is|are|was|were|should|does|do|did|would|will|can|could)\b[^?]*?, or (?:look|in|on|at|that|is it|are they|does the|do the)\b[^?]*\?$", re.I)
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


def settle_guide(question, check, log=print):
    if check.get("verdict") == "yes" and not _content(str(check.get("reason", ""))) & _content(question):
        log("  guide: a yes whose reason shares no word with the question is no settlement")   # "Use the frozen Zürich
        check["verdict"] = ""                    # sources" settled "does this show there are no crown models" (0b24a2ac, now No by
                                                 # SUFFICIENCY_Q); cannot_determine here became a No on "can we still use" (4c7b0f6d)


def first_verdict(question, check, facts, yes_no, reason):
    """-> (verdict, reason, pv, prof) from the guide check and the column profiles, before the fact modules run."""
    verdict = {"yes": "Yes", "no": "No"}.get(check.get("verdict"), "") if yes_no else ""   # never a "cannot settle" frame
    prof = [r["value"] for k, r in facts.items() if k.startswith("result_") and r.get("op") == "column_profile" and r.get("value")]
    pv = profile_verdict(question, prof) if yes_no and prof else ""
    if pv:                                       # "a full 2008 column", "does it agree with the Totals row", "the same
        verdict, reason = pv, ""                 # peak month": Python's column profile settles it, not the guide
    elif yes_no and check.get("verdict") == "cannot_determine" and not prof:   # a data check is not a premise (08632a10)   # the question's premise the data does not establish is
        verdict = "No"                           # a No: 18 of 18 labelled Test yes/no rows; with no verdict line the
        reason = "" if REFUSE.search(reason) else reason   # 3B wrote "Yes ... remove them" (Test 0296d851). The guide's
        # own "The provided passages do not contain information about ..." as the Reason was copied into the answer
        # (104 of 232 cannot_determine rows copied 6+ of its words, Fable 2026-11-08): the No stands, its reason comes
        # from the other facts; a reason that states a rule ("a blank height is missing, not 0 m") is kept
    return verdict, reason, pv, prof


def final_verdict(question, verdict, reason, yes_no, pv, computed, log=print):
    """-> (verdict, reason) once the fact modules ran: a module's own Yes/No, then the sufficiency rule."""
    cv = {t[4] for t in computed if len(t) > 4 and t[4]}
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
