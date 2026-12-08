"""Toutes les opérations qui modifient la Kindle : ajout, mise à la corbeille, restauration.

Principes :
- chaque chemin écrit ou supprimé passe par safety.check_writable ;
- une copie est d'abord écrite sous un nom temporaire, vérifiée, puis renommée ;
- rien n'est supprimé de la Kindle avant d'avoir été copié et vérifié dans la corbeille du PC.
"""
from __future__ import annotations

import json
import os
import shutil
import tempfile
import threading
import uuid
from datetime import datetime
from pathlib import Path

from . import convert, library
from .safety import SafetyError, check_writable, documents_dir, safe_filename

DIRECT_EXTS = {".azw3", ".azw", ".mobi", ".prc", ".pdf", ".txt"}
SPACE_MARGIN = 20 * 1024 * 1024  # on laisse toujours 20 Mo libres sur la Kindle
CHUNK = 1024 * 1024

lock = threading.Lock()  # une seule opération à la fois sur la Kindle


class OperationError(Exception):
    """Erreur à afficher telle quelle à l'utilisateur."""


def default_trash_dir() -> Path:
    base = os.environ.get("LOCALAPPDATA") or str(Path.home() / ".local" / "share")
    return Path(base) / "KindleManager" / "corbeille"


# ---------- copies sûres ----------

def _io(p: str | os.PathLike) -> Path:
    r"""Chemin Windows « long » (préfixe \\?\) pour dépasser la limite de 260 caractères.

    Les .sdr Amazon contiennent des fichiers aux noms très longs : une fois rangés
    dans la corbeille, leur chemin complet dépasse facilement 260 caractères.
    """
    s = str(p)
    if os.name != "nt" or s.startswith("\\\\?\\"):
        return Path(s)
    s = os.path.abspath(s)
    return Path("\\\\?\\UNC\\" + s[2:] if s.startswith("\\\\") else "\\\\?\\" + s)


def _copy_file_synced(src: Path, dst: Path) -> None:
    src, dst = _io(src), _io(dst)
    with open(src, "rb") as fi, open(dst, "wb") as fo:
        while True:
            buf = fi.read(CHUNK)
            if not buf:
                break
            fo.write(buf)
        fo.flush()
        os.fsync(fo.fileno())
    shutil.copystat(src, dst)
    if dst.stat().st_size != src.stat().st_size:
        raise OperationError(f"Copie incomplète de {src.name}")


def _copy_tree_synced(src: Path, dst: Path) -> None:
    src, dst = _io(src), _io(dst)
    if src.is_file():
        _copy_file_synced(src, dst)
        return
    dst.mkdir()
    for child in src.iterdir():
        _copy_tree_synced(child, dst / child.name)


def _tree_size(p: Path) -> int:
    return library._size(_io(p))


def _remove(p: Path) -> None:
    p = _io(p)
    if p.is_dir():
        shutil.rmtree(p)
    elif p.exists():
        p.unlink()


def _check_space(root: str, needed: int) -> None:
    free = shutil.disk_usage(root).free
    if needed + SPACE_MARGIN > free:
        raise OperationError(
            f"Pas assez de place sur la Kindle ({needed / 1e6:.1f} Mo nécessaires, {free / 1e6:.1f} Mo libres)")


def cleanup_temp(root: str) -> None:
    """Supprime les fichiers temporaires laissés par une copie interrompue (câble débranché…)."""
    docs = documents_dir(root)
    for p in docs.glob(library.TMP_PREFIX + "*"):
        _remove(check_writable(root, p))


# ---------- ajout ----------

def add_file(root: str, src: str | os.PathLike) -> dict:
    src = Path(src)
    if not src.is_file():
        raise OperationError(f"Fichier introuvable : {src.name}")
    ext = src.suffix.lower()
    if ext not in DIRECT_EXTS and ext not in convert.CONVERTIBLE_EXTS:
        raise OperationError(f"Format non pris en charge par la Kindle : {src.name}")

    with lock, tempfile.TemporaryDirectory(prefix="kindle_manager_") as work:
        if ext in convert.CONVERTIBLE_EXTS:
            try:
                src = convert.to_azw3(src, Path(work))
            except convert.ConversionError as e:
                raise OperationError(str(e)) from e
        docs = documents_dir(root)
        dest = check_writable(root, docs / safe_filename(src.name))
        if dest.exists() or dest.with_suffix(".sdr").exists():
            raise OperationError(f"« {dest.stem} » est déjà sur la Kindle")
        _check_space(root, src.stat().st_size)
        tmp = check_writable(root, docs / f"{library.TMP_PREFIX}{uuid.uuid4().hex}.part")
        try:
            _copy_file_synced(src, tmp)
            os.replace(tmp, dest)
        except BaseException:
            _remove(tmp)
            raise
    return {"name": dest.stem, "id": dest.relative_to(docs).as_posix()}


# ---------- corbeille ----------

def move_to_trash(root: str, item_id: str, trash_dir: Path | None = None) -> dict:
    trash_dir = Path(trash_dir or default_trash_dir())
    with lock:
        item = library.find(root, item_id)
        if item is None:
            raise OperationError("Cet élément n'est plus sur la Kindle")
        if item.category == "dict":
            raise SafetyError("Les dictionnaires sont protégés")
        docs = documents_dir(root)
        sources = [check_writable(root, docs / rel) for rel in item.paths]

        entry_id = datetime.now().strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:6]
        entry = trash_dir / entry_id
        files_dir = entry / "files"
        files_dir.mkdir(parents=True)
        try:
            for rel, src in zip(item.paths, sources):
                dst = _io(files_dir / rel)
                dst.parent.mkdir(parents=True, exist_ok=True)
                _copy_tree_synced(src, dst)
                if _tree_size(dst) != _tree_size(src):
                    raise OperationError(f"Copie vers la corbeille incomplète : {src.name}")
            manifest = {**item.to_dict(), "paths": item.paths, "deleted_at": datetime.now().isoformat(timespec="seconds")}
            (entry / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
        except BaseException:
            shutil.rmtree(_io(entry), ignore_errors=True)
            raise
        # La copie est vérifiée : on peut retirer de la Kindle.
        for src in sources:
            _remove(src)
    return {"trash_id": entry_id, "title": item.title, "has_sdr": item.has_sdr}


def list_trash(trash_dir: Path | None = None) -> list[dict]:
    trash_dir = Path(trash_dir or default_trash_dir())
    out = []
    if not trash_dir.is_dir():
        return out
    for entry in sorted(trash_dir.iterdir(), reverse=True):
        try:
            m = json.loads((entry / "manifest.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        m.pop("paths", None)
        m["id"] = entry.name
        m["category"] = "trash"
        out.append(m)
    return out


def restore(root: str, trash_id: str, trash_dir: Path | None = None) -> dict:
    trash_dir = Path(trash_dir or default_trash_dir())
    entry = trash_dir / trash_id
    if entry.parent != trash_dir or not (entry / "manifest.json").is_file():
        raise OperationError("Élément introuvable dans la corbeille")
    m = json.loads((entry / "manifest.json").read_text(encoding="utf-8"))
    docs = documents_dir(root)
    with lock:
        targets = [check_writable(root, docs / rel) for rel in m["paths"]]
        clash = [t.name for t in targets if t.exists()]
        if clash:
            raise OperationError(f"« {clash[0]} » existe déjà sur la Kindle")
        _check_space(root, _tree_size(entry / "files"))
        placed = []
        try:
            for rel, target in zip(m["paths"], targets):
                target.parent.mkdir(parents=True, exist_ok=True)
                tmp = check_writable(root, target.parent / f"{library.TMP_PREFIX}{uuid.uuid4().hex}.part")
                try:
                    _copy_tree_synced(entry / "files" / rel, tmp)
                    os.replace(tmp, target)
                except BaseException:
                    _remove(tmp)
                    raise
                placed.append(target)
        except BaseException:
            for t in placed:  # on ne laisse pas un livre à moitié restauré
                _remove(t)
            raise
        shutil.rmtree(_io(entry))
    return {"title": m.get("title", "")}


def empty_trash(trash_dir: Path | None = None) -> int:
    """Suppression définitive : uniquement sur le PC, jamais sur la Kindle."""
    trash_dir = Path(trash_dir or default_trash_dir())
    n = 0
    if trash_dir.is_dir():
        for entry in trash_dir.iterdir():
            shutil.rmtree(_io(entry), ignore_errors=True)
            n += 1
    return n
