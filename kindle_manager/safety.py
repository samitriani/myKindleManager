"""Garde-fous : tout ce qui écrit ou supprime sur la Kindle passe par ici.

Règle unique : on ne touche qu'à ce qui est DANS `documents/`,
jamais au dossier des dictionnaires ni à `My Clippings.txt`.
"""
from __future__ import annotations

import os
from pathlib import Path

FORBIDDEN_CHARS = '<>:"/\\|?*'
PROTECTED_SUBDIRS = {"dictionaries"}
PROTECTED_FILES = {"my clippings.txt"}
MAX_NAME_LEN = 180  # FAT32 accepte 255, on garde de la marge pour ".sdr" et les fichiers compagnons


class SafetyError(Exception):
    """Opération refusée parce qu'elle sortirait de la zone autorisée."""


def documents_dir(root: str | os.PathLike) -> Path:
    return Path(root) / "documents"


def check_writable(root: str | os.PathLike, target: str | os.PathLike) -> Path:
    """Renvoie le chemin résolu si on a le droit d'y écrire, sinon lève SafetyError."""
    docs = documents_dir(root).resolve()
    t = Path(target).resolve()
    if t == docs or docs not in t.parents:
        raise SafetyError(f"Écriture refusée hors de documents/ : {t}")
    rel = t.relative_to(docs)
    if rel.parts[0].lower() in PROTECTED_SUBDIRS:
        raise SafetyError(f"Le dossier {rel.parts[0]} est protégé")
    if len(rel.parts) == 1 and rel.parts[0].lower() in PROTECTED_FILES:
        raise SafetyError(f"{rel.parts[0]} est protégé")
    return t


def safe_filename(name: str) -> str:
    """Nettoie un nom de fichier pour qu'il soit accepté par le FAT32 de la Kindle."""
    cleaned = "".join("_" if (c in FORBIDDEN_CHARS or ord(c) < 32) else c for c in name)
    stem, ext = os.path.splitext(cleaned)
    stem = stem.strip().rstrip(" .") or "livre"
    if len(stem) > MAX_NAME_LEN:
        stem = stem[:MAX_NAME_LEN].rstrip(" .")
    return stem + ext.lower()
