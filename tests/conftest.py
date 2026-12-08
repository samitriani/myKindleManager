import json
import struct
from pathlib import Path

import pytest


def make_mobi(title: str, author: str, cdetype: str = "EBOK", dictionary: bool = False) -> bytes:
    """Construit un petit fichier MOBI valide (en-têtes seulement) pour les tests."""
    def exth_rec(t, v):
        b = v.encode("utf-8")
        return struct.pack(">II", t, 8 + len(b)) + b
    recs = [exth_rec(100, author), exth_rec(503, title), exth_rec(501, cdetype)]
    if dictionary:
        recs += [exth_rec(531, "en"), exth_rec(532, "fr")]
    exth = b"EXTH" + struct.pack(">II", 12 + len(b"".join(recs)), len(recs)) + b"".join(recs)
    hlen = 232
    mobi = bytearray(hlen)
    mobi[0:4] = b"MOBI"
    struct.pack_into(">III", mobi, 4, hlen, 2, 65001)
    struct.pack_into(">I", mobi, 112, 0x40)  # EXTH présent (offset 128 depuis le début du record 0)
    name = b"Nom court"
    name_off = 16 + hlen + len(exth)
    struct.pack_into(">II", mobi, 68, name_off, len(name))
    rec0 = b"\0" * 16 + bytes(mobi) + exth + name
    header = bytearray(78)
    header[0:9] = b"test-book"
    header[60:68] = b"BOOKMOBI"
    struct.pack_into(">H", header, 76, 1)
    r0_off = 78 + 8 + 2
    return bytes(header) + struct.pack(">II", r0_off, 0) + b"\0\0" + rec0


@pytest.fixture
def kindle(tmp_path) -> Path:
    root = tmp_path / "kindle"
    (root / "system").mkdir(parents=True)
    (root / "system" / "version.txt").write_text("Kindle 5.16.2.1.1 (409747 002)")
    docs = root / "documents"
    docs.mkdir()
    # Livre Amazon KFX avec son .sdr (qui contient une partie du livre)
    (docs / "Lean_ Le guide_B00L2A0BBK.kfx").write_bytes(b"K" * 1000)
    sdr = docs / "Lean_ Le guide_B00L2A0BBK.sdr"
    (sdr / "assets").mkdir(parents=True)
    (sdr / "assets" / "metadata.kfx").write_bytes(b"M" * 500)
    (sdr / "position.yjr").write_bytes(b"P" * 50)
    (sdr / "AuthorProfile.profile.B00L2A0BBK.asc").write_text(json.dumps(
        {"u": [{"n": "Ash Maurya"}], "o": [{"a": "B00L2A0BBK", "t": "Running Lean : le guide"}]}), encoding="utf-8")
    # Livre ajouté à la main, avec métadonnées internes
    (docs / "perso.azw3").write_bytes(make_mobi("Mon beau livre", "Jeanne Auteur"))
    (docs / "perso.sdr").mkdir()
    (docs / "perso.sdr" / "perso.azw3r").write_bytes(b"R" * 20)
    # Extrait, PDF sans .sdr, notes orphelines, fichier protégé
    (docs / "Impact_B009KWDKVA_sample.kfx").write_bytes(b"S" * 100)
    (docs / "clean code.pdf").write_bytes(b"%PDF" + b"x" * 300)
    (docs / "Fiche 4.sdr").mkdir()
    (docs / "Fiche 4.sdr" / "notes.yjr").write_bytes(b"N" * 30)
    (docs / "My Clippings.txt").write_text("surlignages")
    (docs / "My Clippings.sdr").mkdir()
    # Dictionnaire rangé avec les livres (reconnu à son en-tête)
    (docs / "Hachette EN-FR_B00NM4BPWS.azw").write_bytes(make_mobi("Hachette", "Synapse", dictionary=True))
    # Ancien .sdr d'un livre toujours présent sous un autre nom
    (docs / "Lean_ Le guide (French Edition)_B00L2A0BBK.sdr").mkdir()
    # Dictionnaire protégé
    (docs / "dictionaries").mkdir()
    (docs / "dictionaries" / "Oxford.azw").write_bytes(make_mobi("Oxford Dictionary", "Oxford"))
    return root


@pytest.fixture
def trash(tmp_path) -> Path:
    return tmp_path / "corbeille"
