"""Principe 7 : qualité et validation de schéma à l'entrée ; quarantaine des lots refusés."""
import json
import re

import pandas as pd
import pytest

from pipeline.config import load_card
from pipeline.controls import check_batch, quarantine
from pipeline.readers import to_frame

CARD = {"controls": {"min_rows": 2, "max_rows": 5}}
STRICT = {"controls": {"min_rows": 1, "max_rows": 10, "series_pattern": "^CPI_[0-9]{2,4}$",
                       "min_value": 30, "max_value": 530}}


def frame(rows, period="2026-01-01", file_name="f.xlsx"):
    df = to_frame([{"series_id": s, "period": period, "value": v, "unit": "i"} for s, v in rows])
    df["_file_name"] = file_name
    return df


def test_clean_batch_passes():
    assert check_batch(frame([("CPI_01", 100.0), ("CPI_02", 101.0)]), CARD) == []


def test_volume_too_low_and_too_high():
    assert any("volume trop faible" in p for p in check_batch(frame([("CPI_01", 100.0)]), CARD))
    many = [(f"CPI_{i:02d}", 100.0) for i in range(6)]
    assert any("volume trop élevé" in p for p in check_batch(frame(many), CARD))


def test_missing_column_is_reported_first():
    df = frame([("CPI_01", 100.0), ("CPI_02", 101.0)]).drop(columns=["unit"])
    assert check_batch(df, CARD) == ["colonne manquante : unit"]


def test_absent_or_non_numeric_values_are_reported():
    assert any("absentes" in p for p in check_batch(frame([("CPI_01", None), ("CPI_02", 1.0)]), CARD))
    assert any("absentes" in p for p in check_batch(frame([("CPI_01", "n/a"), ("CPI_02", 1.0)]), CARD))


def test_duplicates_in_one_file_are_reported():
    assert any("doublons" in p for p in check_batch(frame([("CPI_01", 1.0), ("CPI_01", 2.0)]), CARD))


def test_unexpected_series_id_is_flagged_as_schema_drift():
    problems = check_batch(frame([("CPI_01", 100.0), ("XYZ", 100.0)]), STRICT)
    assert len(problems) == 1 and "hors format attendu" in problems[0] and "XYZ" in problems[0]


def test_values_outside_the_plausible_range_are_flagged():
    assert any("au-dessus du maximum" in p for p in check_batch(frame([("CPI_01", 12000.0)]), STRICT))
    assert any("sous le minimum" in p for p in check_batch(frame([("CPI_01", 1.0)]), STRICT))


def test_bounds_are_inclusive():
    assert check_batch(frame([("CPI_01", 30.0), ("CPI_02", 530.0)]), STRICT) == []


def test_cards_without_optional_rules_are_not_affected():
    assert check_batch(frame([("anything", 99999.0), ("else", -5.0)]), CARD) == []


def test_text_values_do_not_crash_the_range_check():
    df = frame([("CPI_01", 1.0), ("CPI_02", 2.0)])
    df["value"] = ["a", "b"]                                   # colonne non numérique
    assert any("non numériques" in p for p in check_batch(df, STRICT))


# ---------- les vraies fiches : formats attendus et plages mesurées ----------

VALID_IDS = {
    "bam": ["FX_USD_MAD", "FX_JPY_MAD", "BDT_2026-11-03"],
    "hcp_cpi": ["CPI_TOTAL", "CPI_01", "CPI_011", "CPI_0112"],
    "hcp_note": ["NOTE_DIV_01", "NOTE_DIV_ENSEMBLE", "NOTE_DIV_PRODUITS_NON_ALIMENTAIRES", "NOTE_CITY_BENI_MELLAL"],
    "worldbank": ["WB_FP.CPI.TOTL.ZG_MAR", "WB_BN.CAB.XOKA.GD.ZS_JOR", "WB_NY.GDP.MKTP.KD.ZG_TUR"],
}
INVALID_IDS = {
    "bam": ["USD", "FX_USD", "BDT_20261103"],
    "hcp_cpi": ["CPI_", "CPI_1", "CPI_12345", "cpi_01", "XYZ"],
    "hcp_note": ["NOTE_DIV_1", "note_div_01", "NOTE_CITY_Rabat", "NOTE_REGION_X"],
    "worldbank": ["WB_FP_MAR", "FP.CPI.TOTL.ZG_MAR", "WB_FP.CPI.TOTL.ZG_MA"],
}


@pytest.mark.parametrize("source", sorted(VALID_IDS))
def test_real_card_accepts_known_series_and_rejects_others(source):
    pattern = load_card(source)["controls"]["series_pattern"]
    assert all(re.match(pattern, s) for s in VALID_IDS[source])
    assert not any(re.match(pattern, s) for s in INVALID_IDS[source])


@pytest.mark.parametrize("source, observed_min, observed_max", [
    ("hcp_cpi", 74.1, 261.2),            # plages mesurées dans l'entrepôt de l'atelier
    ("hcp_note", 101.4, 150.5),
    ("bam", 1.2652, 12.2535),
])
def test_real_card_bounds_contain_the_observed_data(source, observed_min, observed_max):
    controls = load_card(source)["controls"]
    assert controls["min_value"] <= observed_min and observed_max <= controls["max_value"]


def test_worldbank_has_no_value_bounds():
    controls = load_card("worldbank")["controls"]
    assert "min_value" not in controls and "max_value" not in controls


# ---------- quarantaine ----------

def test_quarantine_copies_the_batch_with_reasons_and_keeps_the_original(workdir):
    folder = workdir / "raw" / "bam-batch"
    folder.mkdir(parents=True)
    (folder / "a.json").write_text("{}")
    target = quarantine(folder, "bam", "bam-20261103", ["volume trop faible"])
    assert (target / "a.json").exists()
    assert json.loads((target / "_reasons.json").read_text(encoding="utf-8")) == ["volume trop faible"]
    assert (folder / "a.json").exists()                        # la zone brute reste intacte
    quarantine(folder, "bam", "bam-20261103", ["autre motif"])  # rejouer remplace
    assert json.loads((target / "_reasons.json").read_text(encoding="utf-8")) == ["autre motif"]
