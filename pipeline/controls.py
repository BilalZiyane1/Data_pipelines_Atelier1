"""Étape 8 : contrôler chaque lot avant de le charger ; sinon, quarantaine."""
import json
import shutil
from pathlib import Path

import pandas as pd

QUARANTINE_DIR = Path("var") / "quarantine"


def check_batch(df, card):
    problems = []
    for col in ["series_id", "period", "value", "unit"]:
        if col not in df.columns:
            return [f"colonne manquante : {col}"]
    low, high = card["controls"]["min_rows"], card["controls"]["max_rows"]
    if len(df) < low:
        problems.append(f"volume trop faible : {len(df)} lignes, au moins {low} attendues")
    if len(df) > high:
        problems.append(f"volume trop élevé : {len(df)} lignes, au plus {high} attendues")
    if df["value"].isna().any() or not pd.api.types.is_numeric_dtype(df["value"]):
        problems.append("valeurs absentes ou non numériques")
    duplicates = int(df.duplicated(["_file_name", "series_id", "period"]).sum())
    if duplicates:
        problems.append(f"{duplicates} doublons dans un même fichier")
    return problems

def quarantine(folder, source, batch_id, problems):
    """On copie le lot refusé avec ses motifs ; la zone brute reste intacte."""
    target = QUARANTINE_DIR / source / batch_id
    if target.exists():
        shutil.rmtree(target)
    shutil.copytree(folder, target)
    (target / "_reasons.json").write_text(json.dumps(problems, indent=2, ensure_ascii=False), encoding="utf-8")
    return target