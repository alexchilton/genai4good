"""Spreadsheet cells with their addresses, stored values and displayed text.

Questions say either "use the numbers as visibly formatted" or "use the stored numeric cell values", and the evidence
must name the cell (e.g. "sheet Tulokset, cell AA9"), so every value keeps its address and both forms.
ODS: stored = office:value, displayed = the cell's text:p. XLSX: stored = openpyxl value, displayed = the value
rendered with the cell's number format (the common formats only; anything else falls back to str(value)).
"""
import re
import zipfile
from dataclasses import dataclass
from pathlib import Path

from openpyxl.utils import get_column_letter


@dataclass
class Cell:
    sheet: str
    addr: str
    stored: object      # float / int / str / datetime / None
    shown: str          # the text a reader of the workbook sees


def _ods(path):
    from lxml import etree
    ns = {"table": "urn:oasis:names:tc:opendocument:xmlns:table:1.0",
          "office": "urn:oasis:names:tc:opendocument:xmlns:office:1.0",
          "text": "urn:oasis:names:tc:opendocument:xmlns:text:1.0"}
    T, O = "{%s}" % ns["table"], "{%s}" % ns["office"]
    root = etree.fromstring(zipfile.ZipFile(path).read("content.xml"))
    for tab in root.iter(T + "table"):
        name, r = tab.get(T + "name"), 0
        for row in tab.iter(T + "table-row"):
            rrep = int(row.get(T + "number-rows-repeated", "1"))
            cells, c = [], 0
            for cell in row:
                if cell.tag not in (T + "table-cell", T + "covered-table-cell"):
                    continue
                crep = int(cell.get(T + "number-columns-repeated", "1"))
                shown = "\n".join("".join(p.itertext()) for p in cell.iter("{%s}p" % ns["text"]))
                vt = cell.get(O + "value-type")
                stored = None
                if vt in ("float", "percentage", "currency"):
                    stored = float(cell.get(O + "value"))
                elif vt == "date":
                    stored = cell.get(O + "date-value")
                elif vt == "boolean":
                    stored = cell.get(O + "boolean-value") == "true"
                elif shown:
                    stored = shown
                if stored is not None or shown:
                    for k in range(min(crep, 50)):          # long repeats are empty filler
                        cells.append((c + k, stored, shown))
                c += crep
            for k in range(min(rrep, 50) if cells else 0):
                for ci, stored, shown in cells:
                    yield Cell(name, f"{get_column_letter(ci + 1)}{r + k + 1}", stored, shown)
            r += rrep


def _fmt(v, fmt):
    if not isinstance(v, (int, float)) or isinstance(v, bool):
        return "" if v is None else str(v)
    f = (fmt or "General").split(";")[0]
    pct = f.endswith("%")
    m = re.search(r"0\.(0+)", f)
    dec = len(m.group(1)) if m else (0 if re.search(r"[0#]", f) else None)
    x = v * 100 if pct else v
    if dec is None:                                           # General
        s = f"{x:.10g}"
    else:
        s = f"{x:,.{dec}f}" if "," in f else f"{x:.{dec}f}"
    return s + ("%" if pct else "")


def _xlsx(path):
    from openpyxl import load_workbook
    wb = load_workbook(path, data_only=True)
    for ws in wb.worksheets:
        for row in ws.iter_rows():
            for c in row:
                if c.value is not None:
                    yield Cell(ws.title, c.coordinate, c.value, _fmt(c.value, c.number_format))


def cells(path):
    p = Path(path)
    return list(_ods(p) if p.suffix.lower() == ".ods" else _xlsx(p))


def grid(path):
    """{sheet: {addr: Cell}}"""
    out = {}
    for c in cells(path):
        out.setdefault(c.sheet, {})[c.addr] = c
    return out
