"""Étape 5 : un lot déterministe, écrit d'un coup."""
import shutil
from pathlib import Path
import json

RAW_DIR = Path("var") / "raw"


def make_batch_id(source, run_date):
    return f"{source}-{run_date:%Y%m%d}"

def batch_dir(source, run_date, batch_id):
    return RAW_DIR / source / f"ingest_date={run_date:%Y-%m-%d}" / batch_id

def write_manifest(folder, source, batch_id, files):
    manifest = {"source": source, "batch_id": batch_id,
                "files": [{"name": f.name, "url": f.url, "size": len(f.content), "sha256": f.sha256} for f in files]}
    (folder / "_manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")

def land_batch(source, run_date, batch_id, files):
    """On écrit dans un dossier temporaire, puis on le renomme : tout ou rien."""
    target = batch_dir(source, run_date, batch_id)
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.parent / f".tmp-{batch_id}"
    if tmp.exists():
        shutil.rmtree(tmp)
    tmp.mkdir()
    for f in files:
        (tmp / f.name).write_bytes(f.content)
    write_manifest(tmp, source, batch_id, files)
    if target.exists():
        shutil.rmtree(target)          # rejouer un lot le remplace
    tmp.rename(target)
    return target

def batch_files(folder):
    return sorted(p for p in folder.iterdir() if p.is_file() and not p.name.startswith("_"))