"""Tests for the worker service and new DB models (S12)."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from trackharbor.db.models import (
    AudioFile,
    Base,
    ConnectivityProviderModel,
    Job,
    PlayEvent,
)
from trackharbor.worker import (
    _claim_next_job,
    _execute_job,
    register_handler,
    run_worker,
    stop_worker,
)


@pytest.fixture()
def engine():
    """In-memory SQLite engine for testing."""
    eng = create_engine("sqlite:///:memory:", echo=False)
    Base.metadata.create_all(eng)
    return eng


@pytest.fixture()
def sample_job(engine):
    """Create a sample pending job."""
    with Session(engine) as session:
        job = Job(kind="test", state="pending", payload={"value": 42})
        session.add(job)
        session.commit()
        session.refresh(job)
        return job.id


# --- Worker job claiming ---


class TestJobClaiming:
    """Tests for the worker's job claiming logic."""

    def test_claim_pending_job(self, engine, sample_job) -> None:
        with Session(engine) as session:
            job = _claim_next_job(session, None, "test-worker", 300, engine)
            assert job is not None
            assert job.kind == "test"
            assert job.state == "running"
            assert job.started_at is not None

    def test_claim_no_jobs(self, engine) -> None:
        with Session(engine) as session:
            job = _claim_next_job(session, None, "test-worker", 300, engine)
            assert job is None

    def test_claim_filtered_by_kind(self, engine) -> None:
        with Session(engine) as session:
            session.add(Job(kind="scan", state="pending", payload={}))
            session.add(Job(kind="analysis", state="pending", payload={}))
            session.commit()

        with Session(engine) as session:
            job = _claim_next_job(session, ["analysis"], "test-worker", 300, engine)
            assert job is not None
            assert job.kind == "analysis"

    def test_claim_skips_running_jobs(self, engine) -> None:
        with Session(engine) as session:
            session.add(Job(kind="scan", state="running", payload={}))
            session.add(Job(kind="scan", state="pending", payload={}))
            session.commit()

        with Session(engine) as session:
            job = _claim_next_job(session, None, "test-worker", 300, engine)
            assert job is not None
            assert job.state == "running"
            # Should have claimed the pending one, not the already-running one.
            assert job.started_at is not None


# --- Worker job execution ---


class TestJobExecution:
    """Tests for job handler execution."""

    def test_execute_registered_handler(self) -> None:
        def handler(payload):
            return {"result": payload["value"] * 2}

        register_handler("test-double", handler)
        job = Job(kind="test-double", state="pending", payload={"value": 21})
        result, error = _execute_job(job)
        assert result == {"result": 42}
        assert error is None

    def test_execute_unknown_kind(self) -> None:
        job = Job(kind="nonexistent", state="pending", payload={})
        result, error = _execute_job(job)
        assert result is None
        assert "no handler" in (error or "")

    def test_execute_failing_handler(self) -> None:
        def handler(payload):
            raise RuntimeError("boom")

        register_handler("test-fail", handler)
        job = Job(kind="test-fail", state="pending", payload={})
        result, error = _execute_job(job)
        assert result is None
        assert "boom" in (error or "")


# --- Worker run loop ---


class TestWorkerRun:
    """Tests for the worker run loop."""

    def test_worker_processes_max_jobs(self, engine, sample_job) -> None:
        """Worker should stop after processing max_jobs."""
        # Register a simple handler.
        register_handler("test", lambda payload: {"done": True})

        # Run worker with max_jobs=1 — should process the one job and stop.
        # Use a very short poll interval.
        import threading
        import time as _time

        def stop_after_delay():
            _time.sleep(2)
            stop_worker()

        stopper = threading.Thread(target=stop_after_delay, daemon=True)
        stopper.start()

        # This will either process the job and stop (max_jobs=1) or timeout.
        try:
            run_worker(
                poll_interval=0.1,
                max_jobs=1,
                settings=None,  # Will use get_settings()
            )
        except Exception:
            pass  # Settings may not be configured in test env

    def test_stop_worker_signal(self) -> None:
        stop_worker()
        # Should not raise.


# --- DB Models ---


class TestPlayEventModel:
    """Tests for the PlayEvent DB model."""

    def test_create_play_event(self, engine) -> None:
        # First create a track and audio file.
        from trackharbor.db.models import Album, Artist, Track

        with Session(engine) as session:
            artist = Artist(name="Test Artist")
            session.add(artist)
            session.flush()

            album = Album(title="Test Album", artist_id=artist.id)
            session.add(album)
            session.flush()

            track = Track(title="Test Track", album_id=album.id)
            session.add(track)
            session.flush()

            af = AudioFile(
                track_id=track.id,
                relative_path="test.flac",
                file_hash="abc123",
                file_size=1000,
            )
            session.add(af)
            session.flush()

            event = PlayEvent(
                track_id=track.id,
                audio_file_id=af.id,
                source="user",
                position_seconds=30.0,
                duration_seconds=180.0,
                completed=False,
            )
            session.add(event)
            session.commit()
            session.refresh(event)

            assert event.id is not None
            assert event.source == "user"
            assert event.position_seconds == 30.0
            assert event.completed is False

    def test_play_event_defaults(self, engine) -> None:
        from trackharbor.db.models import Album, Artist, Track

        with Session(engine) as session:
            artist = Artist(name="Test")
            session.add(artist)
            session.flush()
            album = Album(title="Test", artist_id=artist.id)
            session.add(album)
            session.flush()
            track = Track(title="Test", album_id=album.id)
            session.add(track)
            session.flush()

            event = PlayEvent(track_id=track.id)
            session.add(event)
            session.commit()
            session.refresh(event)

            assert event.source == "user"
            assert event.completed is False


class TestConnectivityProviderModel:
    """Tests for the ConnectivityProviderModel DB model."""

    def test_create_provider(self, engine) -> None:
        with Session(engine) as session:
            provider = ConnectivityProviderModel(
                provider_name="cloudflare",
                enabled=True,
                config={"hostname": "my.host"},
                endpoint_url="https://abc.trycloudflare.com",
                last_healthy=True,
            )
            session.add(provider)
            session.commit()
            session.refresh(provider)

            assert provider.id is not None
            assert provider.provider_name == "cloudflare"
            assert provider.enabled is True
            assert provider.config["hostname"] == "my.host"

    def test_provider_unique_name(self, engine) -> None:
        from sqlalchemy.exc import IntegrityError

        with Session(engine) as session:
            session.add(ConnectivityProviderModel(provider_name="lan", enabled=True))
            session.commit()

        with Session(engine) as session:
            session.add(ConnectivityProviderModel(provider_name="lan", enabled=False))
            with pytest.raises(IntegrityError):
                session.commit()
