"""The functions the model's generated code may call. Every loader takes a source ID (SRC_...).

Kept small and documented in API_DOC, which goes into the prompt verbatim.
"""
import json
import zipfile
from functools import lru_cache
from pathlib import Path

import pandas as pd

from catalog import RAW, manifest, read_table
from sheets import grid

API_DOC = """Python helpers (already imported). Every loader takes a source ID string such as "SRC_0e8ca062c66a".
  name(sid) -> original file name, use it in evidence locators
  cell(sid, sheet, addr) -> Cell with .stored (numeric/text value as stored) and .shown (text as displayed); addr like "AA9"
  cells(sid) -> {sheet: {addr: Cell}} for xlsx/ods
  find_cells(sid, text) -> list of Cell whose shown text contains text (case-insensitive), to locate rows/columns
  table(sid) -> pandas DataFrame of a CSV/TXT table
  vector(sid, layer=None) -> geopandas GeoDataFrame (GeoJSON, GPKG, GML); use .to_crs(27700) etc. before areas/lengths
  layers(sid) -> list of layer names
  pdf_pages(sid) -> list of page texts (index 0 = page 1)
  docx_paragraphs(sid) -> list of paragraph texts; docx_tables(sid) -> list of DataFrames
  text(sid) -> whole text file
  zip_table(sid, member) -> DataFrame of a CSV inside a zip (e.g. GTFS "stops.txt")
  load_json(sid) -> parsed JSON
Libraries available: pandas as pd, numpy as np, geopandas as gpd, shapely, datetime."""


@lru_cache(maxsize=None)
def _m():
    return manifest()


def path(sid):
    return RAW / _m().loc[sid].File


def name(sid):
    return _m().loc[sid].Original_File


@lru_cache(maxsize=32)
def cells(sid):
    return grid(path(sid))


def cell(sid, sheet, addr):
    return cells(sid)[sheet][addr]


def find_cells(sid, text):
    t = str(text).lower()
    return [c for sh in cells(sid).values() for c in sh.values() if t in c.shown.lower()]


@lru_cache(maxsize=32)
def _table(sid):
    return read_table(path(sid))


def table(sid):
    return _table(sid).copy()


def layers(sid):
    import pyogrio
    return [l for l, _ in pyogrio.list_layers(path(sid))]


def vector(sid, layer=None):
    import geopandas as gpd
    return gpd.read_file(path(sid), layer=layer)


def pdf_pages(sid):
    from pypdf import PdfReader
    return [p.extract_text() or "" for p in PdfReader(path(sid)).pages]


TABLE_CACHE = RAW.parent / "cache" / "tables"


def pdf_tables(sid):
    """[(physical page, caption, rows)] for the ruled tables pdfplumber's table finder sees in a PDF; each cell's text is
    re-read from the page inside the cell's box, so words keep their spaces. The caption is the nearest 'Table N ...' line
    above the table. Cached per source. pdfplumber (MIT) replaces PyMuPDF (AGPL-3.0): the challenge rules allow only
    permissive, non-copyleft licences for incorporated code (Official Rules 9b)."""
    out = TABLE_CACHE / f"{sid}.json"
    if out.exists():
        return json.loads(out.read_text())
    import re
    import pdfplumber
    res = []
    try:
        with pdfplumber.open(path(sid)) as pdf:
            for pn, page in enumerate(pdf.pages):
                try:
                    tabs = page.find_tables()
                    h = [e for e in page.edges if e["orientation"] == "h"]
                    extra = sorted({round(e["x1"], 1) for t in tabs for e in h if abs(e["x0"] - t.bbox[2]) < 2 and e["x1"] > t.bbox[2] + 5}
                                   | {round(e["x0"], 1) for t in tabs for e in h if abs(e["x1"] - t.bbox[0]) < 2 and e["x0"] < t.bbox[0] - 5})
                    if extra:                  # row rules run past the last vertical rule: a column with no closing line
                        tabs = page.find_tables({"explicit_vertical_lines": extra})   # (kenya.pdf Table 3 lost 'Scenario 7')
                except Exception:
                    continue
                lines = page.extract_text_lines(x_tolerance=1) if tabs else []   # the default 3 ran words together: "Table3. Theproportionof"
                for t in tabs:
                    rows = []
                    for r in t.rows:
                        cells = []
                        for c in r.cells:
                            try:
                                cells.append(" ".join((page.crop(c).extract_text(x_tolerance=1) or "").split()) if c else "")
                            except Exception:
                                cells.append("")
                        if any(cells):
                            rows.append(cells)
                    caps = [l for l in lines if l["bottom"] <= t.bbox[1] + 2 and re.match(r"\s*Table\s*\d+", l["text"], re.I)]
                    cap = " ".join(max(caps, key=lambda l: l["bottom"])["text"].split())[:200] if caps else ""
                    while rows and sum(bool(c) for c in rows[0]) == 1:   # a page-wide rule pulled the caption and body text in
                        m = re.search(r"Table\s*\d+.*", next(c for c in rows.pop(0) if c))   # as a one-cell first row (kenya.pdf p. 14)
                        cap = cap or (" ".join(m.group(0).split())[:200] if m else "")
                    if len(rows) >= 2 and max(len(r) for r in rows) >= 2:
                        res.append((pn + 1, cap, rows))
    except Exception:
        res = []
    TABLE_CACHE.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(res))
    return res


OCR_CACHE = RAW.parent / "cache" / "ocr"
IMAGE_EXT = (".jpg", ".jpeg", ".png")             # not .tif: those are GeoTIFF rasters (raster.py)


def _tesseract(png):
    import subprocess
    return subprocess.run(["tesseract", str(png), "-", "--psm", "3"], capture_output=True, text=True, timeout=600).stdout


def ocr_pages(sid):
    """Page texts read by tesseract (5.5, a CLI, not a model): an image in 2 x 2 overlapping tiles when either side is
    over 3,000 px (the whole 6,510 px Tombstone sheet ran the index's three columns into one line; tiles kept
    'Arizona Brewery ... 2'), a scanned PDF page by page at 300 dpi. Cached on disk: tesseract runs once per file."""
    import tempfile
    from PIL import Image
    OCR_CACHE.mkdir(parents=True, exist_ok=True)
    out = OCR_CACHE / f"{sid}.json"
    if out.exists():
        return json.loads(out.read_text())
    texts = []
    with tempfile.TemporaryDirectory() as tmp:
        if name(sid).lower().endswith(".pdf"):
            import subprocess
            subprocess.run(["pdftoppm", "-r", "300", "-png", str(path(sid)), f"{tmp}/p"], check=True, timeout=600)
            texts = [_tesseract(f) for f in sorted(Path(tmp).glob("p*.png"))]
        else:
            Image.MAX_IMAGE_PIXELS = None
            im = Image.open(path(sid)).convert("RGB")
            w, h = im.size
            n, ov = (2, 0.08) if max(w, h) > 3000 else (1, 0.0)
            for r in range(n):
                for c in range(n):
                    box = (int(max(0, (c / n - ov) * w)), int(max(0, (r / n - ov) * h)),
                           int(min(w, ((c + 1) / n + ov) * w)), int(min(h, ((r + 1) / n + ov) * h)))
                    im.crop(box).save(f"{tmp}/t.png")
                    texts.append(_tesseract(f"{tmp}/t.png"))
    out.write_text(json.dumps(texts))
    return texts


def docx_paragraphs(sid):
    import docx
    return [p.text for p in docx.Document(path(sid)).paragraphs]


def docx_tables(sid):
    import docx
    out = []
    for t in docx.Document(path(sid)).tables:
        rows = [[c.text for c in r.cells] for r in t.rows]
        out.append(pd.DataFrame(rows[1:], columns=rows[0]) if len(rows) > 1 else pd.DataFrame(rows))
    return out


def text(sid):
    return path(sid).read_text(errors="replace")


def zip_table(sid, member):
    with zipfile.ZipFile(path(sid)) as z:
        with z.open(member) as f:
            return pd.read_csv(f, low_memory=False)


def load_json(sid):
    return json.loads(path(sid).read_text())
