"""Principe 3 : chaque source est interrogée selon son propre calendrier de publication."""
from datetime import date

import pytest

from pipeline.config import load_card
from pipeline.scheduling import days_between, is_due


@pytest.mark.parametrize("source, day, expected", [
    ("bam", date(2026, 11, 5), True),            # jeudi ouvré
    ("bam", date(2026, 11, 6), False),           # Marche verte, férié
    ("bam", date(2026, 11, 7), False),           # samedi
    ("bam", date(2026, 11, 18), False),          # fête de l'Indépendance, férié
    ("bam", date(2026, 12, 25), False),
    ("hcp_cpi", date(2026, 11, 16), True),       # lundi
    ("hcp_cpi", date(2026, 11, 17), False),      # mardi
    ("hcp_note", date(2026, 11, 18), True),      # dans la fenêtre 18-25, jour ouvré
    ("hcp_note", date(2026, 11, 21), False),     # samedi dans la fenêtre
    ("hcp_note", date(2026, 11, 26), False),     # hors fenêtre
    ("worldbank", date(2026, 12, 1), True),
    ("worldbank", date(2026, 12, 2), False),
])
def test_is_due_follows_each_source_calendar(source, day, expected):
    assert is_due(load_card(source), day) is expected


def test_unknown_frequency_is_an_error():
    with pytest.raises(ValueError):
        is_due({"name": "x", "schedule": {"frequency": "quand_on_veut"}}, date(2026, 11, 3))


def test_days_between_is_inclusive():
    days = days_between(date(2026, 11, 2), date(2026, 11, 4))
    assert days == [date(2026, 11, 2), date(2026, 11, 3), date(2026, 11, 4)]
    assert days_between(date(2026, 11, 2), date(2026, 11, 2)) == [date(2026, 11, 2)]
