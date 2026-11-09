"""Detect labelled blocks in a sheet and address values by labels instead of A1 references.

A block = a header row (labels across) + the data rows under it (label in the first non-empty column) until a blank row
or the next header row. The model names (sheet, block, row label, column label); code returns the cell and its address.
Generic: no knowledge of any particular workbook.
"""
from __future__ import annotations

import difflib
import re
from dataclasses import dataclass, field

from .tables import Cell, Workbook, col_letter

YEARISH = re.compile(r"^(19|20)\d\d([/-]\d{2,4})?$")


def _is_num(c: Cell) -> bool:
    return c.vtype in ("float", "percentage", "currency") and not YEARISH.match(c.display.strip())


def _is_label(c: Cell) -> bool:
    return c.vtype == "string" or bool(YEARISH.match(c.display.strip()))


@dataclass
class Block:
    sheet: str
    title: str
    header_row: int
    label_col: int
    columns: dict[str, int] = field(default_factory=dict)   # column label -> col index
    rows: dict[str, int] = field(default_factory=dict)       # row label -> row index (first occurrence)
    dup_rows: list[str] = field(default_factory=list)
    last_row: int = 0

    def card(self, max_items: int = 40) -> str:
        cols = list(self.columns)
        rows = list(self.rows)

        def short(xs):
            return xs if len(xs) <= max_items else xs[:max_items // 2] + ["..."] + xs[-max_items // 2:]
        return (f"block '{self.title}' (sheet {self.sheet}, header row {self.header_row}, rows "
                f"{self.header_row + 1}-{self.last_row})\n  columns: {short(cols)}\n  rows: {short(rows)}")


def detect_blocks(wb: Workbook, sheet: str) -> list[Block]:
    g = wb.grid(sheet)
    if not g:
        return []
    maxr = max(r for r, _ in g)
    maxc = max(c for _, c in g)

    def row_cells(r):
        return [g[(r, c)] for c in range(1, maxc + 1) if (r, c) in g]

    def is_header(r):
        cells = row_cells(r)
        if len(cells) < 3:
            return False
        right = [c for c in cells if c.col > cells[0].col]
        lab = sum(_is_label(c) for c in right)
        nxt = row_cells(r + 1)
        return lab >= max(2, 0.8 * len(right)) and sum(_is_num(c) for c in nxt) >= 2

    blocks: list[Block] = []
    r = 1
    while r <= maxr:
        if not is_header(r):
            r += 1
            continue
        cells = row_cells(r)
        lc = cells[0].col
        title = cells[0].display.strip() if _is_label(cells[0]) else ""
        if not title:  # nearest text above the header
            for rr in range(r - 1, max(0, r - 4), -1):
                if (rr, lc) in g and g[(rr, lc)].vtype == "string":
                    title = g[(rr, lc)].display.strip()[:80]
                    break
        b = Block(sheet, title or f"block@{r}", r, lc)
        for c in cells:
            if c.col > lc:
                b.columns.setdefault(c.display.strip(), c.col)
        rr = r + 1
        while rr <= maxr and not is_header(rr):
            rc = row_cells(rr)
            if not rc:
                break
            lab = g.get((rr, lc))
            key = lab.display.strip() if lab else f"row {rr}"
            if key in b.rows:
                b.dup_rows.append(key)
            else:
                b.rows[key] = rr
            rr += 1
        b.last_row = rr - 1
        blocks.append(b)
        r = rr
    # disambiguate repeated titles (e.g. two 'Helsinki' blocks)
    seen: dict[str, int] = {}
    for b in blocks:
        seen[b.title] = seen.get(b.title, 0) + 1
        if seen[b.title] > 1 or sum(x.title == b.title for x in blocks) > 1:
            b.title = f"{b.title} #{seen[b.title]}"
    return blocks


def records(wb: Workbook, sheet: str, scan: int = 25):
    """Record view of a sheet: detected header row -> DataFrame of display strings plus a numeric twin.
    df.attrs: sheet, header_row, col_letters (column name -> letter). Index = sheet row number (for evidence).
    Header = the row (within the first `scan` rows) with the most text cells whose next 3 rows fill >= half its columns."""
    import pandas as pd
    g = wb.grid(sheet)
    if not g:
        return None
    maxr = max(r for r, _ in g)
    cands = []
    for r in range(1, min(scan, maxr) + 1):
        hdr = {c: g[(r, c)].display.strip() for (rr, c) in g if rr == r and g[(r, c)].display.strip()}
        if len(hdr) < 2:
            continue
        text = sum(g[(r, c)].vtype == "string" for c in hdr)
        below = [sum((r + k, c) in g for c in hdr) for k in (1, 2, 3)]
        if text >= 0.6 * len(hdr) and min(below) >= max(1, len(hdr) // 2):
            cands.append((text + sum(below) / 3, r, hdr))
    if not cands:
        return None
    top = max(s for s, _, _ in cands)
    _, r0, hdr = min((c for c in cands if c[0] >= 0.85 * top), key=lambda c: c[1])  # earliest near-best row
    cols = sorted(hdr)
    names, seen = [], {}
    for c in cols:
        n = hdr[c] or col_letter(c)
        seen[n] = seen.get(n, 0) + 1
        names.append(n if seen[n] == 1 else f"{n} ({col_letter(c)})")
    data, idx = [], []
    for r in range(r0 + 1, maxr + 1):
        vals = [g[(r, c)].display if (r, c) in g else "" for c in cols]
        if not any(vals):
            if idx and r - idx[-1] > 1:   # second blank row ends the table
                break
            continue
        data.append(vals)
        idx.append(r)
    df = pd.DataFrame(data, columns=names, index=idx)
    df.index.name = "sheet_row"
    df.attrs.update(sheet=sheet, header_row=r0, col_letters={n: col_letter(c) for n, c in zip(names, cols)})
    return df


class LabelError(ValueError):
    pass


def _match(name: str, options: list[str], what: str) -> str:
    if name in options:
        return name
    norm = {o.lower().strip(): o for o in options}
    if name.lower().strip() in norm:
        return norm[name.lower().strip()]
    close = difflib.get_close_matches(name, options, n=5, cutoff=0.4)
    raise LabelError(f"NOT VALID {what} '{name}'. Closest: {close or options[:8]}")


def lookup(wb: Workbook, blocks: list[Block], block: str, row: str, column: str) -> tuple[Cell, str]:
    """Returns (cell, locator). Raises LabelError with suggestions for the model's repair turn."""
    b = next((x for x in blocks if x.title == block), None)
    if b is None:
        raise LabelError(f"NOT VALID block '{block}'. Blocks: {[x.title for x in blocks]}")
    rl = _match(row, list(b.rows), f"row in block '{b.title}'")
    cl = _match(column, list(b.columns), f"column in block '{b.title}'")
    cell = wb.grid(b.sheet)[(b.rows[rl], b.columns[cl])]
    return cell, f"sheet {b.sheet}, cell {col_letter(cell.col)}{cell.row}"
