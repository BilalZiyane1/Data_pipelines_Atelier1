"""L'ossature du pipeline : la même pour les quatre sources."""
from pipeline.client import HttpClient
from pipeline.config import load_card
from pipeline.connectors import CONNECTORS
from pipeline.landing import land_batch, make_batch_id
from pipeline.state import is_already_loaded, load_state, plan_window, record_run, save_state
from pipeline.controls import check_batch, quarantine

import pandas as pd

from pipeline import store
from pipeline.readers import read_file, should_read
from pipeline.landing import batch_files, land_batch, make_batch_id, verify_manifest, purge_old_batches

from datetime import datetime, timezone

import time
from pipeline.monitoring import check_alerts, log_event

from pipeline.monitoring import check_alerts, check_freshness, log_event



def extract(card, start, end, skip):
    """1. EXTRAIRE : le connecteur désigné par la fiche rapporte des octets."""
    client = HttpClient(card)
    connector = CONNECTORS[card["access"]["connector"]]
    return connector(client, card, start, end, skip)

def read_batch(card, folder, batch_id):
    """3. LIRE : on vérifie d'abord l'intégrité du lot, puis on lit chaque fichier."""
    problems = verify_manifest(folder)                    # principe 10
    if problems:
        return pd.DataFrame(), problems                   # lot altéré : rien n'est lu, quarantaine
    frames = []
    for path in batch_files(folder):
        if should_read(card, path):
            try:
                df = read_file(card, path)
            except Exception as exc:
                problems.append(f"lecture impossible de {path.name} : {exc}")
                continue
            df["_source"], df["_batch_id"], df["_file_name"] = card["name"], batch_id, path.name
            frames.append(df)
    return (pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()), problems


def add_metadata(batch, run_date, files):
    """Étape 9 : date d'ingestion, heure de chargement, empreinte du fichier d'origine."""
    sha = {f.name: f.sha256 for f in files}
    batch["_ingest_date"] = pd.Timestamp(run_date)
    batch["_loaded_at"] = pd.Timestamp(datetime.now(timezone.utc).replace(tzinfo=None))
    batch["_file_sha256"] = batch["_file_name"].map(sha)
    return batch


def run_source(name, run_date, full=False):
    """Un lancement du pipeline, pour une source et une date."""
    result = {"source": name, "date": run_date, "batch": "-", "status": "?", "files": 0}
    started, card = time.monotonic(), None
    try:
        card = load_card(name)
        batch_id = make_batch_id(name, run_date)
        result["batch"] = batch_id
        state = load_state(name)
        start, end = plan_window(card, state, run_date, full)
        log_event("batch_started", source=name, batch=batch_id, window=[start, end])
        files = extract(card, start, end, skip=lambda sha: is_already_loaded(state, sha, batch_id))
        record_run(state, run_date, (start, end), files, batch_id)
        save_state(name, state)
        result["files"] = len(files)
        if not files:
            result["status"] = "vide"
            return result
        folder = land_batch(name, run_date, batch_id, files)              # 2. DÉPOSER
        batch, problems = read_batch(card, folder, batch_id)               # 3. LIRE
        result["rows_read"] = len(batch)
        problems += check_batch(batch, card) if len(batch) else []         # 4. CONTRÔLER
        if problems:
            target = quarantine(folder, name, batch_id, problems)
            result.update(status="quarantaine", message=" ; ".join(problems) + f" (voir {target})")
            return result                         # 3. LIRE
        batch = add_metadata(batch, run_date, files)
        con = store.connect()                                              # 5. CHARGER
        result["rows_loaded"] = store.load_batch(con, batch, batch_id)
        con.close()
        result["status"] = "chargé"
    except Exception as exc:          # une source en échec ne doit pas arrêter les autres
        result.update(status="échec", message=f"{type(exc).__name__}: {exc}")
    finally:                                   # registre des lots
        stale = []
        if result["batch"] != "-":
            con = store.connect()
            store.register_batch(con, result)
            if card:
                stale = check_freshness(con, card, run_date, result["batch"])   # principe 8
                retention = card.get("raw", {}).get("retention_days")
                if retention and result["status"] == "chargé":                   # principe 11
                    try:
                        loaded = {r[0] for r in con.execute(
                            "SELECT batch_id FROM ingestion_batches WHERE source = ? AND status = 'chargé'",
                            [name]).fetchall()}
                        for archive in purge_old_batches(name, retention, run_date, loaded):
                            log_event("raw_archived", source=name, archive=str(archive))
                    except Exception as exc:       # le ménage ne doit jamais faire échouer un lot
                        log_event("purge_failed", source=name, error=f"{type(exc).__name__}: {exc}")
            con.close()
        log_event("batch_finished", **result, duration_s=round(time.monotonic() - started, 2))
        result["alerts"] = check_alerts(result, card["schedule"].get("alert_if_empty", True) if card else True) + stale
    return result
