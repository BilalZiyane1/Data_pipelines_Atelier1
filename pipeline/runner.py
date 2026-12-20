"""L'ossature du pipeline : la même pour les quatre sources."""
from pipeline.client import HttpClient
from pipeline.config import load_card
from pipeline.connectors import CONNECTORS
import uuid
from pipeline.state import is_already_loaded, load_state, plan_window, record_run, save_state

def extract(card, start, end, skip):
    """1. EXTRAIRE : le connecteur désigné par la fiche rapporte des octets."""
    client = HttpClient(card)
    connector = CONNECTORS[card["access"]["connector"]]
    return connector(client, card, start, end, skip)

def run_source(name, run_date, full=False):
    """Un lancement du pipeline, pour une source et une date."""
    result = {"source": name, "date": run_date, "batch": "-", "status": "?", "files": 0}
    try:
        card = load_card(name)
        batch_id = f"{name}-{run_date:%Y%m%d}-{uuid.uuid4().hex[:4]}"     # provisoire
        result["batch"] = batch_id
        state = load_state(name)
        start, end = plan_window(card, state, run_date, full)
        files = extract(card, start, end, skip=lambda sha: is_already_loaded(state, sha, batch_id))
        record_run(state, run_date, (start, end), files, batch_id)
        save_state(name, state)
        result.update(files=len(files), status="extrait" if files else "vide")
    except Exception as exc:          # une source en échec ne doit pas arrêter les autres
        result.update(status="échec", message=f"{type(exc).__name__}: {exc}")
    return result