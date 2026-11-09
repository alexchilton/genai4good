"""Source packs: map Source_IDs to files, questions to their packs. Paths come from G4G_RAW (default ./data/raw)."""
from __future__ import annotations

import csv
import json
import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

RAW = Path(os.environ.get("G4G_RAW", "data/raw"))


@dataclass(frozen=True)
class Source:
    id: str
    path: Path
    name: str          # Original_File, the name questions and evidence use
    set: str           # Train | Test

    @property
    def ext(self) -> str:
        return self.name.rsplit(".", 1)[-1].lower() if "." in self.name else ""


@lru_cache(maxsize=1)
def manifest() -> dict[str, Source]:
    out = {}
    with open(RAW / "SourceManifest.csv", encoding="utf-8-sig", errors="replace") as f:
        for r in csv.DictReader(f):
            out[r["Source_ID"]] = Source(r["Source_ID"], RAW / r["File"], r["Original_File"], r["Source_Set"])
    return out


def questions(split: str) -> list[dict]:
    """split = 'Train' or 'Test' (Source_IDs parsed to a list), or a path to a questions .jsonl (synthetic dev sets)."""
    if split.endswith(".jsonl"):
        return [json.loads(l) for l in open(split, encoding="utf-8") if l.strip()]
    with open(RAW / f"{split}.csv", encoding="utf-8-sig", errors="replace") as f:
        rows = list(csv.DictReader(f))
    for r in rows:
        r["Source_IDs"] = json.loads(r["Source_IDs"])
        if "Evidence" in r and r["Evidence"]:
            r["Evidence"] = json.loads(r["Evidence"])
    return rows


def pack(source_ids: list[str], files: list[dict] | None = None) -> list[Source]:
    """Competition packs come from the manifest; synthetic packs pass files=[{id, name, path}] (question '_files')."""
    if files:
        return [Source(f["id"], Path(f["path"]), f["name"], "Synth") for f in files]
    m = manifest()
    return [m[s] for s in source_ids if s in m]


def by_name(srcs: list[Source], name: str) -> Source | None:
    for s in srcs:
        if s.name == name:
            return s
    return None
