"""Étape 2 : extraire. Un connecteur rapporte les octets de la source, il ne les lit pas."""
import hashlib
from dataclasses import dataclass
from datetime import date, timedelta




@dataclass
class RawFile:
    name: str
    content: bytes
    url: str

    @property
    def sha256(self):
        return hashlib.sha256(self.content).hexdigest()
def extract_bam(client, card, start, end, skip):
    """Une réponse par jour ouvré et par point d'accès (cours, courbe)."""
    files, day = [], start
    while day <= end:
        if day.weekday() < 5:
            for ep in card["extract"]["endpoints"]:
                r = client.get(ep["path"], {ep["date_param"]: day.isoformat()})
                if r.status_code == 200:          # 204 : jour férié, pas de cotation
                    files.append(RawFile(f"{ep['name']}_{day:%Y%m%d}.json", r.content, r.url))
        day += timedelta(days=1)
    return files

def extract_hcp(client, card, start, end, skip):
    """L'index liste les publications ; on télécharge celles déjà publiées à la date du lancement."""
    index = client.get(card["extract"]["index_path"]).json()
    files = []
    for pub in index["publications"]:
        if date.fromisoformat(pub["published"]) > end:
            continue
        r = client.get(pub["path"])
        raw = RawFile(pub["file"], r.content, r.url)
        if not skip(raw.sha256):                  # étape 3 : fichiers déjà chargés
            files.append(raw)
    return files

def extract_worldbank(client, card, start, end, skip):
    """Toutes les pages de chaque indicateur ; chaque page est gardée telle quelle."""
    ext, files = card["extract"], []
    countries = ";".join(ext["countries"])
    for indicator in ext["indicators"]:
        page = 1
        while True:
            params = {"format": "json", "date": ext["years"], "per_page": card["access"]["per_page"], "page": page}
            r = client.get(f"/v2/country/{countries}/indicator/{indicator}", params)
            files.append(RawFile(f"{indicator}_p{page:03d}.json", r.content, r.url))
            if page >= r.json()[0]["pages"]:
                break
            page += 1
    return files

CONNECTORS = {"bam": extract_bam, "hcp": extract_hcp, "worldbank": extract_worldbank}