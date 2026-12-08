"""Point d'entrée : ouvre la fenêtre de l'application."""
import json
import sys
from pathlib import Path

import webview
from webview.dom import DOMEventHandler

from kindle_manager.api import Api

BASE = Path(getattr(sys, "_MEIPASS", Path(__file__).parent))  # compatible PyInstaller
UI = BASE / "kindle_manager" / "ui" / "index.html"


def bind(window):
    def ignore(_e):
        pass

    def on_drop(e):
        files = (e.get("dataTransfer") or {}).get("files") or []
        paths = [f["pywebviewFullPath"] for f in files if f.get("pywebviewFullPath")]
        if paths:
            window.evaluate_js(f"kmDropped({json.dumps(paths)})")

    doc = window.dom.document
    doc.events.dragenter += DOMEventHandler(ignore, True, True)
    doc.events.dragover += DOMEventHandler(ignore, True, True, debounce=500)
    doc.events.drop += DOMEventHandler(on_drop, True, True)


def main():
    api = Api()
    window = webview.create_window("Kindle Manager", url=str(UI), js_api=api,
                                   width=920, height=760, min_size=(640, 520),
                                   background_color="#161615")  # évite un flash blanc à l'ouverture
    api._window = window
    webview.start(bind, window)


if __name__ == "__main__":
    main()
