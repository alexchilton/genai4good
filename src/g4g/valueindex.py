"""Value index over a pack: where does a number or a name occur? (premise tracer + entity linking, no LLM)

Numbers match when the quoted string, at its own precision, equals a stored value, its displayed form, or the value
x100 (percent) / /100. Strings match case- and space-insensitively, whole value first, then containment.
Locators follow the Train evidence style: `file, sheet S, cell A1` / `file, line N, column C` / `file, feature K`.
"""
from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass, replace

NUM = re.compile(r"(?<![\w.])[-+]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?(?![\w])")


def parse_num(s: str) -> tuple[float, int] | None:
    """'1,964.06' -> (1964.06, 2). Returns value and its number of decimals."""
    s = s.strip().replace("−", "-").replace(" ", "")
    m = re.fullmatch(r"[-+]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.(\d+))?%?", s)
    if not m:
        return None
    return float(s.rstrip("%").replace(",", "")), len(m.group(1) or "")


def norm_text(s: str) -> str:
    return re.sub(r"\s+", " ", str(s)).strip().casefold()


@dataclass(frozen=True)
class Hit:
    source_id: str
    locator: str      # human/evidence form
    context: str      # labels around the value (row label / column header / field name)
    value: str        # the stored value as text
    how: str          # exact | display | rounded | percent | contains


class ValueIndex:
    def __init__(self):
        self.nums: dict[float, list[tuple[float, Hit]]] = defaultdict(list)   # key = rounded to 0 dp
        self.texts: dict[str, list[Hit]] = defaultdict(list)

    # ------------------------------------------------------------ building
    def _add_num(self, v: float, hit: Hit):
        self.nums[round(v)].append((v, hit))
        if abs(v) <= 1.5:   # fraction that may be quoted as a percent
            self.nums[round(v * 100)].append((v * 100, replace(hit, how="percent")))

    def add_value(self, raw, display: str, hit: Hit):
        if isinstance(raw, (int, float)) and not isinstance(raw, bool):
            self._add_num(float(raw), hit)
        else:
            p = parse_num(display) if display else None
            if p:
                self._add_num(p[0], hit)
            if display and len(display) <= 200:
                self.texts[norm_text(display)].append(hit)

    def add_workbook(self, source_id: str, fname: str, wb, labels=None):
        """labels(sheet, row, col) -> context string (row label | column header); optional."""
        for c in wb.cells:
            ctx = labels(c.sheet, c.row, c.col) if labels else ""
            hit = Hit(source_id, f"{fname}, sheet {c.sheet}, cell {c.a1}", ctx, c.display or str(c.value), "exact")
            self.add_value(c.value, c.display, hit)

    def add_frame(self, source_id: str, fname: str, df, row_word: str = "line", max_distinct: int = 200_000):
        """Index a table of text values (CSV / attribute table). Columns with too many distinct values are skipped
        for text but still indexed for numbers."""
        for col in df.columns:
            s = df[col]
            many = s.nunique() > max_distinct
            for idx, val in s.items():
                if val == "" or val is None:
                    continue
                hit = Hit(source_id, f"{fname}, {row_word} {idx}, column {col}", str(col), str(val), "exact")
                p = parse_num(str(val))
                if p:
                    self._add_num(p[0], hit)
                elif not many and len(str(val)) <= 200:
                    self.texts[norm_text(val)].append(hit)

    # ------------------------------------------------------------ queries
    def find_number(self, quoted: str, limit: int = 20, percent: bool = False, question: str = "") -> list[Hit]:
        """percent=True only when the question writes the number with '%' (then fractions x100 may match).
        question: used to rank hits by overlap of its words with each hit's labels."""
        p = parse_num(quoted)
        if p is None:
            return []
        q, d = p
        tol = 0.5 * 10 ** (-d) + 1e-9
        out = []
        for k in (round(q) - 1, round(q), round(q) + 1):
            for v, h in self.nums.get(k, []):
                if h.how == "percent" and not percent:
                    continue
                if abs(v - q) < 1e-9:
                    out.append(replace(h, how="exact" if h.how != "percent" else "percent"))
                elif abs(v - q) <= tol:
                    out.append(replace(h, how="rounded" if h.how != "percent" else "percent~"))
        qw = set(re.findall(r"\w{3,}", question.casefold()))

        def overlap(h):
            return len(qw & set(re.findall(r"\w{3,}", (h.context + " " + h.locator).casefold())))
        out.sort(key=lambda h: (-overlap(h), h.how != "exact", h.how.startswith("percent"), h.locator))
        return out[:limit]

    def find_text(self, s: str, limit: int = 20) -> list[Hit]:
        k = norm_text(s)
        out = list(self.texts.get(k, []))
        if len(out) < limit and len(k) >= 4:
            for key, hits in self.texts.items():
                if k in key and key != k:
                    out += [replace(h, how="contains") for h in hits[:3]]
                    if len(out) >= limit:
                        break
        return out[:limit]


def quoted_numbers(question: str) -> list[str]:
    """All numbers written in a question."""
    return [m.group(0) for m in NUM.finditer(question)]


def premise_numbers(question: str) -> list[tuple[str, bool]]:
    """Numbers worth tracing: has decimals, or >= 3 significant digits, and is not a bare year.
    Returns (number, written_as_percent)."""
    out = []
    for m in NUM.finditer(question):
        s = m.group(0)
        digits = re.sub(r"\D", "", s)
        if re.fullmatch(r"(19|20)\d\d", s):
            continue
        if "." in s or len(digits.lstrip("0")) >= 3:
            out.append((s, question[m.end():m.end() + 1] == "%"))
    return out


def workbook_labels(wb):
    """labels(sheet,row,col) from detected blocks (row label | column header | block title); records fallback."""
    from .tablecards import detect_blocks, records
    lab = {}
    for sh in wb.sheets:
        bl = detect_blocks(wb, sh)
        for b in bl:
            inv_c = {c: n for n, c in b.columns.items()}
            for rl, r in b.rows.items():
                for c, cn in inv_c.items():
                    lab[(sh, r, c)] = f"{b.title} | {rl} | {cn}"
        if not bl:
            df = records(wb, sh)
            if df is not None:
                letters = df.attrs["col_letters"]
                for r in df.index:
                    for n, L in letters.items():
                        col = 0
                        for ch in L:
                            col = col * 26 + ord(ch) - 64
                        lab[(sh, r, col)] = f"{sh} | {n}"
    return lambda sheet, row, col: lab.get((sheet, row, col), sheet)
