"""Principe 1 : les lecteurs travaillent sur le brut et rendent une table « longue » uniforme."""
from datetime import date

import pandas as pd
import pytest

from pipeline.readers import COLUMNS, ascii_fold, french_month, to_frame


@pytest.mark.parametrize("text, expected", [
    ("Février 2026 فبراير", date(2026, 2, 1)),
    ("Décembre 2025", date(2025, 12, 1)),
    ("Août 2026", date(2026, 8, 1)),
    ("Variation (%)", None),
    ("", None),
])
def test_french_month(text, expected):
    assert french_month(text) == expected


def test_ascii_fold_removes_accents():
    assert ascii_fold("Février") == "Fevrier"


def test_to_frame_gives_the_common_long_format():
    df = to_frame([{"series_id": "CPI_01", "period": "2026-01-01", "value": "101,5", "unit": "i"},
                   {"series_id": "CPI_02", "period": "2026-01-01", "value": 102.0, "unit": "i"}])
    assert list(df.columns) == COLUMNS
    assert pd.api.types.is_datetime64_any_dtype(df["period"])
    assert pd.isna(df.loc[0, "value"])             # texte non numérique : devient NaN, le contrôle le signalera
    assert df.loc[1, "value"] == 102.0
