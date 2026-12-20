"""Principe 4 : accès résilient. Erreurs passagères relancées, erreurs définitives arrêtées net."""
import pytest
import requests

from pipeline import retry
from pipeline.retry import PermanentError, RetriesExhausted, call_with_retry, is_transient


def make_response(status, headers=None):
    r = requests.Response()
    r.status_code = status
    r.url = "http://test/x"
    if headers:
        r.headers.update(headers)
    return r


def sender(*answers):
    """Faux appel réseau : répond successivement avec ces codes HTTP (ou (code, en-têtes))."""
    queue = iter(answers)
    def send():
        send.calls += 1
        answer = next(queue)
        code, headers = answer if isinstance(answer, tuple) else (answer, None)
        return make_response(code, headers)
    send.calls = 0
    return send


@pytest.fixture
def delays(monkeypatch):
    """Remplace time.sleep : le test est instantané et note les pauses demandées."""
    recorded = []
    monkeypatch.setattr(retry.time, "sleep", recorded.append)
    return recorded


@pytest.mark.parametrize("error, expected", [
    (requests.Timeout(), True),
    (requests.ConnectionError(), True),
    (requests.HTTPError(response=make_response(503)), True),
    (requests.HTTPError(response=make_response(429)), True),
    (requests.HTTPError(response=make_response(401)), False),
    (requests.HTTPError(response=make_response(404)), False),
])
def test_is_transient_classification(error, expected):
    assert is_transient(error) is expected


def test_success_needs_no_retry(delays):
    send = sender(200)
    assert call_with_retry(send).status_code == 200
    assert send.calls == 1 and delays == []


def test_transient_errors_are_retried_with_doubling_delays(delays):
    send = sender(503, 503, 200)
    assert call_with_retry(send).status_code == 200
    assert send.calls == 3
    assert delays == [0.5, 1.0]


def test_permanent_error_stops_at_once(delays):
    send = sender(401, 200)
    with pytest.raises(PermanentError):
        call_with_retry(send)
    assert send.calls == 1 and delays == []


def test_retries_are_capped(delays):
    send = sender(503, 503, 503, 503)
    with pytest.raises(RetriesExhausted):
        call_with_retry(send)
    assert send.calls == 4
    assert delays == [0.5, 1.0, 2.0]


def test_retry_after_header_is_honoured(delays):
    send = sender((429, {"Retry-After": "7"}), 200)
    call_with_retry(send)
    assert delays == [7.0]
