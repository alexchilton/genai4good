"""Pack dossier: a compact, code-built view of every file in a question's pack (format-level facts only, no LLM).
Small text files (guides, metadata, markdown, xsd) are inlined because they state the conventions the key follows.
Profiles are cached per Source_ID under G4G_CACHE."""
from __future__ import annotations

import csv
import json
import os
import re
import sqlite3
import zipfile
from pathlib import Path

from g4g.packs import RAW, Source

CARDS = os.environ.get("G4G_CARDS") == "1"          # X2 format cards (opt-in)
CACHE = Path(os.environ.get("G4G_CACHE", "cache")) / ("profiles_cards" if CARDS else "profiles")
TEXT_EXT = {"md", "txt", "json", "xml", "xsd", "html", "htm", "geojson", "csv", "gml", "prj", "yaml", "yml"}
INLINE_FULL = 24000      # chars: inline a text file whole up to this size
INLINE_HEAD = 3000       # otherwise its head


def _manifest_rows() -> dict[str, dict]:
    with open(RAW / "SourceManifest.csv", encoding="utf-8-sig", errors="replace") as f:
        return {r["Source_ID"]: r for r in csv.DictReader(f)}


def _read_text(p: Path, n: int | None = None) -> str:
    with open(p, "rb") as f:
        b = f.read(n) if n else f.read()
    for enc in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            return b.decode(enc)
        except UnicodeDecodeError:
            continue
    return b.decode("utf-8", "replace")


def _html_text(s: str) -> str:
    s = re.sub(r"(?is)<(script|style).*?</\1>", " ", s)
    s = re.sub(r"(?s)<[^>]+>", " ", s)
    return re.sub(r"[ \t\r\f\v]+", " ", re.sub(r"\n\s*\n+", "\n", s)).strip()


def profile(src: Source) -> dict:
    CACHE.mkdir(parents=True, exist_ok=True)
    cp = CACHE / f"{src.id}.json"
    if cp.exists():
        try:
            return json.loads(cp.read_text(encoding="utf-8"))
        except Exception:
            pass
    p, ext, d = src.path, src.ext, {}
    d["bytes"] = p.stat().st_size if p.exists() else -1
    try:
        if ext in ("xlsx", "xlsm", "ods"):
            from g4g.tables import read_workbook
            wb = read_workbook(p)
            sh = {}
            for name in wb.sheets:
                g = wb.grid(name)
                rows = max((r for r, _ in g), default=0); cols = max((c for _, c in g), default=0)
                first = [g[k].display for k in sorted(g)[:12]]
                sh[name] = {"rows": rows, "cols": cols, "first_cells": first}
            d["sheets"] = sh
        elif ext in ("geojson", "gpkg", "gml", "shp", "fgb"):
            import pyogrio
            for lyr in pyogrio.list_layers(p):
                i = pyogrio.read_info(p, layer=lyr[0])
                d.setdefault("layers", {})[lyr[0]] = {"features": int(i["features"]), "crs": str(i["crs"]),
                                                      "geometry": str(i["geometry_type"]),
                                                      "fields": list(i["fields"])[:60]}
        elif ext in ("tif", "tiff"):
            import rasterio
            with rasterio.open(p) as r:
                d.update(shape=[r.height, r.width], bands=r.count, crs=str(r.crs), res=list(r.res), nodata=r.nodata,
                         dtype=r.dtypes[0], bounds=list(r.bounds), tags=dict(list(r.tags().items())[:20]))
        elif ext in ("laz", "las"):
            import laspy
            with laspy.open(p) as f:
                h = f.header
                crs = h.parse_crs()
                d.update(points=int(h.point_count), version=str(h.version), point_format=int(h.point_format.id),
                         scales=list(h.scales), offsets=list(h.offsets), mins=list(h.mins), maxs=list(h.maxs),
                         dims=list(h.point_format.dimension_names), crs=crs.to_string() if crs else None)
        elif ext == "ifc":
            import ifcopenshell
            m = ifcopenshell.open(str(p))
            d.update(schema=m.schema, counts={t: len(m.by_type(t)) for t in
                     ("IfcSpace", "IfcBuildingStorey", "IfcWall", "IfcDoor", "IfcWindow", "IfcSlab", "IfcProduct")})
        elif ext in ("sqlite", "db", "gpkg_"):
            c = sqlite3.connect(f"file:{p}?mode=ro", uri=True)
            d["tables"] = {t: {"rows": c.execute(f'select count(*) from "{t}"').fetchone()[0], "sql": (s or "")[:600]}
                           for t, s in c.execute("select name, sql from sqlite_master where type='table'")}
        elif ext == "pdf":
            import pymupdf
            doc = pymupdf.open(p)
            d.update(pages=doc.page_count, page1=doc[0].get_text()[:1500] if doc.page_count else "")
        elif ext == "zip":
            z = zipfile.ZipFile(p)
            d["members"] = [(i.filename, i.file_size) for i in z.infolist()[:60]]
        elif ext in ("jpg", "jpeg", "png"):
            from PIL import Image
            with Image.open(p) as im:
                d.update(size=list(im.size), mode=im.mode)
        if CARDS:
            from g4g import cards
            fn = {"ifc": cards.ifc_card, "sqlite": cards.sqlite_card, "db": cards.sqlite_card, "zip": cards.zip_card,
                  "laz": cards.laz_classes, "las": cards.laz_classes}.get(ext)
            if fn:
                try:
                    d["card"] = fn(str(p))
                except Exception as e:
                    d["card_error"] = f"{type(e).__name__}: {e}"[:200]
        if ext in ("csv", "txt") or ext in TEXT_EXT:
            d["lines"] = sum(1 for _ in open(p, "rb"))
    except Exception as e:
        d["profile_error"] = f"{type(e).__name__}: {e}"[:300]
    tmp = cp.with_suffix(f".{os.getpid()}.{id(d)}.tmp")
    tmp.write_text(json.dumps(d, default=str), encoding="utf-8")
    os.replace(tmp, cp)
    return d


def dossier(srcs: list[Source], budget_chars: int = 120000) -> str:
    man = _manifest_rows()
    parts, used = [], 0
    # guides first: they hold conventions
    def rank(s):
        n = s.name.lower()
        g = any(w in n for w in ("guide", "analysis", "readme", "method", "metadata", "definition", "note", "projection",
                                  "attribution"))
        return (0 if g else 1, s.path.stat().st_size if s.path.exists() else 0)
    for s in sorted(srcs, key=rank):
        m = man.get(s.id, {}) if s.set != "Synth" else {"Publisher": "synthetic", "Derivation": "generated"}
        prof = profile(s)
        head = (f"### [{s.id}] {s.name}  ({s.ext}, {prof.get('bytes', 0):,} bytes)\n"
                f"publisher: {m.get('Publisher', '')}; derivation: {m.get('Derivation', '')}; url: {m.get('Source_URL', '')}")
        body = ""
        meta = {k: v for k, v in prof.items() if k not in ("bytes", "card")}
        if s.ext in TEXT_EXT and s.path.exists():
            size = s.path.stat().st_size
            room = max(0, budget_chars - used)
            if size <= INLINE_FULL and size <= room:
                txt = _read_text(s.path)
                if s.ext in ("html", "htm"):
                    txt = _html_text(txt)[:INLINE_FULL]
                body = "content (full):\n" + txt
            else:
                txt = _read_text(s.path, INLINE_HEAD * 2)
                if s.ext in ("html", "htm"):
                    txt = _html_text(txt)
                body = f"content (first {INLINE_HEAD} chars of {size:,} bytes):\n" + txt[:INLINE_HEAD]
        blk = head + "\nprofile: " + json.dumps(meta, default=str, ensure_ascii=False)[:4000] + ("\n" + body if body else "")
        if prof.get("card"):
            blk += "\nFORMAT CARD (computed by code): " + json.dumps(prof["card"], default=str, ensure_ascii=False)[:6000]
        used += len(blk)
        parts.append(blk)
    return "\n\n".join(parts)
