"""Étape 12 : un journal structuré et des alertes."""
import json
from datetime import datetime, timezone
from pathlib import Path

LOG_DIR = Path("var") / "logs"


def _append(file_name, record):
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    with open(LOG_DIR / file_name, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, ensure_ascii=False, default=str) + "\n")
        
def log_event(event, **fields):
    _append("pipeline.jsonl", {"ts": datetime.now(timezone.utc).isoformat(timespec="seconds"), "event": event, **fields})


def check_alerts(result, alert_if_empty):
    alerts = []
    if result["status"] in ("échec", "quarantaine"):
        alerts.append(f"{result['source']} : lot {result['batch']} en {result['status']}")
    elif result["status"] == "vide" and alert_if_empty:
        alerts.append(f"{result['source']} : rien reçu le {result['date']} alors que la source était attendue")
    for message in alerts:
        _append("alerts.jsonl", {"ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                                 "batch": result["batch"], "message": message})
    return alerts

def check_freshness(con, card, run_date, batch="-"):
    """Principe 8 : alerte si la source n'a rien livré de nouveau depuis trop longtemps."""
    limit = card.get("schedule", {}).get("max_silence_days")
    if limit is None:
        return []
    last_load, first_run = con.execute(
        "SELECT max(run_date) FILTER (WHERE rows_loaded > 0), min(run_date) "
        "FROM ingestion_batches WHERE source = ?", [card["name"]]).fetchone()
    reference = last_load or first_run          # jamais rien chargé : on compte depuis le premier lancement
    if reference is None:
        return []
    silence = (run_date - reference).days
    if silence <= limit:
        return []
    message = (f"{card['name']} : aucune donnée nouvelle depuis le {reference} "
               f"({silence} jours, seuil {limit})")
    _append("alerts.jsonl", {"ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                             "batch": batch, "message": message})
    return [message]