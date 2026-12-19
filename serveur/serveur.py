"""Serveur local qui rejoue les quatre sources de l'atelier, sans accès réseau.

Il sert des réponses au même format que les vraies sources :
  /bam/...        API Bank Al-Maghrib (clé d'abonnement, quota, 204 les jours sans cotation)
  /hcp/...        fichiers du HCP (index des publications, Excel, PDF)
  /worldbank/...  API de la Banque mondiale (ouverte, paginée)
  /_faults        pannes simulées, pilotées par la commande `obs fault`
  /_health        état du serveur
"""
from __future__ import annotations

import io
import json
import math
import threading
import time
from collections import defaultdict, deque
from datetime import date, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

DATA = Path(__file__).resolve().parent / "donnees"
VALID_KEYS = {"atelier-inpt-2026"}
BAM_CALLS_PER_SECOND = 4

BAM_401 = {"statusCode": 401, "message": "Access denied due to missing subscription key. Make sure to include subscription key when making requests to an API."}
BAM_401_INVALID = {"statusCode": 401, "message": "Access denied due to invalid subscription key. Make sure to provide a valid key for an active subscription."}


class SourceData:
    """Charge une fois les fichiers de données en mémoire."""

    def __init__(self) -> None:
        self.fx = json.loads((DATA / "bam" / "cours_virement.json").read_text("utf-8"))
        self.curve = json.loads((DATA / "bam" / "courbe_bdt.json").read_text("utf-8"))
        self.worldbank = {p.stem: json.loads(p.read_text("utf-8")) for p in (DATA / "worldbank").glob("*.json")}


class FaultBook:
    """Pannes simulées : une liste de règles {prefix, kind, count, ...}."""

    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.rules: list[dict] = []

    def add(self, rule: dict) -> None:
        with self.lock:
            self.rules.append({"count": 1, **rule})

    def reset(self) -> None:
        with self.lock:
            self.rules.clear()

    def take(self, path: str, kinds: set[str]) -> dict | None:
        with self.lock:
            for rule in self.rules:
                if path.startswith(rule["prefix"]) and rule["kind"] in kinds and rule["count"] != 0:
                    if rule["count"] > 0:
                        rule["count"] -= 1
                    return dict(rule)
        return None

    def snapshot(self) -> list[dict]:
        with self.lock:
            return [dict(r) for r in self.rules]


class RateLimiter:
    """Quota glissant par clé : au plus N appels par seconde (comme Azure API Management)."""

    def __init__(self, per_second: int) -> None:
        self.per_second = per_second
        self.calls: dict[str, deque] = defaultdict(deque)
        self.lock = threading.Lock()

    def allow(self, key: str) -> bool:
        now = time.monotonic()
        with self.lock:
            window = self.calls[key]
            while window and now - window[0] > 1.0:
                window.popleft()
            if len(window) >= self.per_second:
                return False
            window.append(now)
            return True


def truncated_xlsx(raw: bytes, keep: int = 5) -> bytes:
    """Version abîmée d'un fichier Excel : on ne garde que quelques lignes de données."""
    from openpyxl import load_workbook

    wb = load_workbook(io.BytesIO(raw))
    ws = wb.active
    ws.delete_rows(6 + keep, ws.max_row)
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


class Handler(BaseHTTPRequestHandler):
    server_version = "ObservatoireMock/1.0"
    data: SourceData
    faults: FaultBook
    limiter: RateLimiter
    quiet = False

    # ------------------------------------------------------------------ outils
    def log_message(self, fmt: str, *args) -> None:  # noqa: D401
        if not self.quiet:
            print(f"[serveur] {self.command} {unquote(self.path)} -> {args[1] if len(args) > 1 else ''}", flush=True)

    def send(self, status: int, body: bytes = b"", content_type: str = "application/json; charset=utf-8", headers: dict | None = None) -> None:
        self.send_response(status)
        if body or status != 204:
            self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if body and self.command != "HEAD":
            self.wfile.write(body)

    def send_json(self, status: int, payload, headers: dict | None = None) -> None:
        self.send(status, json.dumps(payload, ensure_ascii=False).encode("utf-8"), headers=headers)

    # ------------------------------------------------------------------ routes
    def do_GET(self) -> None:
        url = urlparse(self.path)
        path = unquote(url.path)
        query = {k: v[-1] for k, v in parse_qs(url.query).items()}
        if path == "/_health":
            return self.send_json(200, {"status": "ok", "sources": ["bam", "hcp", "worldbank"]})
        if path == "/_faults":
            return self.send_json(200, self.faults.snapshot())

        fault = self.faults.take(path, {"slow"})
        if fault:
            time.sleep(float(fault.get("seconds", 5)))
        fault = self.faults.take(path, {"status"})
        if fault:
            code = int(fault.get("status", 503))
            if code == 204:
                return self.send(204)
            headers = {"Retry-After": "1"} if code in (429, 503) else None
            return self.send_json(code, {"statusCode": code, "message": f"Panne simulée ({code})"}, headers)

        try:
            if path.startswith("/bam/"):
                return self.route_bam(path[4:], query)
            if path.startswith("/hcp/"):
                return self.route_hcp(path[4:])
            if path.startswith("/worldbank/"):
                return self.route_worldbank(path[10:], query)
        except ValueError as exc:
            return self.send_json(400, {"statusCode": 400, "message": str(exc)})
        return self.send_json(404, {"statusCode": 404, "message": "Resource not found"})

    def do_POST(self) -> None:
        if urlparse(self.path).path != "/_faults":
            return self.send_json(404, {"message": "Resource not found"})
        length = int(self.headers.get("Content-Length", 0))
        rule = json.loads(self.rfile.read(length) or b"{}")
        if rule.get("kind") == "reset":
            self.faults.reset()
        else:
            self.faults.add(rule)
        return self.send_json(200, self.faults.snapshot())

    def do_DELETE(self) -> None:
        self.faults.reset()
        return self.send_json(200, [])

    # ------------------------------------------------------------------ Bank Al-Maghrib
    def route_bam(self, path: str, query: dict) -> None:
        key = self.headers.get("Ocp-Apim-Subscription-Key") or query.get("subscription-key")
        if not key:
            return self.send_json(401, BAM_401, {"WWW-Authenticate": 'AzureApiManagementKey realm="bam",name="Ocp-Apim-Subscription-Key",type="header"'})
        if key not in VALID_KEYS:
            return self.send_json(401, BAM_401_INVALID)
        if not self.limiter.allow(key):
            return self.send_json(429, {"statusCode": 429, "message": "Rate limit is exceeded. Try again in 1 seconds."}, {"Retry-After": "1"})

        if path == "/cours/Version1/api/CoursVirement":
            day = parse_day(query.get("date"))
            rows = self.data.fx.get(day.isoformat())
            if not rows:
                return self.send(204)
            if query.get("libDevise"):
                rows = [r for r in rows if r["libDevise"] == query["libDevise"].upper()]
            return self.send_json(200, rows)
        if path == "/mo/Version1/api/CourbeBDT":
            day = parse_day(query.get("dateCourbe"))
            rows = self.data.curve.get(day.isoformat())
            if not rows:
                return self.send(204)
            return self.send_json(200, rows)
        return self.send_json(404, {"statusCode": 404, "message": "Resource not found"})

    # ------------------------------------------------------------------ HCP
    def route_hcp(self, path: str) -> None:
        target = (DATA / "hcp" / path.lstrip("/")).resolve()
        if not str(target).startswith(str((DATA / "hcp").resolve())) or not target.is_file():
            return self.send_json(404, {"message": "Fichier introuvable"})
        body = target.read_bytes()
        if target.name == "index.json" and self.faults.take("/hcp" + path, {"empty"}):
            index = json.loads(body)
            index["publications"] = []
            body = json.dumps(index, ensure_ascii=False, indent=2).encode("utf-8")
        if target.suffix == ".xlsx" and self.faults.take("/hcp" + path, {"truncate"}):
            body = truncated_xlsx(body)
        types = {".json": "application/json; charset=utf-8", ".pdf": "application/pdf",
                 ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"}
        headers = {"Content-Disposition": f'attachment; filename="{target.name}"'} if target.suffix != ".json" else None
        return self.send(200, body, types.get(target.suffix, "application/octet-stream"), headers)

    # ------------------------------------------------------------------ Banque mondiale
    def route_worldbank(self, path: str, query: dict) -> None:
        # /v2/country/MAR;TUN/indicator/NY.GDP.MKTP.KD.ZG
        parts = path.strip("/").split("/")
        if len(parts) != 5 or parts[0] != "v2" or parts[1] != "country" or parts[3] != "indicator":
            return self.send_json(404, [{"message": [{"id": "120", "key": "Invalid value", "value": "The provided parameter value is not valid"}]}])
        countries = {c.upper() for c in parts[2].split(";")}
        indicator = parts[4]
        source = self.data.worldbank.get(indicator)
        if source is None:
            return self.send_json(200, [{"message": [{"id": "175", "key": "Invalid format", "value": "The indicator was not found. It may have been deleted or archived."}]}])
        meta, records = source
        records = [r for r in records if r["countryiso3code"] in countries]
        if "date" in query and ":" in query["date"]:
            lo, hi = query["date"].split(":")
            records = [r for r in records if lo <= r["date"] <= hi]
        per_page = max(1, min(int(query.get("per_page", 50)), 1000))
        page = max(1, int(query.get("page", 1)))
        pages = max(1, math.ceil(len(records) / per_page))
        chunk = records[(page - 1) * per_page: page * per_page]
        head = {"page": page, "pages": pages, "per_page": per_page, "total": len(records),
                "sourceid": meta.get("sourceid", "2"), "lastupdated": meta.get("lastupdated")}
        return self.send_json(200, [head, chunk])


def parse_day(value: str | None) -> date:
    if not value:
        raise ValueError("Paramètre de date manquant")
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).date()
    except ValueError:
        raise ValueError(f"Date invalide : {value}") from None


def make_server(host: str = "127.0.0.1", port: int = 8765, quiet: bool = False) -> ThreadingHTTPServer:
    handler = type("BoundHandler", (Handler,), {
        "data": SourceData(), "faults": FaultBook(), "limiter": RateLimiter(BAM_CALLS_PER_SECOND), "quiet": quiet,
    })
    server = ThreadingHTTPServer((host, port), handler)
    server.daemon_threads = True
    return server


def start_in_thread(port: int = 0, quiet: bool = True) -> tuple[ThreadingHTTPServer, str]:
    """Démarre le serveur dans un fil d'exécution (utilisé par les vérifications)."""
    server = make_server(port=port, quiet=quiet)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    host, real_port = server.server_address[:2]
    return server, f"http://{host}:{real_port}"


def serve(port: int = 8765) -> None:
    server = make_server(port=port)
    print(f"Serveur des sources prêt sur http://127.0.0.1:{port}   (Ctrl+C pour arrêter)")
    print("  Bank Al-Maghrib : /bam    HCP : /hcp    Banque mondiale : /worldbank")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nServeur arrêté.")
    finally:
        server.server_close()


if __name__ == "__main__":
    serve()
