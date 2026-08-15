"""S0 acceptance: fresh database auto-migrates / creates the S0 tables."""

from __future__ import annotations

from sqlalchemy import inspect

from trackharbor.db.models import Device, Job, SchemaVersion, ServerIdentity, Setting, User


def test_all_s0_tables_present(engine):
    insp = inspect(engine)
    tables = set(insp.get_table_names())
    expected = {
        SchemaVersion.__tablename__,
        ServerIdentity.__tablename__,
        Setting.__tablename__,
        User.__tablename__,
        Device.__tablename__,
        Job.__tablename__,
    }
    assert expected <= tables, f"missing tables: {expected - tables}"


def test_can_insert_identity(engine):
    from trackharbor.db.session import get_session

    with get_session(engine) as session:
        ident = ServerIdentity(server_id="th-test", display_name="Test")
        session.add(ident)
        session.flush()
        assert ident.id is not None


def test_job_state_default(engine):
    from trackharbor.db.session import get_session

    with get_session(engine) as session:
        job = Job(kind="ingest.scan", payload={})
        session.add(job)
        session.flush()
        assert job.state == "pending"
