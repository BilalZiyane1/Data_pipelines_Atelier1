"""Réglages communs : chemins du projet et isolation de tout ce que le pipeline écrit."""
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
os.chdir(ROOT)                      # sources/ et .env sont des chemins relatifs à atelier1
sys.path.insert(0, str(ROOT))


@pytest.fixture
def workdir(tmp_path, monkeypatch):
    """Redirige la zone brute, l'archive, la quarantaine, l'état, l'entrepôt, les journaux
    et les verrous vers un dossier temporaire : les tests ne touchent jamais au vrai var/."""
    from pipeline import controls, landing, lock, monitoring, state, store
    monkeypatch.setattr(landing, "RAW_DIR", tmp_path / "raw")
    monkeypatch.setattr(landing, "ARCHIVE_DIR", tmp_path / "archive")
    monkeypatch.setattr(controls, "QUARANTINE_DIR", tmp_path / "quarantine")
    monkeypatch.setattr(state, "STATE_DIR", tmp_path / "state")
    monkeypatch.setattr(store, "DB_PATH", tmp_path / "warehouse.duckdb")
    monkeypatch.setattr(monitoring, "LOG_DIR", tmp_path / "logs")
    monkeypatch.setattr(lock, "LOCK_DIR", tmp_path / "locks")
    return tmp_path
