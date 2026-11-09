"""Cell store for spreadsheets: every cell keeps its address, raw value, type and the string a reader sees.

ODS: the displayed text is stored in the file (<text:p>), so we read it directly.
XLSX: openpyxl gives the cached value and its number_format; display() renders the common formats.
CSV: kept as a table with 1-based file line numbers (line 1 = header), never exploded into cells.
"""
from __future__ import annotations

import datetime as dt
import re
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

from lxml import etree

NS = {
    "table": "urn:oasis:names:tc:opendocument:xmlns:table:1.0",
    "office": "urn:oasis:names:tc:opendocument:xmlns:office:1.0",
    "text": "urn:oasis:names:tc:opendocument:xmlns:text:1.0",
}
T = "{%s}" % NS["table"]
O = "{%s}" % NS["office"]
X = "{%s}" % NS["text"]
MAX_REPEAT = 200  # repeated EMPTY rows/cols beyond this are padding, not data


def col_letter(c: int) -> str:
    """1-based column index -> A1 letters."""
    s = ""
    while c:
        c, r = divmod(c - 1, 26)
        s = chr(65 + r) + s
    return s


def a1(row: int, col: int) -> str:
    return f"{col_letter(col)}{row}"


@dataclass
class Cell:
    sheet: str
    row: int          # 1-based
    col: int          # 1-based
    value: object     # float | str | datetime | bool | None
    vtype: str        # float, percentage, currency, date, string, boolean, empty
    display: str      # what a reader sees
    note: str = ""    # cell comment / annotation
    fmt: str = ""     # xlsx number format

    @property
    def a1(self) -> str:
        return a1(self.row, self.col)


@dataclass
class Workbook:
    path: str
    sheets: list[str] = field(default_factory=list)
    cells: list[Cell] = field(default_factory=list)
    merged: dict[str, list[str]] = field(default_factory=dict)

    def grid(self, sheet: str) -> dict[tuple[int, int], Cell]:
        return {(c.row, c.col): c for c in self.cells if c.sheet == sheet}

    def get(self, sheet: str, ref: str) -> Cell | None:
        m = re.fullmatch(r"([A-Z]+)(\d+)", ref.upper())
        if not m:
            return None
        col = 0
        for ch in m.group(1):
            col = col * 26 + ord(ch) - 64
        row = int(m.group(2))
        for c in self.cells:
            if c.sheet == sheet and c.row == row and c.col == col:
                return c
        return None


# ---------------------------------------------------------------- ODS
def _ods_text(cell) -> str:
    parts = []
    for p in cell.findall(f"{X}p"):
        parts.append("".join(p.itertext()))
    return "\n".join(parts)


def read_ods(path: str | Path) -> Workbook:
    wb = Workbook(str(path))
    with zipfile.ZipFile(path) as z:
        root = etree.fromstring(z.read("content.xml"))
    for tbl in root.iter(f"{T}table"):
        name = tbl.get(f"{T}name")
        wb.sheets.append(name)
        r = 0
        for row in tbl.iter(f"{T}table-row"):
            rrep = int(row.get(f"{T}number-rows-repeated", "1"))
            row_cells = []
            c = 0
            for cell in row:
                if cell.tag not in (f"{T}table-cell", f"{T}covered-table-cell"):
                    continue
                crep = int(cell.get(f"{T}number-columns-repeated", "1"))
                vtype = cell.get(f"{O}value-type") or ""
                text = _ods_text(cell)
                ann = cell.find(f"{O}annotation")
                note = " ".join(ann.itertext()).strip() if ann is not None else ""
                if not vtype and not text and not note:
                    c += crep
                    continue
                if vtype in ("float", "percentage", "currency"):
                    val = float(cell.get(f"{O}value"))
                elif vtype == "date":
                    val = cell.get(f"{O}date-value")
                elif vtype == "boolean":
                    val = cell.get(f"{O}boolean-value") == "true"
                else:
                    val = text
                    vtype = vtype or "string"
                for k in range(min(crep, MAX_REPEAT)):
                    row_cells.append((c + k + 1, val, vtype, text, note))
                c += crep
            reps = rrep if row_cells else 1
            if row_cells:
                for k in range(min(reps, MAX_REPEAT)):
                    for (cc, val, vtype, text, note) in row_cells:
                        wb.cells.append(Cell(name, r + k + 1, cc, val, vtype, text, note))
            r += rrep
    return wb


# ---------------------------------------------------------------- XLSX
_DATE_FMT = re.compile(r"[dmyhs]", re.I)


def display(value, fmt: str) -> str:
    """Render a cached xlsx value with its number format (common formats only; falls back to repr)."""
    if value is None:
        return ""
    if isinstance(value, (dt.datetime, dt.date)):
        return value.isoformat()
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if not isinstance(value, (int, float)):
        return str(value)
    f = (fmt or "General").split(";")[0]
    f = re.sub(r'"[^"]*"|\[[^\]]*\]|\\.|_.|\*.', "", f)
    if f.strip() in ("General", "@", ""):
        if float(value).is_integer():
            return str(int(value))
        return repr(float(value))
    pct = "%" in f
    v = value * 100 if pct else value
    m = re.search(r"0(?:\.(0+))?", f)
    dec = len(m.group(1)) if (m and m.group(1)) else 0
    comma = "," in f.split(".")[0]
    s = f"{v:,.{dec}f}" if comma else f"{v:.{dec}f}"
    return s + ("%" if pct else "")


def read_xlsx(path: str | Path) -> Workbook:
    import openpyxl
    wb = Workbook(str(path))
    book = openpyxl.load_workbook(path, data_only=True, read_only=False)
    for ws in book.worksheets:
        wb.sheets.append(ws.title)
        wb.merged[ws.title] = [str(r) for r in ws.merged_cells.ranges]
        for row in ws.iter_rows():
            for c in row:
                v = c.value
                note = c.comment.text if c.comment else ""
                if v is None and not note:
                    continue
                if isinstance(v, (int, float)) and not isinstance(v, bool):
                    vt = "percentage" if "%" in (c.number_format or "") else "float"
                elif isinstance(v, (dt.datetime, dt.date)):
                    vt = "date"
                elif isinstance(v, bool):
                    vt = "boolean"
                else:
                    vt = "string" if v is not None else "empty"
                wb.cells.append(Cell(ws.title, c.row, c.column, v, vt, display(v, c.number_format), note,
                                     c.number_format or ""))
    return wb


def read_workbook(path: str | Path) -> Workbook:
    p = str(path).lower()
    if p.endswith(".ods"):
        return read_ods(path)
    if p.endswith((".xlsx", ".xlsm")):
        return read_xlsx(path)
    raise ValueError(f"not a workbook: {path}")


# ---------------------------------------------------------------- CSV
def sniff_delimiter(path: str | Path, encoding: str = "utf-8") -> str:
    import csv
    with open(path, encoding=encoding, errors="replace", newline="") as f:
        head = f.read(20000)
    try:
        return csv.Sniffer().sniff(head, delimiters=",;\t|").delimiter
    except csv.Error:
        return ","


def read_csv_table(path: str | Path, encoding: str = "utf-8"):
    """All columns as text exactly as written; index = 1-based physical record number (header = 1).
    Never drops rows: records with the wrong field count are kept (missing fields '', extras joined into
    '__extra__') and listed in df.attrs['ragged'] as (record, n_fields). Delimiter is sniffed."""
    import csv

    import pandas as pd
    delim = sniff_delimiter(path, encoding)
    with open(path, encoding=encoding, errors="replace", newline="") as f:
        rd = csv.reader(f, delimiter=delim)
        header = next(rd)
        n = len(header)
        rows, ragged = [], []
        for i, rec in enumerate(rd, start=2):
            if len(rec) != n:
                ragged.append((i, len(rec)))
                rec = (rec + [""] * n)[:n] + ([delim.join(rec[n:])] if len(rec) > n else [""])
            else:
                rec = rec + [""]
            rows.append(rec)
    df = pd.DataFrame(rows, columns=header + ["__extra__"], index=range(2, len(rows) + 2))
    if not ragged:
        df = df.drop(columns="__extra__")
    df.index.name = "line"
    df.attrs.update(delimiter=delim, ragged=ragged, n_fields=n)
    return df
