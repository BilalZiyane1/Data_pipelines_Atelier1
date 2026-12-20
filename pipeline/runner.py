"""L'ossature du pipeline : la même pour les quatre sources."""
from pipeline.client import HttpClient
from pipeline.config import load_card
from pipeline.connectors import CONNECTORS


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
        start, end = run_date, run_date
        files = extract(card, start, end, skip=lambda sha: False)
        result.update(files=len(files), status="extrait")
    except Exception as exc:          # une source en échec ne doit pas arrêter les autres
        result.update(status="échec", message=f"{type(exc).__name__}: {exc}")
    return result