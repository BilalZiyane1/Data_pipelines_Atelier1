"""Principes 1, 5, 10 et 11 : zone brute, dépôt atomique, intégrité, archivage."""
import json
import tarfile
from datetime import date

import pytest

from pipeline import landing
from pipeline.connectors import RawFile
from pipeline.landing import (batch_files, land_batch, make_batch_id, purge_old_batches,
                              verify_manifest)


def sample_files():
    return [RawFile("a.json", b'{"x": 1}', "http://x/a"), RawFile("b.json", b'[3]', "http://x/b")]


def land(day, source="bam", files=None):
    batch_id = make_batch_id(source, day)
    return land_batch(source, day, batch_id, files or sample_files())


# ---------- principe 5 : lot déterministe, dépôt atomique ----------

def test_batch_id_is_deterministic():
    assert make_batch_id("bam", date(2026, 11, 3)) == "bam-20261103"
    assert make_batch_id("bam", date(2026, 11, 3)) == make_batch_id("bam", date(2026, 11, 3))


def test_batch_layout_by_source_and_ingest_date(workdir):
    folder = land(date(2026, 11, 3))
    assert folder == workdir / "raw" / "bam" / "ingest_date=2026-11-03" / "bam-20261103"
    assert sorted(p.name for p in folder.iterdir()) == ["_manifest.json", "a.json", "b.json"]


def test_replaying_a_batch_leaves_a_single_identical_folder(workdir):
    first, second = land(date(2026, 11, 3)), land(date(2026, 11, 3))
    assert first == second
    assert len(list((workdir / "raw" / "bam").iterdir())) == 1
    assert not list((workdir / "raw").rglob(".tmp-*"))          # aucun dossier temporaire oublié
    assert [p.name for p in batch_files(second)] == ["a.json", "b.json"]


def test_replay_with_new_content_replaces_the_batch(workdir):
    land(date(2026, 11, 3))
    folder = land(date(2026, 11, 3), files=[RawFile("a.json", b'{"x": 2}', "http://x/a")])
    assert [p.name for p in batch_files(folder)] == ["a.json"]
    assert verify_manifest(folder) == []


# ---------- principe 1 / 6 : manifeste ----------

def test_manifest_describes_each_file(workdir):
    folder = land(date(2026, 11, 3))
    manifest = json.loads((folder / "_manifest.json").read_text(encoding="utf-8"))
    by_name = {f["name"]: f for f in manifest["files"]}
    assert manifest["source"] == "bam" and manifest["batch_id"] == "bam-20261103"
    assert by_name["a.json"]["size"] == len(b'{"x": 1}')
    assert by_name["a.json"]["sha256"] == sample_files()[0].sha256
    assert by_name["a.json"]["url"] == "http://x/a"


def test_batch_files_excludes_the_manifest(workdir):
    assert all(not p.name.startswith("_") for p in batch_files(land(date(2026, 11, 3))))


# ---------- principe 10 : intégrité ----------

def test_clean_batch_passes_verification(workdir):
    assert verify_manifest(land(date(2026, 11, 3))) == []


def test_altered_file_is_detected_even_if_still_valid_json(workdir):
    folder = land(date(2026, 11, 3))
    with open(folder / "a.json", "ab") as fh:
        fh.write(b" ")                                    # un espace : le JSON reste lisible
    json.loads((folder / "a.json").read_text())           # prouve que le lecteur n'aurait rien vu
    problems = verify_manifest(folder)
    assert len(problems) == 1 and "altéré" in problems[0] and "a.json" in problems[0]


def test_missing_file_is_detected(workdir):
    folder = land(date(2026, 11, 3))
    (folder / "b.json").unlink()
    assert any("absent" in p and "b.json" in p for p in verify_manifest(folder))


def test_unexpected_file_is_detected(workdir):
    folder = land(date(2026, 11, 3))
    (folder / "intrus.json").write_text("x")
    assert any("hors manifeste" in p and "intrus.json" in p for p in verify_manifest(folder))


def test_missing_or_unreadable_manifest_is_reported(workdir):
    folder = land(date(2026, 11, 3))
    (folder / "_manifest.json").write_text("{pas du json")
    assert verify_manifest(folder)[0].startswith("manifeste illisible")
    (folder / "_manifest.json").unlink()
    assert verify_manifest(folder) == ["manifeste absent : _manifest.json"]


def test_read_batch_refuses_an_altered_batch(workdir):
    from pipeline.runner import read_batch
    folder = land(date(2026, 11, 3))
    (folder / "a.json").write_bytes(b"corrompu")
    df, problems = read_batch({}, folder, "bam-20261103")     # la fiche n'est pas utilisée : refus avant lecture
    assert len(df) == 0 and any("altéré" in p for p in problems)


# ---------- principe 11 : cycle de vie de la zone brute ----------

ALL_LOADED = {"bam-20261103", "bam-20261110", "bam-20261120", "bam-20261104", "bam-20261105"}


def test_old_batches_are_archived_and_recent_ones_kept(workdir):
    for day in (date(2026, 11, 3), date(2026, 11, 10), date(2026, 11, 20)):
        land(day)
    archived = purge_old_batches("bam", 15, date(2026, 11, 20), ALL_LOADED)
    assert [a.name for a in archived] == ["ingest_date=2026-11-03.tar.gz"]
    remaining = sorted(p.name for p in (workdir / "raw" / "bam").iterdir())
    assert remaining == ["ingest_date=2026-11-10", "ingest_date=2026-11-20"]


def test_retention_boundary_is_inclusive(workdir):
    land(date(2026, 11, 4))
    land(date(2026, 11, 5))
    purge_old_batches("bam", 15, date(2026, 11, 20), ALL_LOADED)
    remaining = sorted(p.name for p in (workdir / "raw" / "bam").iterdir())
    assert remaining == ["ingest_date=2026-11-05"]            # exactement 15 jours : conservé ; 16 jours : archivé


def test_a_batch_not_loaded_successfully_is_never_purged(workdir):
    land(date(2026, 11, 3))
    assert purge_old_batches("bam", 15, date(2026, 12, 31), set()) == []
    assert (workdir / "raw" / "bam" / "ingest_date=2026-11-03").exists()


def test_purge_without_raw_zone_is_harmless(workdir):
    assert purge_old_batches("bam", 15, date(2026, 11, 20), set()) == []


def test_archive_restores_to_a_verified_batch(workdir):
    land(date(2026, 11, 3))
    (archive,) = purge_old_batches("bam", 15, date(2026, 11, 20), ALL_LOADED)
    restore_to = workdir / "raw" / "bam"
    with tarfile.open(archive) as tar:
        tar.extractall(restore_to, filter="data")
    assert verify_manifest(restore_to / "ingest_date=2026-11-03" / "bam-20261103") == []
