"""Lance le pipeline d'ingestion : python ingest.py --source bam --date 2026-11-03"""
import argparse
from datetime import date

from pipeline.runner import run_source

from pipeline.config import list_sources, load_card
from pipeline.scheduling import days_between, is_due
from pipeline.lock import AlreadyRunning, source_lock
from pipeline.monitoring import log_event


def show(r):
    line = f"{r['source']:<10} {r['date']}  lot {r['batch']:<20} {r['status']:<12} {r['files']:>3} fichier(s)"
    if "rows_read" in r:
        line += f"  {r['rows_read']:>4} lignes lues  {r.get('rows_loaded', 0):>4} ajoutées"
    print(line)
    if r.get("message"):
        print(f"{'':<11}-> {r['message']}")
    for alert in r.get("alerts", []):
        print(f"{'':<11}ALERTE : {alert}")
        
        
def run_locked(name, day, full):
    """Principe 9 : refuse de lancer une source déjà en cours d'exécution."""
    try:
        with source_lock(name):
            return run_source(name, day, full)
    except AlreadyRunning as exc:
        log_event("run_skipped_locked", source=name, date=day, reason=str(exc))
        return {"source": name, "date": day, "batch": "-", "status": "verrouillé",
                "files": 0, "message": str(exc), "alerts": []}
        
        
if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--source")
    parser.add_argument("--date", type=date.fromisoformat)
    parser.add_argument("--from", dest="start", type=date.fromisoformat)
    parser.add_argument("--to", dest="end", type=date.fromisoformat)
    parser.add_argument("--full", action="store_true")
    parser.add_argument("--dry-run", action="store_true", help="affiche le plan sans rien lancer")
    args = parser.parse_args()
    start, end = (args.date, args.date) if args.date else (args.start, args.end)
    cards = {name: load_card(name) for name in list_sources()}
    for day in days_between(start, end):
        for name, card in cards.items():
            if args.source and name != args.source:
                continue
            if not args.source and not is_due(card, day):    # calendrier de publication
                continue
            if args.dry_run:
                print(f"{day}  {day:%a}  {name}")
            else:
                show(run_locked(name, day, args.full))