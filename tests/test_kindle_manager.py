import hashlib
import os
from collections import namedtuple

import pytest

from kindle_manager import device, library, metadata, operations
from kindle_manager.safety import SafetyError, check_writable, safe_filename

from .conftest import make_mobi


def tree_digest(root):
    """Empreinte de tout le contenu d'un dossier (noms + octets)."""
    h = hashlib.sha256()
    for dirpath, dirs, files in sorted(os.walk(root)):
        dirs.sort()
        for f in sorted(files):
            p = os.path.join(dirpath, f)
            h.update(os.path.relpath(p, root).encode())
            with open(p, "rb") as fh:
                h.update(fh.read())
    return h.hexdigest()


def by_id(root):
    return {i.id: i for i in library.scan(root)}


# ---------- lecture ----------

def test_detects_kindle(kindle, tmp_path):
    assert device.is_kindle(kindle).startswith("Kindle 5.16")
    assert device.is_kindle(tmp_path) is None


def test_scan_groups_books_with_sdr(kindle):
    items = by_id(kindle)
    kfx = items["Lean_ Le guide_B00L2A0BBK.kfx"]
    assert kfx.category == "books"
    assert kfx.title == "Running Lean : le guide" and kfx.author == "Ash Maurya"
    assert kfx.has_sdr and kfx.size == 1000 + 500 + 50 + len(
        (kindle / "documents" / "Lean_ Le guide_B00L2A0BBK.sdr" / "AuthorProfile.profile.B00L2A0BBK.asc").read_bytes())
    assert sorted(kfx.paths) == ["Lean_ Le guide_B00L2A0BBK.kfx", "Lean_ Le guide_B00L2A0BBK.sdr"]

    perso = items["perso.azw3"]
    assert (perso.title, perso.author, perso.fmt) == ("Mon beau livre", "Jeanne Auteur", "AZW3")

    assert items["Impact_B009KWDKVA_sample.kfx"].sample is True
    assert items["clean code.pdf"].has_sdr is False


def test_scan_categories_and_hidden_files(kindle):
    items = by_id(kindle)
    assert items["Fiche 4.sdr"].category == "clean"
    assert items["dictionaries/Oxford.azw"].category == "dict"
    assert items["Hachette EN-FR_B00NM4BPWS.azw"].category == "dict"
    assert not any("Clippings" in i for i in items)
    old = items["Lean_ Le guide (French Edition)_B00L2A0BBK.sdr"]
    assert old.category == "clean" and old.author.startswith("Ancienne version")
    assert items["Fiche 4.sdr"].author.startswith("Notes")


def test_root_dictionary_cannot_be_trashed(kindle, trash):
    with pytest.raises(SafetyError):
        operations.move_to_trash(str(kindle), "Hachette EN-FR_B00NM4BPWS.azw", trash)


def test_title_from_filename():
    assert metadata.title_from_filename("La Méthode_ Comment faire_B00L2A0BBK") == ("La Méthode : Comment faire", "B00L2A0BBK", False)
    assert metadata.title_from_filename("Impact_B009KWDKVA_sample")[2] is True


def test_read_mobi_garbage_is_harmless(tmp_path):
    bad = tmp_path / "x.azw3"
    bad.write_bytes(b"BOOKMOBI" * 3)
    assert metadata.read_mobi(bad) == {}


# ---------- garde-fous ----------

@pytest.mark.parametrize("rel", [
    "system/version.txt", "documents", "documents/dictionaries/Oxford.azw",
    "documents/My Clippings.txt", "documents/../system/x", "voice/x",
])
def test_writes_outside_documents_are_refused(kindle, rel):
    with pytest.raises(SafetyError):
        check_writable(kindle, kindle / rel)


def test_write_outside_kindle_refused(kindle, tmp_path):
    with pytest.raises(SafetyError):
        check_writable(kindle, tmp_path / "ailleurs.txt")


def test_safe_filename():
    assert safe_filename('Titre: "spécial"?.EPUB') == "Titre_ _spécial__.epub"
    assert safe_filename("  .azw3") == "livre.azw3"
    assert len(safe_filename("a" * 400 + ".pdf")) <= 184


def test_dictionary_cannot_be_trashed(kindle, trash):
    with pytest.raises(SafetyError):
        operations.move_to_trash(str(kindle), "dictionaries/Oxford.azw", trash)
    assert (kindle / "documents" / "dictionaries" / "Oxford.azw").exists()


# ---------- ajout ----------

def test_add_file_copies_safely(kindle, tmp_path):
    src = tmp_path / "Nouveau: livre.azw3"
    src.write_bytes(make_mobi("Nouveau", "Moi"))
    res = operations.add_file(str(kindle), src)
    dest = kindle / "documents" / "Nouveau_ livre.azw3"
    assert res["id"] == "Nouveau_ livre.azw3"
    assert dest.read_bytes() == src.read_bytes()
    assert not list((kindle / "documents").glob(".km_tmp_*"))


def test_add_refuses_duplicates_and_unknown_formats(kindle, tmp_path):
    dup = tmp_path / "perso.azw3"
    dup.write_bytes(b"x")
    with pytest.raises(operations.OperationError, match="déjà"):
        operations.add_file(str(kindle), dup)
    odd = tmp_path / "image.png"
    odd.write_bytes(b"x")
    with pytest.raises(operations.OperationError, match="non pris en charge"):
        operations.add_file(str(kindle), odd)


def test_add_refuses_when_kindle_is_full(kindle, tmp_path, monkeypatch):
    Usage = namedtuple("Usage", "total used free")
    monkeypatch.setattr(operations.shutil, "disk_usage", lambda _: Usage(100, 90, 10))
    src = tmp_path / "gros.pdf"
    src.write_bytes(b"x" * 100)
    with pytest.raises(operations.OperationError, match="Pas assez de place"):
        operations.add_file(str(kindle), src)
    assert not (kindle / "documents" / "gros.pdf").exists()


def test_interrupted_copy_leaves_nothing(kindle, tmp_path, monkeypatch):
    src = tmp_path / "coupure.pdf"
    src.write_bytes(b"x" * 100)

    def boom(*_):
        raise OSError("câble débranché")
    monkeypatch.setattr(operations.os, "replace", boom)
    with pytest.raises(OSError):
        operations.add_file(str(kindle), src)
    docs = kindle / "documents"
    assert not (docs / "coupure.pdf").exists() and not list(docs.glob(".km_tmp_*"))


def test_cleanup_temp_removes_leftovers(kindle):
    leftover = kindle / "documents" / ".km_tmp_abc.part"
    leftover.write_bytes(b"x")
    operations.cleanup_temp(str(kindle))
    assert not leftover.exists()


# ---------- corbeille ----------

def test_trash_and_restore_roundtrip(kindle, trash):
    before = tree_digest(kindle)
    res = operations.move_to_trash(str(kindle), "Lean_ Le guide_B00L2A0BBK.kfx", trash)
    docs = kindle / "documents"
    assert not (docs / "Lean_ Le guide_B00L2A0BBK.kfx").exists()
    assert not (docs / "Lean_ Le guide_B00L2A0BBK.sdr").exists()
    listed = operations.list_trash(trash)
    assert listed[0]["title"] == "Running Lean : le guide"

    operations.restore(str(kindle), res["trash_id"], trash)
    assert tree_digest(kindle) == before
    assert operations.list_trash(trash) == []


def test_trash_orphan_and_empty(kindle, trash):
    operations.move_to_trash(str(kindle), "Fiche 4.sdr", trash)
    assert "Fiche 4.sdr" not in by_id(kindle)
    assert operations.empty_trash(trash) == 1
    assert operations.list_trash(trash) == []


def test_restore_refuses_to_overwrite(kindle, trash):
    res = operations.move_to_trash(str(kindle), "clean code.pdf", trash)
    (kindle / "documents" / "clean code.pdf").write_bytes(b"autre version")
    with pytest.raises(operations.OperationError, match="existe déjà"):
        operations.restore(str(kindle), res["trash_id"], trash)
    assert (kindle / "documents" / "clean code.pdf").read_bytes() == b"autre version"


def test_trash_handles_paths_longer_than_260_chars(kindle, trash):
    """Cas réel « La Méthode Running Lean » : des fichiers .sdr aux noms très longs."""
    stem = "La Méthode Running Lean_ Comment transformer votre idée en succès_B00L2A0BBK"
    docs = kindle / "documents"
    (docs / (stem + ".kfx")).write_bytes(b"K" * 100)
    sdr = docs / (stem + ".sdr")
    sdr.mkdir()
    inner = operations._io(sdr / (stem + "c6d05308b17e26c82e4d9995370dc350" + "x" * 60 + ".yjr"))
    inner.write_bytes(b"P" * 10)
    assert len(str(trash / "20261208-000000-abcdef" / "files" / sdr.name / inner.name)) > 260

    before = tree_digest(operations._io(kindle))
    res = operations.move_to_trash(str(kindle), stem + ".kfx", trash)
    assert not (docs / (stem + ".kfx")).exists() and not sdr.exists()
    operations.restore(str(kindle), res["trash_id"], trash)
    assert tree_digest(operations._io(kindle)) == before
    assert operations.empty_trash(trash) == 0


def test_failed_trash_copy_keeps_book_on_kindle(kindle, trash, monkeypatch):
    def boom(*_):
        raise OSError("disque plein")
    monkeypatch.setattr(operations, "_copy_tree_synced", boom)
    with pytest.raises(OSError):
        operations.move_to_trash(str(kindle), "perso.azw3", trash)
    assert (kindle / "documents" / "perso.azw3").exists()
    assert (kindle / "documents" / "perso.sdr").exists()
    assert operations.list_trash(trash) == []
