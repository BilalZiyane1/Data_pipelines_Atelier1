"""Lance le pipeline d'ingestion : python ingest.py --source bam --date 2026-11-03"""
import argparse
from datetime import date

from pipeline.runner import run_source


def show(r):
    line = f"{r['source']:<10} {r['date']}  lot {r['batch']:<20} {r['status']:<12} {r['files']:>3} fichier(s)"
    if "rows_read" in r:
        line += f"  {r['rows_read']:>4} lignes lues  {r.get('rows_loaded', 0):>4} ajoutées"
    print(line)
    if r.get("message"):
        print(f"{'':<11}-> {r['message']}")
    for alert in r.get("alerts", []):
        print(f"{'':<11}ALERTE : {alert}")
        
if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", required=True)
    parser.add_argument("--date", required=True, type=date.fromisoformat)
    parser.add_argument("--full", action="store_true")
    args = parser.parse_args()
    show(run_source(args.source, args.date, args.full))