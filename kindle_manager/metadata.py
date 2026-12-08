"""Lecture du titre et de l'auteur des livres, sans jamais modifier les fichiers."""
from __future__ import annotations

import json
import re
import struct
from pathlib import Path

ASIN_RE = re.compile(r"_(B[0-9A-Z]{9})(_sample)?$")


def title_from_filename(stem: str) -> tuple[str, str | None, bool]:
    """'Lean_ Le titre_B00L2A0BBK_sample' -> ('Lean : Le titre', 'B00L2A0BBK', True)."""
    asin, sample = None, False
    m = ASIN_RE.search(stem)
    if m:
        asin, sample = m.group(1), bool(m.group(2))
        stem = stem[: m.start()]
    elif stem.endswith("_sample"):
        stem, sample = stem[: -len("_sample")], True
    # Amazon remplace les ":" interdits par "_ "
    title = stem.replace("_ ", " : ").replace("_", " ").strip()
    return title or stem, asin, sample


def read_mobi(path: Path) -> dict:
    """Titre, auteurs et type (EBOK/PDOC) d'un MOBI / AZW / AZW3. Dictionnaire vide si illisible."""
    try:
        with open(path, "rb") as f:
            data = f.read(512 * 1024)
    except OSError:
        return {}
    if len(data) < 86 or data[60:68] not in (b"BOOKMOBI", b"TEXtREAd"):
        return {}
    meta: dict = {}
    try:
        r0 = struct.unpack(">I", data[78:82])[0]
        if data[r0 + 16 : r0 + 20] != b"MOBI":
            return {}
        hlen, _, enc = struct.unpack(">III", data[r0 + 20 : r0 + 32])
        codec = "utf-8" if enc == 65001 else "cp1252"
        name_off, name_len = struct.unpack(">II", data[r0 + 84 : r0 + 92])
        name = data[r0 + name_off : r0 + name_off + name_len].decode(codec, "replace").strip()
        if name:
            meta["title"] = name
        exth_flags = struct.unpack(">I", data[r0 + 128 : r0 + 132])[0]
        e = r0 + 16 + hlen
        if exth_flags & 0x40 and data[e : e + 4] == b"EXTH":
            count = struct.unpack(">I", data[e + 8 : e + 12])[0]
            p = e + 12
            authors = []
            for _ in range(count):
                rtype, rlen = struct.unpack(">II", data[p : p + 8])
                if rlen < 8:
                    break
                val = data[p + 8 : p + rlen].decode(codec, "replace").strip()
                p += rlen
                if rtype == 100 and val:
                    authors.append(val)
                elif rtype == 503 and val:
                    meta["title"] = val
                elif rtype == 501:
                    meta["cdetype"] = val
                elif rtype == 113:
                    meta["asin"] = val
                elif rtype in (531, 532):  # langues d'entrée/sortie : présentes seulement dans les dictionnaires
                    meta.setdefault("dict_langs", set()).add(rtype)
            if authors:
                meta["author"] = ", ".join(authors)
            meta["dictionary"] = meta.pop("dict_langs", set()) == {531, 532}
    except (struct.error, IndexError):
        pass
    return meta


def read_amazon_profile(sdr: Path, asin: str) -> dict:
    """Pour les livres Amazon (KFX…) : titre et auteur depuis AuthorProfile.profile.<ASIN>.asc."""
    f = sdr / f"AuthorProfile.profile.{asin}.asc"
    try:
        doc = json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    meta: dict = {}
    names = [u.get("n") for u in doc.get("u", []) if u.get("n")]
    if names:
        meta["author"] = ", ".join(names)
    for o in doc.get("o", []):
        if o.get("a") == asin and o.get("t"):
            meta["title"] = o["t"]
            break
    return meta
