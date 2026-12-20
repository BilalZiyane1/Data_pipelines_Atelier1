"""De bout en bout : nécessite le serveur des sources (python serveur/serveur.py dans un autre terminal).
Sans serveur, ces tests sont simplement ignorés."""
from datetime import date

import pytest
import requests

from pipeline.config import SERVER_URL


def server_is_up():
    try:
        requests.get(SERVER_URL, timeout=1)
        return True
    except requests.RequestException:
        return False


pytestmark = [pytest.mark.integration,
              pytest.mark.skipif(not server_is_up(), reason="serveur des sources arrêté")]


def warehouse_count(query):
    from pipeline import store
    con = store.connect()
    try:
        return con.execute(query).fetchone()[0]
    finally:
        con.close()


def test_replaying_a_date_gives_the_same_batch_and_the_same_warehouse(workdir):
    from pipeline.runner import run_source
    first = run_source("bam", date(2026, 11, 3))
    rows_after_first = warehouse_count("SELECT count(*) FROM observations")
    second = run_source("bam", date(2026, 11, 3))
    assert first["status"] == "chargé" and second["status"] == "chargé"
    assert first["batch"] == second["batch"] == "bam-20261103"
    assert warehouse_count("SELECT count(*) FROM observations") == rows_after_first
    assert len(list((workdir / "raw" / "bam").iterdir())) == 1


def test_cpi_revision_is_kept_as_a_new_version_without_duplicates(workdir):
    from pipeline.runner import run_source
    run_source("hcp_cpi", date(2026, 6, 22))
    run_source("hcp_cpi", date(2026, 7, 7))
    assert warehouse_count("SELECT count(*) FROM observations") == 593          # valeurs attendues par le TP
    assert warehouse_count("SELECT count(*) FROM observations_latest") == 592
