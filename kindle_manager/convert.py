"""Conversion EPUB -> AZW3 avec l'outil en ligne de commande de Calibre (s'il est installé)."""
from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
CONVERTIBLE_EXTS = {".epub"}


class ConversionError(Exception):
    pass


def find_ebook_convert() -> str | None:
    found = shutil.which("ebook-convert")
    if found:
        return found
    for base in (os.environ.get("ProgramFiles", r"C:\Program Files"),
                 os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")):
        candidate = Path(base) / "Calibre2" / "ebook-convert.exe"
        if candidate.is_file():
            return str(candidate)
    return None


def to_azw3(src: Path, out_dir: Path) -> Path:
    exe = find_ebook_convert()
    if not exe:
        raise ConversionError("Calibre n'est pas installé : impossible de convertir les EPUB")
    out = out_dir / (src.stem + ".azw3")
    try:
        res = subprocess.run([exe, str(src), str(out)], capture_output=True, text=True,
                             timeout=600, creationflags=NO_WINDOW)
    except subprocess.TimeoutExpired as e:
        raise ConversionError("La conversion a pris trop de temps") from e
    if res.returncode != 0 or not out.is_file():
        raise ConversionError("La conversion a échoué : " + (res.stderr or res.stdout)[-300:].strip())
    return out
