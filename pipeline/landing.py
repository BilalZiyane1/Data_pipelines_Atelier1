"""Étape 5 : un lot déterministe, écrit d'un coup."""
import shutil
from pathlib import Path
import json
import hashlib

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

def verify_manifest(folder):
    """Principe 10 : recalcule l'empreinte de chaque fichier du lot et la compare au manifeste."""
    manifest_path = folder / "_manifest.json"
    if not manifest_path.exists():
        return ["manifeste absent : _manifest.json"]
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        expected = {f["name"]: f["sha256"] for f in manifest["files"]}
    except (ValueError, KeyError, TypeError) as exc:
        return [f"manifeste illisible : {exc}"]
    problems = []
    for name, sha in expected.items():
        path = folder / name
        if not path.is_file():
            problems.append(f"fichier absent du lot : {name}")
        elif hashlib.sha256(path.read_bytes()).hexdigest() != sha:
            problems.append(f"fichier altéré (empreinte différente du manifeste) : {name}")
    for path in batch_files(folder):
        if path.name not in expected:
            problems.append(f"fichier hors manifeste : {path.name}")
    return problems