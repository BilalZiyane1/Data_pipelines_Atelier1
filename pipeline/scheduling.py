"""Étape 11 : quelles sources lancer quel jour, d'après leur calendrier de publication."""
from datetime import timedelta

WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]


def is_due(card, day):
    s = card["schedule"]
    if s["frequency"] == "business_daily":
        return day.weekday() < 5 and day.isoformat() not in s.get("holidays", [])
    if s["frequency"] == "weekly":
        return day.weekday() == WEEKDAYS.index(s["weekday"])
    if s["frequency"] == "monthly":
        return day.day == s["day"]
    if s["frequency"] == "monthly_window":
        return day.weekday() < 5 and s["first_day"] <= day.day <= s["last_day"]
    raise ValueError(f"{card['name']} : fréquence inconnue {s['frequency']}")

def days_between(start, end):
    return [start + timedelta(days=i) for i in range((end - start).days + 1)]