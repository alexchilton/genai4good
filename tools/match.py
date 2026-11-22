"""found2(expected, text): src/run_answers.py's found() plus format-tolerant forms, applied the same way to every file.
Added forms (each a wording difference, not a different answer):
  - a date label in any of YYYY-MM-DD, YYYY/MM/DD, YYYYMMDD, DD/MM/YYYY also matches '3 April 2025', 'April 3, 2025',
    '3 Apr 2025', '2025-04-03', '03/04/2025' in the answer
  - a whole number 0-20 also matches its English word ('six')
  - a string label also matches with '.', '-' and '_' removed on both sides ('CA.4' ~ 'CA4')
  - a number label also matches a figure written with an ASCII minus ('-21.74' ~ 21.74), as the typographic minus already does
"""
import datetime as _dt, re
from pathlib import Path
_src = (Path(__file__).resolve().parents[1] / "src/run_answers.py").read_text()
exec("import re\n" + _src[_src.index("def found("):_src.index("m = catalog.manifest()")])
WORDS = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty".split()


def _date(s):
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%Y%m%d", "%d/%m/%Y"):
        try: return _dt.datetime.strptime(s, fmt).date()
        except ValueError: pass
    return None


def _dates_in(text):
    out = set()
    for m in re.finditer(r"\b(\d{4})[-/](\d{1,2})[-/](\d{1,2})\b", text):
        try: out.add(_dt.date(int(m[1]), int(m[2]), int(m[3])))
        except ValueError: pass
    for m in re.finditer(r"\b(\d{1,2})/(\d{1,2})/(\d{4})\b", text):
        try: out.add(_dt.date(int(m[3]), int(m[2]), int(m[1])))
        except ValueError: pass
    for m in re.finditer(r"\b(\d{8})\b", text):
        try: out.add(_dt.datetime.strptime(m[1], "%Y%m%d").date())
        except ValueError: pass
    mon = r"(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.?"
    for m in re.finditer(r"\b(\d{1,2})(?:st|nd|rd|th)?\s+" + mon + r",?\s+(\d{4})\b", text, re.I):
        out.add(_dt.datetime.strptime(f"{m[1]} {m[2][:3].title()} {m[3]}", "%d %b %Y").date())
    for m in re.finditer(r"\b" + mon + r"\s+(\d{1,2})(?:st|nd|rd|th)?,?\s+(\d{4})\b", text, re.I):
        out.add(_dt.datetime.strptime(f"{m[2]} {m[1][:3].title()} {m[3]}", "%d %b %Y").date())
    return out


def _squash(s): return re.sub(r"[._-]+", "", s.lower())


def found2(expected, text):
    if found(expected, text): return True
    if isinstance(expected, str):
        d = _date(expected)
        if d and d in _dates_in(text): return True
        sq = _squash(expected)
        return len(sq) >= 3 and re.search(r"(?<![a-z0-9])" + re.escape(sq) + r"(?![a-z0-9])", _squash(text)) is not None
    if isinstance(expected, (int, float)) and found(expected, re.sub(r"-(?=\d)", " ", text)): return True
    if isinstance(expected, int) and 0 <= expected <= 20:
        return re.search(r"\b" + WORDS[expected] + r"\b", text, re.I) is not None
    return False
