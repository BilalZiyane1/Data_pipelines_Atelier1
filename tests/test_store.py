"""Principes 5 et 6 : chargement idempotent, historique des révisions, registre des lots."""
from datetime import date

import pytest

from pipeline import store
from pipeline.readers import to_frame


def batch(rows, batch_id, file_name="IPC_2026-03.xlsx"):
    df = to_frame([{"series_id": s, "period": p, "value": v, "unit": "i"} for s, p, v in rows])
    df["_source"], df["_batch_id"], df["_file_name"] = "hcp_cpi", batch_id, file_name
    return df


@pytest.fixture
def con(workdir):
    connection = store.connect()
    yield connection
    connection.close()


def test_load_inserts_rows(con):
    n = store.load_batch(con, batch([("CPI_01", "2026-02-01", 137.4), ("CPI_02", "2026-02-01", 100.0)], "b1"), "b1")
    assert n == 2 and store.count(con) == 2


def test_reloading_the_same_batch_changes_nothing(con):
    df = batch([("CPI_01", "2026-02-01", 137.4), ("CPI_02", "2026-02-01", 100.0)], "b1")
    first = store.load_batch(con, df, "b1")
    second = store.load_batch(con, df, "b1")
    assert first == second == 2 and store.count(con) == 2


def test_unchanged_values_are_not_duplicated_by_the_next_publication(con):
    store.load_batch(con, batch([("CPI_01", "2026-02-01", 137.4)], "b1"), "b1")
    added = store.load_batch(con, batch([("CPI_01", "2026-02-01", 137.4)], "b2", "IPC_2026-04.xlsx"), "b2")
    assert added == 0 and store.count(con) == 1


def test_revision_becomes_version_2_and_latest_view_shows_it(con):
    store.load_batch(con, batch([("CPI_01", "2026-02-01", 137.4)], "b1"), "b1")
    store.load_batch(con, batch([("CPI_01", "2026-02-01", 138.1)], "b2", "IPC_2026-04.xlsx"), "b2")
    versions = con.execute("SELECT version, value FROM observations ORDER BY version").fetchall()
    assert versions == [(1, 137.4), (2, 138.1)]
    assert con.execute("SELECT value FROM observations_latest").fetchone()[0] == 138.1


def test_a_late_arriving_old_period_is_simply_new(con):
    store.load_batch(con, batch([("CPI_01", "2026-03-01", 140.0)], "b1"), "b1")
    store.load_batch(con, batch([("CPI_01", "2026-01-01", 136.0)], "b2", "IPC_2026-04.xlsx"), "b2")
    assert con.execute("SELECT count(*) FROM observations_latest").fetchone()[0] == 2
    assert con.execute("SELECT max(version) FROM observations").fetchone()[0] == 1


def test_a_failed_load_is_rolled_back_entirely(con):
    good = batch([("CPI_01", "2026-02-01", 137.4), ("CPI_02", "2026-02-01", 100.0)], "b1")
    store.load_batch(con, good, "b1")
    with pytest.raises(KeyError):
        store.load_batch(con, good.drop(columns=["_file_name"]), "b1")   # échoue après le DELETE
    assert store.count(con) == 2                                          # le ROLLBACK a tout restauré


def test_batch_registry_keeps_one_row_per_batch_and_replay_replaces_it(con):
    result = {"batch": "bam-20261103", "source": "bam", "date": date(2026, 11, 3),
              "status": "échec", "files": 0, "message": "panne"}
    store.register_batch(con, result)
    store.register_batch(con, result | {"status": "chargé", "files": 4, "rows_read": 34, "rows_loaded": 34})
    rows = con.execute("SELECT status, files, rows_loaded FROM ingestion_batches").fetchall()
    assert rows == [("chargé", 4, 34)]
