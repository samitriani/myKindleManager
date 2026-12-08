"""Lecture du contenu de la Kindle : chaque livre est regroupé avec son dossier .sdr.

Le .sdr contient la position de lecture, les notes et, pour les livres Amazon
au format KFX, une partie du livre lui-même. Un livre et son .sdr ne sont
donc jamais séparés.
"""
from __future__ import annotations

import os
from dataclasses import asdict, dataclass, field
from pathlib import Path

from . import metadata
from .safety import PROTECTED_FILES, documents_dir

BOOK_EXTS = {".kfx", ".azw", ".azw3", ".azw4", ".mobi", ".prc", ".pdf", ".txt"}
MOBI_EXTS = {".azw", ".azw3", ".mobi", ".prc"}
TMP_PREFIX = ".km_tmp_"


@dataclass
class Item:
    id: str              # chemin relatif à documents/ du fichier principal (ou du .sdr pour un orphelin)
    category: str        # books | dict | clean
    title: str
    author: str
    fmt: str
    size: int
    has_sdr: bool
    sample: bool
    paths: list[str] = field(default_factory=list)  # tout ce qui compose l'élément, relatif à documents/

    def to_dict(self) -> dict:
        d = asdict(self)
        d.pop("paths")
        return d


def _size(p: Path) -> int:
    if p.is_file():
        return p.stat().st_size
    total = 0
    for dirpath, _, files in os.walk(p):
        for name in files:
            try:
                total += os.path.getsize(os.path.join(dirpath, name))
            except OSError:
                pass
    return total


def _describe(main: Path, sdr: Path | None) -> dict:
    title, asin, sample = metadata.title_from_filename(main.stem)
    info = {"title": title, "author": "", "sample": sample, "asin": asin}
    meta = {}
    if main.suffix.lower() in MOBI_EXTS:
        meta = metadata.read_mobi(main)
        asin = asin or meta.get("asin")
    if sdr is not None and asin and not meta.get("author"):
        meta = {**metadata.read_amazon_profile(sdr, asin), **{k: v for k, v in meta.items() if v}}
    info["title"] = meta.get("title") or info["title"]
    info["author"] = meta.get("author", "")
    info["asin"] = asin
    info["dictionary"] = bool(meta.get("dictionary"))
    return info


def _scan_dir(docs: Path, folder: Path, category: str, items: list[Item]) -> None:
    try:
        entries = list(folder.iterdir())
    except OSError:
        return
    files = [e for e in entries if e.is_file() and not e.name.startswith(TMP_PREFIX)]
    sdrs = {e.name[:-4]: e for e in entries if e.is_dir() and e.name.lower().endswith(".sdr")}
    subdirs = [e for e in entries if e.is_dir() and not e.name.lower().endswith(".sdr")]

    used_stems, asins = set(), set()
    for f in sorted(files, key=lambda p: p.name.lower()):
        if f.suffix.lower() not in BOOK_EXTS:
            continue
        if f.parent == docs and f.name.lower() in PROTECTED_FILES:
            used_stems.add(f.stem)  # My Clippings.txt et son .sdr : jamais listés
            continue
        sdr = sdrs.get(f.stem)
        parts = [f] + ([sdr] if sdr else [])
        # fichiers compagnons au même nom (.apnx, .azw6…) qui ne sont pas eux-mêmes des livres
        parts += [g for g in files if g.stem == f.stem and g != f and g.suffix.lower() not in BOOK_EXTS]
        used_stems.add(f.stem)
        info = _describe(f, sdr)
        if info["asin"]:
            asins.add(info["asin"])
        items.append(Item(
            id=f.relative_to(docs).as_posix(),
            category="dict" if info["dictionary"] else category,
            title=info["title"],
            author=info["author"],
            fmt=f.suffix[1:].upper(),
            size=sum(_size(p) for p in parts),
            has_sdr=sdr is not None,
            sample=info["sample"],
            paths=[p.relative_to(docs).as_posix() for p in parts],
        ))

    for stem, sdr in sorted(sdrs.items()):
        if stem in used_stems:
            continue
        title, asin, _ = metadata.title_from_filename(stem)
        old_version = asin is not None and asin in asins
        items.append(Item(
            id=sdr.relative_to(docs).as_posix(),
            category="clean" if category == "books" else category,
            title=title,
            author=("Ancienne version : le livre est présent sous un autre nom" if old_version
                    else "Notes et position de lecture sans livre"),
            fmt="SDR",
            size=_size(sdr),
            has_sdr=True,
            sample=False,
            paths=[sdr.relative_to(docs).as_posix()],
        ))

    for sub in subdirs:
        sub_cat = "dict" if (folder == docs and sub.name.lower() == "dictionaries") else category
        _scan_dir(docs, sub, sub_cat, items)


def scan(root: str | os.PathLike) -> list[Item]:
    docs = documents_dir(root)
    items: list[Item] = []
    if docs.is_dir():
        _scan_dir(docs, docs, "books", items)
    return items


def find(root: str | os.PathLike, item_id: str) -> Item | None:
    return next((i for i in scan(root) if i.id == item_id), None)
