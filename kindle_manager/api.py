"""Fonctions appelées par l'interface (window.pywebview.api.*). Elles renvoient toujours
un dictionnaire {ok: bool, ...} avec un message lisible en cas d'erreur."""
from __future__ import annotations

import functools
import time
import traceback
from pathlib import Path

from . import convert, device, library, operations
from .safety import SafetyError


def _safe(fn):
    @functools.wraps(fn)
    def wrapper(self, *args):
        try:
            return {"ok": True, **(fn(self, *args) or {})}
        except (operations.OperationError, SafetyError) as e:
            return {"ok": False, "error": str(e)}
        except OSError as e:
            name = f" « {Path(str(e.filename)).name} »" if e.filename else ""
            return {"ok": False, "error": f"Erreur d'accès au fichier{name} : {e.strerror or e}"}
        except Exception as e:  # dernier filet : jamais de plantage silencieux
            traceback.print_exc()
            return {"ok": False, "error": f"Erreur inattendue : {e}"}
    return wrapper


class Api:
    def __init__(self, trash_dir=None):
        self._window = None
        self._trash_dir = trash_dir
        self._cleaned_root = None

    def _device(self) -> device.Device:
        dev = device.find_kindle()
        if dev is None:
            raise operations.OperationError("Aucune Kindle branchée")
        if self._cleaned_root != dev.root:
            operations.cleanup_temp(dev.root)
            self._cleaned_root = dev.root
        return dev

    @_safe
    def status(self):
        dev = device.find_kindle()
        if dev is None:
            self._cleaned_root = None
            return {"connected": False, "calibre": bool(convert.find_ebook_convert())}
        return {"connected": True, "drive": dev.root[:2], "model": dev.model, "firmware": dev.firmware,
                "space": dev.space(), "calibre": bool(convert.find_ebook_convert())}

    @_safe
    def list_items(self):
        dev = device.find_kindle()
        items = [i.to_dict() for i in library.scan(dev.root)] if dev else []
        return {"items": items + operations.list_trash(self._trash_dir)}

    @_safe
    def add_files(self, paths):
        root = self._device().root
        done, errors = [], []
        for p in paths or []:
            try:
                done.append(operations.add_file(root, p)["name"])
            except (operations.OperationError, SafetyError, OSError) as e:
                errors.append(str(e))
        return {"added": done, "errors": errors}

    @_safe
    def choose_files(self):
        import webview
        types = ("Livres (*.epub;*.azw3;*.azw;*.mobi;*.prc;*.pdf;*.txt)",)
        paths = self._window.create_file_dialog(webview.FileDialog.OPEN, allow_multiple=True, file_types=types)
        return {"paths": list(paths or [])}

    @_safe
    def delete(self, item_id):
        return operations.move_to_trash(self._device().root, item_id, self._trash_dir)

    @_safe
    def clean_all(self):
        root = self._device().root
        n = 0
        for item in library.scan(root):
            if item.category == "clean":
                operations.move_to_trash(root, item.id, self._trash_dir)
                n += 1
        return {"count": n}

    @_safe
    def restore(self, trash_id):
        return operations.restore(self._device().root, trash_id, self._trash_dir)

    @_safe
    def empty_trash(self):
        return {"count": operations.empty_trash(self._trash_dir)}

    @_safe
    def eject(self):
        dev = self._device()
        with operations.lock:  # attend la fin d'une éventuelle copie
            device.eject(dev.root)
            for _ in range(10):
                if device.find_kindle() is None:
                    break
                time.sleep(0.5)
        if device.find_kindle() is not None:
            raise operations.OperationError(
                "Windows n'a pas pu éjecter la Kindle. Ferme les fenêtres ouvertes sur D: et réessaie.")
        return {}
