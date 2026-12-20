"""Étape 1 : charger et valider les fiches des sources."""
import tomllib
from pathlib import Path

SOURCES_DIR = Path("sources")
SERVER_URL = "http://127.0.0.1:8765"
REQUIRED = ["publisher", "dataset", "url", "publication", "format", "license"]


def list_sources():
    return sorted(p.stem for p in SOURCES_DIR.glob("*.toml"))

def load_card(name):
    card = tomllib.loads((SOURCES_DIR / f"{name}.toml").read_text(encoding="utf-8"))
    missing = [k for k in REQUIRED if not card.get("about", {}).get(k)]
    if missing:
        raise ValueError(f"fiche {name} incomplète, champs absents : {', '.join(missing)}")
    card["name"] = name
    if "access" in card:                      # section ajoutée à l'étape 2
        card["access"]["base_url"] = card["access"]["base_url"].replace("{server}", SERVER_URL)
    return card


if __name__ == "__main__":
    for name in list_sources():
        about = load_card(name)["about"]
        print(f"{name:<10} {about['publisher']} : {about['dataset']}")
        print(f"{'':<10} publication : {about['publication']}")
        print(f"{'':<10} format      : {about['format']}")
        print(f"{'':<10} licence     : {about['license']}\n")