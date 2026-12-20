"""Étape 7 : l'entrepôt DuckDB (var/warehouse.duckdb)."""
from pathlib import Path

import duckdb

DB_PATH = Path("var") / "warehouse.duckdb"

SCHEMA = """
CREATE TABLE IF NOT EXISTS observations (
    _source VARCHAR, series_id VARCHAR, period DATE, value DOUBLE, unit VARCHAR, version INTEGER,
    _batch_id VARCHAR, _file_name VARCHAR, _ingest_date DATE, _loaded_at TIMESTAMP, _file_sha256 VARCHAR
);
CREATE TABLE IF NOT EXISTS ingestion_batches (
    batch_id VARCHAR PRIMARY KEY, source VARCHAR, run_date DATE, status VARCHAR,
    files INTEGER, rows_read INTEGER, rows_loaded INTEGER, finished_at TIMESTAMP, message VARCHAR
);
CREATE OR REPLACE VIEW observations_latest AS
    SELECT * FROM observations
    QUALIFY row_number() OVER (PARTITION BY _source, series_id, period ORDER BY version DESC) = 1;
"""


def connect():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(DB_PATH))
    con.execute(SCHEMA)
    return con

def count(con):
    return con.execute("SELECT count(*) FROM observations").fetchall()[0][0]
def insert_file(con):
    """Étape 10 : une nouvelle version seulement si l'observation est nouvelle ou si sa valeur a changé."""
    con.execute("""
        INSERT INTO observations BY NAME
        SELECT i.*, coalesce(l.version, 0) + 1 AS version
        FROM incoming AS i
        LEFT JOIN observations_latest AS l
               ON l._source = i._source AND l.series_id = i.series_id AND l.period = i.period
        WHERE l.series_id IS NULL OR l.value IS DISTINCT FROM i.value
    """)
        
def load_batch(con, df, batch_id):
    """Idempotent : on supprime le lot puis on le réinsère, dans une seule transaction."""
    before = count(con)
    con.execute("BEGIN TRANSACTION")
    try:
        con.execute("DELETE FROM observations WHERE _batch_id = ?", [batch_id])
        removed = before - count(con)
        for _, part in df.groupby("_file_name", sort=True):   # fichier par fichier, dans l'ordre
            con.register("incoming", part)
            insert_file(con)
            con.unregister("incoming")
        con.execute("COMMIT")
    except Exception:
        con.execute("ROLLBACK")
        raise
    return count(con) - before + removed

def register_batch(con, r):
    """Étape 9 : une ligne par lot, même en échec ; un lot rejoué remplace sa ligne."""
    con.execute("INSERT OR REPLACE INTO ingestion_batches VALUES (?, ?, ?, ?, ?, ?, ?, current_timestamp, ?)",
                [r["batch"], r["source"], r["date"], r["status"], r["files"], r.get("rows_read", 0),
                 r.get("rows_loaded", 0), r.get("message", "")])