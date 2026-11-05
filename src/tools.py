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
