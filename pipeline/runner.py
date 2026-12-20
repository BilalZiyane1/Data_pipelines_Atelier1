"""L'ossature du pipeline : la même pour les quatre sources."""
from pipeline.client import HttpClient
from pipeline.config import load_card
from pipeline.connectors import CONNECTORS
from pipeline.landing import land_batch, make_batch_id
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
        batch_id = make_batch_id(name, run_date)
        result["batch"] = batch_id
        state = load_state(name)
        start, end = plan_window(card, state, run_date, full)
        files = extract(card, start, end, skip=lambda sha: is_already_loaded(state, sha, batch_id))
        record_run(state, run_date, (start, end), files, batch_id)
        save_state(name, state)
        result["files"] = len(files)
        if not files:
            result["status"] = "vide"
            return result
        folder = land_batch(name, run_date, batch_id, files)              # 2. DÉPOSER
        result.update(status="déposé", message=f"dans {folder}")
    except Exception as exc:          # une source en échec ne doit pas arrêter les autres
        result.update(status="échec", message=f"{type(exc).__name__}: {exc}")
    return result