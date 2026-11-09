"""Generic repair messages for the code agent (no pack-specific content)."""
from __future__ import annotations

import re

ACCESS_RE = re.compile(
    r"(?i)(not (?:present|available|found|accessible|included) in (?:the )?(?:current )?(?:directory|sandbox|pack)"
    r"|cannot (?:access|open|read|load|parse)|unable to (?:access|open|read|load|parse)|is a binary"
    r"|binary (?:file|format)|no such file|file(?:s)? (?:is|are) (?:missing|not (?:present|available)))")

HELPER = {"ifc": "ifc_spaces(f) or ifcopenshell.open(FILES[...])", "laz": "las(f)", "las": "las(f)",
          "tif": "rasterio.open(FILES[...]) / zonal(raster, polygon)", "sqlite": "sql_tables(f) then sql(f, query)",
          "pdf": "pdf_find(f, regex) / pdf_page(f, n)", "xlsx": "read_workbook(FILES[...]) / sheet_grid(...)",
          "ods": "read_workbook(FILES[...]) / sheet_grid(...)", "csv": "pd.read_csv(FILES[...]) / read_csv_table(...)",
          "geojson": "geo(f)", "gpkg": "geo(f, layer=...)", "gml": "geo(f)", "zip": "zipfile.ZipFile(FILES[...])",
          "json": "json.load(open(FILES[...]))", "html": "open(FILES[...]).read()", "xml": "lxml.etree.parse(FILES[...])"}


def access_hint(srcs) -> str:
    lines = [f"- {s.id}: {s.name} -> {HELPER.get(s.ext, 'open(FILES[...])')}" for s in srcs]
    return ("Your answer says a file is missing or unreadable, but every file in this pack is available in the sandbox "
            "(FILES[Source_ID] or its name in the current directory) and has a reader:\n" + "\n".join(lines)
            + "\nUse code to read the file you need before concluding. Then give the FINAL layout.")
