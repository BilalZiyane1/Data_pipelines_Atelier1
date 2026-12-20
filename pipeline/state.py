"""Étape 3 : la mémoire d'extraction de chaque source (var/state/<source>.json)."""
import json
import os
from datetime import date, timedelta
from pathlib import Path

STATE_DIR = Path("var") / "state"


def load_state(source):
    path = STATE_DIR / f"{source}.json"
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return {"watermark": None, "windows": {}, "files": {}}

def save_state(source, state):
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    tmp = STATE_DIR / f"{source}.tmp"
    tmp.write_text(json.dumps(state, indent=2), encoding="utf-8")
    os.replace(tmp, STATE_DIR / f"{source}.json")

def plan_window(card, state, run_date, full=False):
    """Période à extraire : tout depuis start_date, ou seulement ce qui suit le marqueur."""
    known = state["windows"].get(run_date.isoformat())
    if known:                                   # étape 5 : une date rejouée garde sa fenêtre
        return date.fromisoformat(known[0]), date.fromisoformat(known[1])
    start = date.fromisoformat(card["extract"].get("start_date", run_date.isoformat()))
    if full or card["extract"]["mode"] == "full" or state["watermark"] is None:
        return start, run_date
    return date.fromisoformat(state["watermark"]) + timedelta(days=1), run_date


def is_already_loaded(state, sha256, batch_id):
    """Un fichier déjà chargé par un AUTRE lot est reconnu à son empreinte."""
    owner = state["files"].get(sha256)
    return owner is not None and owner != batch_id

def record_run(state, run_date, window, files, batch_id):
    state["windows"][run_date.isoformat()] = [window[0].isoformat(), window[1].isoformat()]
    if state["watermark"] is None or window[1].isoformat() > state["watermark"]:
        state["watermark"] = window[1].isoformat()
    for f in files:
        state["files"].setdefault(f.sha256, batch_id)