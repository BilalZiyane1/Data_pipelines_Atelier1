"""Étape 2 : parler à une source (secret, délai maximal, quota)."""
import os
import time
from pathlib import Path
from pipeline.retry import call_with_retry
import requests


def get_secret(name):
    """La clé vient de l'environnement ou du fichier .env, jamais du code."""
    if os.environ.get(name):
        return os.environ[name]
    env_file = Path(".env")
    if env_file.exists():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            key, sep, value = line.partition("=")
            if sep and key.strip() == name:
                return value.strip()
    raise RuntimeError(f"secret {name} introuvable : ajoutez la ligne {name}=... au fichier .env")

class HttpClient:
    def __init__(self, card):
        access = card["access"]
        self.base_url = access["base_url"]
        self.timeout = access.get("timeout_s", 10)
        self.min_interval = access.get("min_interval_s", 0)
        self.headers = {}
        if "secret_name" in access:
            self.headers[access["auth_header"]] = get_secret(access["secret_name"])
        self.last_call = 0.0

    def send(self, path, params=None):
        """Un appel : on respecte le quota, et on ne l'attend jamais plus de timeout secondes."""
        wait = self.min_interval - (time.monotonic() - self.last_call)
        if wait > 0:
            time.sleep(wait)
        self.last_call = time.monotonic()
        return requests.get(self.base_url + path, params=params, headers=self.headers, timeout=self.timeout)
    
    def get(self, path, params=None):
        return call_with_retry(lambda: self.send(path, params))