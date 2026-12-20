"""Principe 9 : un seul lancement à la fois pour une même source."""
import os
from datetime import date

import pytest

from pipeline import lock
from pipeline.lock import AlreadyRunning, source_lock


def test_lock_is_taken_then_released(workdir):
    with source_lock("bam"):
        assert (workdir / "locks" / "bam.lock").exists()
    assert not (workdir / "locks" / "bam.lock").exists()


def test_lock_records_the_owner_pid(workdir):
    with source_lock("bam"):
        assert (workdir / "locks" / "bam.lock").read_text().strip() == str(os.getpid())


def test_second_run_of_the_same_source_is_refused(workdir):
    with source_lock("bam"):
        with pytest.raises(AlreadyRunning) as info:
            with source_lock("bam"):
                pass
        assert "bam" in str(info.value) and str(os.getpid()) in str(info.value)
    with source_lock("bam"):                    # une fois libéré, on peut relancer
        pass


def test_refused_run_does_not_release_the_first_lock(workdir):
    with source_lock("bam"):
        with pytest.raises(AlreadyRunning):
            with source_lock("bam"):
                pass
        assert (workdir / "locks" / "bam.lock").exists()


def test_different_sources_do_not_block_each_other(workdir):
    with source_lock("bam"):
        with source_lock("hcp_cpi"):
            assert len(list((workdir / "locks").iterdir())) == 2


def test_lock_is_released_after_a_crash(workdir):
    with pytest.raises(RuntimeError):
        with source_lock("bam"):
            raise RuntimeError("crash simulé")
    assert not (workdir / "locks" / "bam.lock").exists()


def test_run_locked_skips_a_source_already_running(workdir, monkeypatch):
    import ingest
    monkeypatch.setattr(ingest, "run_source", lambda *a, **k: pytest.fail("ne doit pas être appelé"))
    with source_lock("bam"):
        result = ingest.run_locked("bam", date(2026, 11, 3), False)
    assert result["status"] == "verrouillé" and result["batch"] == "-" and result["files"] == 0
    log = (workdir / "logs" / "pipeline.jsonl").read_text(encoding="utf-8")
    assert "run_skipped_locked" in log


def test_run_locked_runs_normally_when_free(workdir, monkeypatch):
    import ingest
    monkeypatch.setattr(ingest, "run_source", lambda name, day, full: {"source": name, "status": "chargé"})
    assert ingest.run_locked("bam", date(2026, 11, 3), False)["status"] == "chargé"
    assert not (workdir / "locks" / "bam.lock").exists()
