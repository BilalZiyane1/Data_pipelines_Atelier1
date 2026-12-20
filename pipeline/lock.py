"""Principe 9 : un seul lancement à la fois pour une même source."""
import os
from contextlib import contextmanager
from pathlib import Path

LOCK_DIR = Path("var") / "locks"


class AlreadyRunning(RuntimeError):
    """Un autre lancement de la même source est en cours."""


@contextmanager
def source_lock(source):
    LOCK_DIR.mkdir(parents=True, exist_ok=True)
    path = LOCK_DIR / f"{source}.lock"
    try:
        # création atomique : le système d'exploitation refuse si le fichier existe déjà
        fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        try:
            owner = path.read_text(encoding="utf-8").strip() or "inconnu"
        except OSError:
            owner = "inconnu"
        raise AlreadyRunning(f"{source} est déjà en cours (processus {owner}, verrou {path})") from None
    try:
        os.write(fd, str(os.getpid()).encode())
        yield
    finally:
        os.close(fd)
        path.unlink(missing_ok=True)       # libéré même si le lancement plante