"""Simule une panne sur le serveur des sources.

    python serveur\panne.py 503 --source bam --count 2     deux réponses 503
    python serveur\panne.py 401 --source bam                une clé refusée
    python serveur\panne.py tronque --source hcp_cpi        un fichier Excel tronqué
    python serveur\panne.py lent --source bam              une réponse qui met 5 s à arriver
    python serveur\panne.py fin                             plus aucune panne
"""
import argparse

import requests

PREFIX = {"bam": "/bam", "hcp_cpi": "/hcp/ipc", "hcp_note": "/hcp/notes", "worldbank": "/worldbank"}

parser = argparse.ArgumentParser()
parser.add_argument("kind", help="code HTTP (503, 401...), tronque, ou fin")
parser.add_argument("--source", default="bam", choices=PREFIX)
parser.add_argument("--count", type=int, default=1, help="nombre de requêtes touchées, -1 pour toutes")
args = parser.parse_args()
if args.kind == "fin":
    rule = {"kind": "reset"}
elif args.kind == "lent":
    rule = {"kind": "slow", "seconds": 5, "prefix": PREFIX[args.source], "count": args.count}
elif args.kind == "tronque":
    rule = {"kind": "truncate", "prefix": PREFIX[args.source], "count": args.count}
else:
    rule = {"kind": "status", "status": int(args.kind), "prefix": PREFIX[args.source], "count": args.count}
active = [r for r in requests.post("http://127.0.0.1:8765/_faults", json=rule, timeout=5).json() if r["count"] != 0]
print("Pannes actives : " + (", ".join(f"{r['kind']} {r.get('status', '')}".strip() + f" sur {r['prefix']}" for r in active) or "aucune"))
