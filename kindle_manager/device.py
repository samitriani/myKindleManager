"""Détection de la Kindle branchée, espace disque et éjection."""
from __future__ import annotations

import os
import shutil
import string
import subprocess
from dataclasses import dataclass
from pathlib import Path

NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)

# Début du numéro de série -> modèle (liste volontairement courte : on n'affiche que ce dont on est sûr)
SERIAL_MODELS = {
    "G090": "Kindle Paperwhite 3",
}


@dataclass
class Device:
    root: str
    firmware: str
    model: str = "Kindle"

    def space(self) -> dict:
        u = shutil.disk_usage(self.root)
        return {"total": u.total, "used": u.used, "free": u.free}


def is_kindle(root: str | os.PathLike) -> str | None:
    """Renvoie la version du firmware si `root` est une Kindle, sinon None."""
    root = Path(root)
    version = root / "system" / "version.txt"
    try:
        if not (root / "documents").is_dir() or not version.is_file():
            return None
        text = version.read_text(encoding="utf-8", errors="replace").strip()
    except OSError:
        return None
    return text if text.lower().startswith("kindle") else None


def _usb_model() -> str | None:
    """Lit le numéro de série USB de la Kindle (identifiant fabricant Amazon 1949) pour en déduire le modèle."""
    if os.name != "nt":
        return None
    cmd = ("Get-PnpDevice -PresentOnly | Where-Object { $_.InstanceId -match 'VID_1949' } "
           "| ForEach-Object { ($_.InstanceId -split '\\\\')[-1] }")
    try:
        out = subprocess.run(["powershell", "-NoProfile", "-Command", cmd], capture_output=True,
                             text=True, timeout=8, creationflags=NO_WINDOW).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    for serial in out.split():
        model = SERIAL_MODELS.get(serial[:4].upper())
        if model:
            return model
    return None


_model_cache: dict[str, str] = {}


def find_kindle() -> Device | None:
    roots = []
    if os.name == "nt":
        import ctypes
        k32 = ctypes.windll.kernel32
        k32.SetErrorMode(1)  # pas de fenêtre « insérez un disque » sur les lecteurs vides
        mask = k32.GetLogicalDrives()
        roots = [f"{l}:\\" for i, l in enumerate(string.ascii_uppercase)
                 if mask >> i & 1 and l not in "AB"]
    for root in roots:
        if not os.path.exists(root):
            continue
        fw = is_kindle(root)
        if fw:
            if root not in _model_cache:
                _model_cache[root] = _usb_model() or "Kindle"
            return Device(root=root, firmware=fw, model=_model_cache[root])
    _model_cache.clear()
    return None


def eject(root: str) -> bool:
    """Demande à Windows d'éjecter le lecteur, comme « Éjecter » dans l'Explorateur."""
    drive = root.rstrip("\\")
    cmd = f"(New-Object -ComObject Shell.Application).Namespace(17).ParseName('{drive}').InvokeVerb('Eject')"
    try:
        subprocess.run(["powershell", "-NoProfile", "-Command", cmd], capture_output=True,
                       timeout=20, creationflags=NO_WINDOW)
    except (OSError, subprocess.SubprocessError):
        return False
    return True
