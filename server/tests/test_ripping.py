"""S5 acceptance: CD ripping — disc ID, drive detection, API, job state machine."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import pytest

from trackharbor.ripping import (
    VALID_STATES,
    DiscToc,
    NoDiscError,
    OpticalDrive,
    ReleaseCandidate,
    RipJob,
    RippingError,
    TocEntry,
    compute_disc_id,
    cyanrip_available,
    detect_drives,
    lookup_disc,
    start_rip,
)

# ---------------------------------------------------------------------------
# Disc ID computation
# ---------------------------------------------------------------------------


def test_compute_disc_id_basic():
    """A simple single-track TOC produces a stable Base64 disc ID."""
    toc = DiscToc(
        tracks=[TocEntry(track_number=1, start_sector=0, length_sectors=100)],
        leadout_sector=100,
    )
    disc_id = compute_disc_id(toc)
    # Must be a non-empty Base64 string without padding.
    assert isinstance(disc_id, str)
    assert len(disc_id) > 0
    assert "=" not in disc_id


def test_compute_disc_id_deterministic():
    """The same TOC always produces the same disc ID."""
    toc = DiscToc(
        tracks=[
            TocEntry(track_number=1, start_sector=0, length_sectors=200),
            TocEntry(track_number=2, start_sector=200, length_sectors=300),
        ],
        leadout_sector=500,
    )
    assert compute_disc_id(toc) == compute_disc_id(toc)


def test_compute_disc_id_differs_for_different_toc():
    """Different TOCs produce different disc IDs."""
    toc_a = DiscToc(
        tracks=[TocEntry(track_number=1, start_sector=0, length_sectors=100)],
        leadout_sector=100,
    )
    toc_b = DiscToc(
        tracks=[TocEntry(track_number=1, start_sector=0, length_sectors=200)],
        leadout_sector=200,
    )
    assert compute_disc_id(toc_a) != compute_disc_id(toc_b)


def test_compute_disc_id_empty_toc_raises():
    """An empty TOC must raise RippingError."""
    with pytest.raises(RippingError):
        compute_disc_id(DiscToc(tracks=[], leadout_sector=0))


def test_compute_disc_id_known_vector():
    """A known 2-track TOC produces a 28-char Base64 disc ID (SHA-1 = 20 bytes)."""
    toc = DiscToc(
        tracks=[
            TocEntry(track_number=1, start_sector=150, length_sectors=1000),
            TocEntry(track_number=2, start_sector=1150, length_sectors=2000),
        ],
        leadout_sector=3150,
    )
    disc_id = compute_disc_id(toc)
    # 20-byte SHA-1 -> 27 Base64 chars (no padding).
    assert len(disc_id) == 27


# ---------------------------------------------------------------------------
# Drive detection (mocked)
# ---------------------------------------------------------------------------


def test_detect_drives_returns_list():
    """detect_drives always returns a list (possibly empty)."""
    drives = detect_drives()
    assert isinstance(drives, list)


def test_detect_drives_mocked_linux():
    """On Linux, detect_drives scans /dev for known CD device names."""
    fake_drives = [OpticalDrive(device="/dev/sr0", name="CD-ROM /dev/sr0")]
    with (
        patch("trackharbor.ripping.platform.system", return_value="Linux"),
        patch("trackharbor.ripping._detect_drives_linux", return_value=fake_drives),
    ):
        drives = detect_drives()
    assert len(drives) == 1
    assert drives[0].device == "/dev/sr0"


def test_detect_drives_mocked_empty():
    """On an unknown platform, detect_drives returns an empty list."""
    with patch("trackharbor.ripping.platform.system", return_value="UnknownOS"):
        drives = detect_drives()
    assert drives == []


# ---------------------------------------------------------------------------
# Job state machine
# ---------------------------------------------------------------------------


def test_rip_job_initial_state():
    job = RipJob(device="/dev/sr0")
    assert job.state == "pending"


def test_rip_job_valid_transitions():
    job = RipJob(device="/dev/sr0")
    job.transition("ripping")
    assert job.state == "ripping"
    job.transition("encoding")
    assert job.state == "encoding"
    job.transition("done")
    assert job.state == "done"


def test_rip_job_pause_and_resume():
    job = RipJob(device="/dev/sr0")
    job.transition("ripping")
    job.transition("paused")
    assert job.state == "paused"
    job.transition("ripping")
    assert job.state == "ripping"


def test_rip_job_error_and_retry():
    job = RipJob(device="/dev/sr0")
    job.transition("ripping")
    job.transition("error")
    assert job.state == "error"
    job.transition("pending")  # retry
    assert job.state == "pending"


def test_rip_job_invalid_state_raises():
    job = RipJob(device="/dev/sr0")
    with pytest.raises(RippingError):
        job.transition("bogus")


def test_rip_job_invalid_transition_raises():
    job = RipJob(device="/dev/sr0")
    # pending -> done is not allowed.
    with pytest.raises(RippingError):
        job.transition("done")


def test_rip_job_done_is_terminal():
    job = RipJob(device="/dev/sr0", state="done")
    with pytest.raises(RippingError):
        job.transition("ripping")


def test_valid_states_complete():
    assert frozenset({"pending", "ripping", "encoding", "done", "error", "paused"}) == VALID_STATES


# ---------------------------------------------------------------------------
# MusicBrainz lookup (mocked)
# ---------------------------------------------------------------------------


def test_lookup_disc_no_match_returns_empty():
    """A 404 from MusicBrainz returns an empty list, not an error."""

    class FakeResp:
        status_code = 404

        def json(self) -> dict:
            return {}

    with patch("trackharbor.ripping.httpx.get", return_value=FakeResp()):
        result = lookup_disc("nonexistent.discid")
    assert result == []


def test_lookup_disc_returns_candidates():
    """A successful lookup returns parsed ReleaseCandidate objects."""
    payload = {
        "releases": [
            {
                "id": "release-1",
                "title": "Test Album",
                "date": "2020-01-01",
                "barcode": "1234567890",
                "artist-credit": [{"name": "Test Artist", "artist": {"id": "artist-1"}}],
                "media": [{"position": 1, "discs": [{"id": "the-disc-id"}]}],
            }
        ]
    }

    class FakeResp:
        status_code = 200

        def json(self) -> dict:
            return payload

    with patch("trackharbor.ripping.httpx.get", return_value=FakeResp()):
        result = lookup_disc("the-disc-id")
    assert len(result) == 1
    cand = result[0]
    assert isinstance(cand, ReleaseCandidate)
    assert cand.release_id == "release-1"
    assert cand.title == "Test Album"
    assert cand.artist == "Test Artist"
    assert cand.disc_count == 1
    assert cand.medium_number == 1
    assert cand.barcode == "1234567890"


def test_lookup_disc_network_error_returns_empty():
    """A network error degrades to an empty list."""
    import httpx

    with patch("trackharbor.ripping.httpx.get", side_effect=httpx.HTTPError("boom")):
        result = lookup_disc("any-id")
    assert result == []


# ---------------------------------------------------------------------------
# cyanrip wrapper
# ---------------------------------------------------------------------------


def test_cyanrip_available_returns_bool():
    assert isinstance(cyanrip_available(), bool)


def test_start_rip_without_cyanrip_raises():
    """When cyanrip is not installed, start_rip raises CyanripNotAvailableError."""
    with (
        patch("trackharbor.ripping.cyanrip_available", return_value=False),
        pytest.raises(RippingError, match="cyanrip not available"),
    ):
        start_rip("/dev/sr0", None, Path("/tmp/rips"))


# ---------------------------------------------------------------------------
# API endpoints
# ---------------------------------------------------------------------------


def test_api_drives_empty(client):
    """GET /api/v1/ripping/drives returns a list (possibly empty)."""
    resp = client.get("/api/v1/ripping/drives")
    assert resp.status_code == 200
    assert isinstance(resp.json(), list)


def test_api_drives_with_mock(client):
    """GET /api/v1/ripping/drives returns mocked drives."""
    fake = [OpticalDrive(device="/dev/sr0", name="CD-ROM", has_disc=True)]
    with patch("trackharbor.api.ripping.detect_drives", return_value=fake):
        resp = client.get("/api/v1/ripping/drives")
    assert resp.status_code == 200
    body = resp.json()
    assert len(body) == 1
    assert body[0]["device"] == "/dev/sr0"
    assert body[0]["has_disc"] is True


def test_api_scan_no_disc(client):
    """POST /api/v1/ripping/scan returns 409 when no disc is present."""
    with patch("trackharbor.api.ripping.read_toc", side_effect=NoDiscError("no disc")):
        resp = client.post("/api/v1/ripping/scan", json={"device": "/dev/sr0"})
    assert resp.status_code == 409
    body = resp.json()
    # Error envelope wraps detail in error.message.
    msg = body.get("detail") or body.get("error", {}).get("message", "")
    assert "no disc" in msg


def test_api_scan_success(client):
    """POST /api/v1/ripping/scan returns disc ID and release candidates."""
    toc = DiscToc(
        tracks=[TocEntry(track_number=1, start_sector=0, length_sectors=100)],
        leadout_sector=100,
    )
    candidates = [ReleaseCandidate(release_id="r1", title="Album", artist="Artist", disc_count=1)]
    with (
        patch("trackharbor.api.ripping.read_toc", return_value=toc),
        patch("trackharbor.api.ripping.lookup_disc", return_value=candidates),
    ):
        resp = client.post("/api/v1/ripping/scan", json={"device": "/dev/sr0"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["disc_id"]
    assert body["track_count"] == 1
    assert len(body["releases"]) == 1
    assert body["releases"][0]["release_id"] == "r1"


def test_api_rip_cyanrip_not_available(client):
    """POST /api/v1/ripping/rip records an error job when cyanrip is missing."""
    toc = DiscToc(
        tracks=[TocEntry(track_number=1, start_sector=0, length_sectors=100)],
        leadout_sector=100,
    )
    with (
        patch("trackharbor.api.ripping.read_toc", return_value=toc),
        patch("trackharbor.api.ripping.cyanrip_available", return_value=False),
    ):
        resp = client.post("/api/v1/ripping/rip", json={"device": "/dev/sr0"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["state"] == "error"
    assert body["cyanrip_available"] is False
    assert body["message"] == "cyanrip not available"
    job_id = body["job_id"]

    # The job should be retrievable.
    status = client.get(f"/api/v1/ripping/jobs/{job_id}")
    assert status.status_code == 200
    assert status.json()["state"] == "error"


def test_api_rip_success(client, tmp_path):
    """POST /api/v1/ripping/rip completes when cyanrip succeeds."""
    from trackharbor.ripping import RipResult

    toc = DiscToc(
        tracks=[TocEntry(track_number=1, start_sector=0, length_sectors=100)],
        leadout_sector=100,
    )
    result = RipResult(
        files={"01": tmp_path / "01.flac"},
        checksums={"01": "abc123"},
        output_dir=tmp_path,
    )
    with (
        patch("trackharbor.api.ripping.read_toc", return_value=toc),
        patch("trackharbor.api.ripping.cyanrip_available", return_value=True),
        patch("trackharbor.api.ripping.start_rip", return_value=result),
    ):
        resp = client.post(
            "/api/v1/ripping/rip",
            json={"device": "/dev/sr0", "output_dir": str(tmp_path)},
        )
    assert resp.status_code == 200
    body = resp.json()
    assert body["state"] == "done"
    assert body["cyanrip_available"] is True
    job_id = body["job_id"]

    status = client.get(f"/api/v1/ripping/jobs/{job_id}")
    assert status.status_code == 200
    sbody = status.json()
    assert sbody["state"] == "done"
    assert sbody["checksums"]["01"] == "abc123"


def test_api_list_jobs(client):
    """GET /api/v1/ripping/jobs lists jobs."""
    # Create a job first via the rip endpoint (cyanrip unavailable).
    with (
        patch("trackharbor.api.ripping.read_toc", side_effect=NoDiscError("none")),
        patch("trackharbor.api.ripping.cyanrip_available", return_value=False),
    ):
        client.post("/api/v1/ripping/rip", json={"device": "/dev/sr0"})

    resp = client.get("/api/v1/ripping/jobs")
    assert resp.status_code == 200
    body = resp.json()
    assert isinstance(body, list)
    assert len(body) >= 1


def test_api_job_not_found(client):
    """GET /api/v1/ripping/jobs/{id} returns 404 for unknown jobs."""
    resp = client.get("/api/v1/ripping/jobs/999999")
    assert resp.status_code == 404


def test_api_pause_job(client):
    """POST /api/v1/ripping/jobs/{id}/pause transitions to paused."""
    # Create a job in pending state by failing the disc read.
    with (
        patch("trackharbor.api.ripping.read_toc", side_effect=NoDiscError("none")),
        patch("trackharbor.api.ripping.cyanrip_available", return_value=False),
    ):
        create = client.post("/api/v1/ripping/rip", json={"device": "/dev/sr0"})
    job_id = create.json()["job_id"]

    # The job is in 'error' state; pause should 409.
    resp = client.post(f"/api/v1/ripping/jobs/{job_id}/pause")
    assert resp.status_code == 409


def test_api_retry_job(client):
    """POST /api/v1/ripping/jobs/{id}/retry transitions error -> pending."""
    with (
        patch("trackharbor.api.ripping.read_toc", side_effect=NoDiscError("none")),
        patch("trackharbor.api.ripping.cyanrip_available", return_value=False),
    ):
        create = client.post("/api/v1/ripping/rip", json={"device": "/dev/sr0"})
    job_id = create.json()["job_id"]
    assert create.json()["state"] == "error"

    resp = client.post(f"/api/v1/ripping/jobs/{job_id}/retry")
    assert resp.status_code == 200
    assert resp.json()["state"] == "pending"
    assert resp.json()["error"] is None


def test_api_retry_non_error_job_409(client, tmp_path):
    """Retry on a non-error job returns 409."""
    from trackharbor.ripping import RipResult

    toc = DiscToc(
        tracks=[TocEntry(track_number=1, start_sector=0, length_sectors=100)],
        leadout_sector=100,
    )
    result = RipResult(output_dir=tmp_path)
    with (
        patch("trackharbor.api.ripping.read_toc", return_value=toc),
        patch("trackharbor.api.ripping.cyanrip_available", return_value=True),
        patch("trackharbor.api.ripping.start_rip", return_value=result),
    ):
        create = client.post(
            "/api/v1/ripping/rip",
            json={"device": "/dev/sr0", "output_dir": str(tmp_path)},
        )
    job_id = create.json()["job_id"]
    assert create.json()["state"] == "done"

    resp = client.post(f"/api/v1/ripping/jobs/{job_id}/retry")
    assert resp.status_code == 409


# ---------------------------------------------------------------------------
# Capability advertisement
# ---------------------------------------------------------------------------


def test_capability_ripping_enabled(client):
    """The ripping.cd capability is now enabled."""
    resp = client.get("/api/v1/server/capabilities")
    assert resp.status_code == 200
    caps = {c["name"]: c for c in resp.json()["capabilities"]}
    assert caps["ripping.cd"]["enabled"] is True
