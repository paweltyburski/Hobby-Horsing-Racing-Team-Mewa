"""Planista: pobierania przerwane w trakcie nie mogą blokować źródła na zawsze."""

from __future__ import annotations

from datetime import timedelta

from data_service import db, scheduler
from data_service.scheduler import Scheduler
from data_service.timeutil import now_utc


def _run(conn, source, started, status="running"):
    run_id = db.start_run(conn, source, started)
    if status != "running":
        db.finish_run(conn, run_id, status=status, finished_at=started, pages=1, records=1, skipped=0)
    return run_id


def test_close_abandoned_runs_marks_all_running(settings):
    conn = db.connect(settings.db_path)
    now = now_utc()
    _run(conn, "wbp", now - timedelta(minutes=5))
    _run(conn, "gdanskpl", now - timedelta(days=1))
    _run(conn, "ug", now - timedelta(hours=2), status="ok")

    assert db.close_abandoned_runs(conn, now) == ["gdanskpl", "wbp"]
    assert db.last_run(conn, "wbp")["status"] == "interrupted"
    assert db.last_run(conn, "wbp")["finished_at"] is not None
    assert db.last_run(conn, "ug")["status"] == "ok"
    assert db.close_abandoned_runs(conn, now) == []
    conn.close()


def test_close_abandoned_runs_older_than(settings):
    conn = db.connect(settings.db_path)
    now = now_utc()
    _run(conn, "nck", now - timedelta(minutes=10))
    _run(conn, "gak", now - timedelta(hours=3))
    assert db.close_abandoned_runs(conn, now, older_than=timedelta(hours=1)) == ["gak"]
    assert db.last_run(conn, "nck")["status"] == "running"
    conn.close()


def test_due_after_interrupted_and_stale_running(settings):
    conn = db.connect(settings.db_path)
    s = Scheduler(settings)
    now = now_utc()
    every = timedelta(hours=6)

    _run(conn, "a", now - timedelta(minutes=5))  # świeże pobieranie w toku: nie dublujemy
    assert not s._due(conn, "a", every)

    _run(conn, "b", now - scheduler.STALE_RUN - timedelta(minutes=1))  # zawieszone: puszczamy ponownie
    assert s._due(conn, "b", every)

    _run(conn, "c", now - timedelta(minutes=5))  # przerwane przy zatrzymaniu serwisu
    db.close_abandoned_runs(conn, now)
    assert s._due(conn, "c", every)
    conn.close()


def test_scheduler_start_closes_abandoned_runs(settings, monkeypatch):
    conn = db.connect(settings.db_path)
    _run(conn, "gr3miasto", now_utc() - timedelta(hours=8))
    conn.close()

    s = Scheduler(settings, interval_s=0.01)
    ran: list[str] = []
    monkeypatch.setattr(scheduler, "all_adapters", lambda: {})
    monkeypatch.setattr(scheduler, "sync_manual_venues", lambda c: (ran.append("venues"), s.stop()))
    s._loop()  # w tym wątku: sprzątanie, potem pętla kończy się od razu (stop)

    conn = db.connect(settings.db_path)
    assert db.last_run(conn, "gr3miasto")["status"] == "interrupted"
    assert ran == ["venues"]
    conn.close()
