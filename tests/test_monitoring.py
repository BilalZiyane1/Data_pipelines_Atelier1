"""Principe 8 : observabilité. Journal structuré, alertes réactives et détection de silence."""
import json
from datetime import date

import pytest

from pipeline import monitoring, store
from pipeline.monitoring import check_alerts, check_freshness, log_event


def read_jsonl(workdir, name):
    path = workdir / "logs" / name
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()] if path.exists() else []


# ---------- journal et alertes réactives ----------

def test_log_event_writes_one_json_line_per_event(workdir):
    log_event("essai", source="bam", rows=34)
    log_event("autre", source="bam")
    events = read_jsonl(workdir, "pipeline.jsonl")
    assert [e["event"] for e in events] == ["essai", "autre"]
    assert events[0]["rows"] == 34 and "ts" in events[0]


@pytest.mark.parametrize("status, alert_if_empty, expected", [
    ("échec", True, 1),
    ("quarantaine", False, 1),
    ("vide", True, 1),
    ("vide", False, 0),            # un lundi sans nouveauté est normal pour le HCP
    ("chargé", True, 0),
])
def test_check_alerts_rules(workdir, status, alert_if_empty, expected):
    result = {"source": "bam", "batch": "bam-20261123", "status": status, "date": "2026-11-23"}
    assert len(check_alerts(result, alert_if_empty)) == expected
    assert len(read_jsonl(workdir, "alerts.jsonl")) == expected     # l'alerte est aussi écrite dans le fichier


# ---------- fraîcheur : le silence est détecté ----------

BAM = {"name": "bam", "schedule": {"max_silence_days": 5}}


@pytest.fixture
def con(workdir):
    connection = store.connect()
    yield connection
    connection.close()


def register(con, day, status="chargé", rows=10):
    store.register_batch(con, {"batch": f"bam-{day:%Y%m%d}", "source": "bam", "date": day,
                               "status": status, "files": 1 if rows else 0, "rows_read": rows, "rows_loaded": rows})


def test_no_limit_in_the_card_means_no_check(con):
    register(con, date(2026, 1, 1))
    assert check_freshness(con, {"name": "bam", "schedule": {}}, date(2026, 12, 1)) == []


def test_recent_delivery_raises_no_alert(con, workdir):
    register(con, date(2026, 11, 3))
    assert check_freshness(con, BAM, date(2026, 11, 5)) == []
    assert read_jsonl(workdir, "alerts.jsonl") == []


def test_threshold_is_inclusive_then_alerts_one_day_later(con):
    register(con, date(2026, 11, 3))
    assert check_freshness(con, BAM, date(2026, 11, 8)) == []              # 5 jours : toléré
    (message,) = check_freshness(con, BAM, date(2026, 11, 9))              # 6 jours : alerte
    assert "aucune donnée nouvelle depuis le 2026-11-03" in message and "6 jours" in message


def test_long_weekend_with_a_holiday_is_not_an_alert(con):
    register(con, date(2026, 11, 5))                    # jeudi ; le vendredi 6 est férié
    assert check_freshness(con, BAM, date(2026, 11, 9)) == []              # lundi : 4 jours


def test_empty_runs_do_not_reset_the_silence_clock(con):
    register(con, date(2026, 11, 3))
    for day in (4, 5, 6, 9, 10):
        register(con, date(2026, 11, day), status="vide", rows=0)
    assert len(check_freshness(con, BAM, date(2026, 11, 10))) == 1


def test_a_source_that_never_delivered_is_measured_from_its_first_run(con):
    register(con, date(2026, 11, 3), status="vide", rows=0)
    assert check_freshness(con, BAM, date(2026, 11, 5)) == []
    assert len(check_freshness(con, BAM, date(2026, 11, 12))) == 1


def test_silence_alert_is_written_to_the_alert_file(con, workdir):
    register(con, date(2026, 11, 3))
    check_freshness(con, BAM, date(2026, 11, 20), batch="bam-20261120")
    (alert,) = read_jsonl(workdir, "alerts.jsonl")
    assert alert["batch"] == "bam-20261120" and "aucune donnée nouvelle" in alert["message"]


def test_other_sources_are_not_mixed_up(con):
    register(con, date(2026, 11, 3))
    other = {"name": "hcp_cpi", "schedule": {"max_silence_days": 5}}
    assert check_freshness(con, other, date(2026, 11, 20)) == []           # aucun lot hcp_cpi : rien à comparer
