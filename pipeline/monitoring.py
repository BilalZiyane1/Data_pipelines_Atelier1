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