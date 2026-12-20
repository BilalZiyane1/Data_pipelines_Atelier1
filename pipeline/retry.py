"""Étape 4 : relancer les erreurs passagères, arrêter net sur les erreurs définitives."""
import time

import requests

TRANSIENT = {429, 500, 502, 503, 504}


class PermanentError(RuntimeError):
    pass


class RetriesExhausted(RuntimeError):
    pass

def is_transient(error):
    if isinstance(error, (requests.Timeout, requests.ConnectionError)):
        return True
    return isinstance(error, requests.HTTPError) and error.response.status_code in TRANSIENT

def call_with_retry(send, max_attempts=4, base_delay=0.5):
    attempt = 1
    while True:
        try:
            response = send()
            response.raise_for_status()
            return response
        except requests.RequestException as error:
            if not is_transient(error):
                raise PermanentError(f"erreur définitive, pas de relance : {error}") from error
            if attempt >= max_attempts:
                raise RetriesExhausted(f"échec après {attempt} tentatives : {error}") from error
            delay = min(base_delay * 2 ** (attempt - 1), 30)
            retry_after = error.response.headers.get("Retry-After") if error.response is not None else None
            if retry_after and retry_after.isdigit():
                delay = float(retry_after)
            print(f"    tentative {attempt} ratée ({error.__class__.__name__}), nouvel essai dans {delay:.1f} s")
            time.sleep(delay)
            attempt += 1