"""Principes 3 et 5 : extraire seulement le nouveau, rejouer sans changer le résultat."""
from datetime import date

from pipeline import state
from pipeline.connectors import RawFile
from pipeline.state import is_already_loaded, load_state, plan_window, record_run, save_state

INCREMENTAL = {"extract": {"mode": "incremental", "start_date": "2026-11-02"}}
FULL_MODE = {"extract": {"mode": "full", "start_date": "2026-11-02"}}


def new_state():
    return {"watermark": None, "windows": {}, "files": {}}


def test_first_run_starts_at_start_date():
    assert plan_window(INCREMENTAL, new_state(), date(2026, 11, 5)) == (date(2026, 11, 2), date(2026, 11, 5))


def test_next_run_starts_after_the_watermark():
    st = new_state() | {"watermark": "2026-11-05"}
    assert plan_window(INCREMENTAL, st, date(2026, 11, 9)) == (date(2026, 11, 6), date(2026, 11, 9))


def test_full_flag_and_full_mode_ignore_the_watermark():
    st = new_state() | {"watermark": "2026-11-05"}
    assert plan_window(INCREMENTAL, st, date(2026, 11, 9), full=True) == (date(2026, 11, 2), date(2026, 11, 9))
    assert plan_window(FULL_MODE, st, date(2026, 11, 9)) == (date(2026, 11, 2), date(2026, 11, 9))


def test_replayed_date_keeps_its_original_window():
    st = new_state() | {"watermark": "2026-11-05", "windows": {"2026-11-03": ["2026-11-02", "2026-11-03"]}}
    assert plan_window(INCREMENTAL, st, date(2026, 11, 3)) == (date(2026, 11, 2), date(2026, 11, 3))


def test_record_run_advances_watermark_and_stores_window():
    st = new_state()
    record_run(st, date(2026, 11, 5), (date(2026, 11, 2), date(2026, 11, 5)), [], "b1")
    assert st["watermark"] == "2026-11-05"
    assert st["windows"]["2026-11-05"] == ["2026-11-02", "2026-11-05"]


def test_replaying_an_old_date_never_moves_the_watermark_back():
    st = new_state() | {"watermark": "2026-11-09"}
    record_run(st, date(2026, 11, 3), (date(2026, 11, 2), date(2026, 11, 3)), [], "b1")
    assert st["watermark"] == "2026-11-09"


def test_first_batch_owns_a_file_hash():
    f = RawFile("IPC_2026-01.xlsx", b"contenu", "http://x")
    st = new_state()
    record_run(st, date(2026, 6, 22), (date(2026, 6, 22), date(2026, 6, 22)), [f], "b1")
    record_run(st, date(2026, 7, 7), (date(2026, 7, 7), date(2026, 7, 7)), [f], "b2")
    assert st["files"][f.sha256] == "b1"


def test_file_loaded_by_another_batch_is_recognised_by_its_hash():
    f = RawFile("IPC_2026-01.xlsx", b"contenu", "http://x")
    st = new_state() | {"files": {f.sha256: "b1"}}
    assert is_already_loaded(st, f.sha256, "b2") is True       # autre lot : on saute
    assert is_already_loaded(st, f.sha256, "b1") is False      # même lot rejoué : on le retraite
    assert is_already_loaded(st, "inconnu", "b2") is False


def test_corrected_file_has_a_new_hash_and_is_not_skipped():
    old = RawFile("IPC_2026-01.xlsx", b"v1", "http://x")
    corrected = RawFile("IPC_2026-01.xlsx", b"v2", "http://x")   # même nom, contenu corrigé
    st = new_state() | {"files": {old.sha256: "b1"}}
    assert is_already_loaded(st, corrected.sha256, "b2") is False


def test_state_roundtrip_and_default(workdir):
    assert load_state("bam") == new_state()
    st = new_state() | {"watermark": "2026-11-05"}
    save_state("bam", st)
    assert load_state("bam") == st
    assert not list(state.STATE_DIR.glob("*.tmp"))             # écriture atomique : pas de reste
