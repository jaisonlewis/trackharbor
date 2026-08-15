"""S1 acceptance: ingest API endpoints."""

from __future__ import annotations

import subprocess
import time
from pathlib import Path

import pytest


def _generate_audio(path: Path, codec: str, tags: dict[str, str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "ffmpeg",
        "-y",
        "-v",
        "quiet",
        "-f",
        "lavfi",
        "-i",
        "sine=frequency=440:duration=1",
        "-c:a",
        codec,
    ]
    for key, value in tags.items():
        cmd.extend(["-metadata", f"{key}={value}"])
    cmd.append(str(path))
    subprocess.run(cmd, check=True, capture_output=True)


def _wait_for_scan(client, scan_id: int, timeout: float = 10.0) -> dict:
    """Poll scan status until it's no longer running."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        resp = client.get(f"/api/v1/ingest/scans/{scan_id}")
        body = resp.json()
        if body["state"] not in ("pending", "running"):
            return body
        time.sleep(0.1)
    raise TimeoutError(f"scan {scan_id} did not complete within {timeout}s")


@pytest.fixture
def music_root_with_files(tmp_path: Path) -> Path:
    root = tmp_path / "Music"
    root.mkdir()
    _generate_audio(
        root / "track1.flac",
        "flac",
        tags={
            "artist": "API Artist",
            "album": "API Album",
            "title": "First",
            "track": "1",
            "date": "2020",
        },
    )
    return root


def test_post_scan(client, music_root_with_files: Path):
    resp = client.post("/api/v1/ingest/scan", json={"music_root": str(music_root_with_files)})
    assert resp.status_code == 200
    body = resp.json()
    # Scan now runs in background — returns immediately with running state.
    assert body["scan_run_id"] > 0
    assert body["state"] in ("running", "completed")

    # Wait for it to finish.
    final = _wait_for_scan(client, body["scan_run_id"])
    assert final["state"] == "completed"
    assert final["file_count"] == 1


def test_get_scan_status(client, music_root_with_files: Path):
    scan_resp = client.post("/api/v1/ingest/scan", json={"music_root": str(music_root_with_files)})
    scan_id = scan_resp.json()["scan_run_id"]

    # Wait for completion.
    final = _wait_for_scan(client, scan_id)
    assert final["scan_run_id"] == scan_id
    assert final["state"] == "completed"
    assert final["file_count"] == 1


def test_get_scan_not_found(client):
    resp = client.get("/api/v1/ingest/scans/999999")
    assert resp.status_code == 404


def test_get_manifest(client, music_root_with_files: Path):
    scan_resp = client.post("/api/v1/ingest/scan", json={"music_root": str(music_root_with_files)})
    scan_id = scan_resp.json()["scan_run_id"]
    _wait_for_scan(client, scan_id)

    resp = client.get(f"/api/v1/ingest/scans/{scan_id}/manifest")
    assert resp.status_code == 200
    body = resp.json()
    assert body["file_count"] == 1
    assert len(body["files"]) == 1


def test_commit_dry_run(client, music_root_with_files: Path, monkeypatch):
    # Set the library root to the same dir so commit works (reorganise in place).
    monkeypatch.setenv("TRACKHARBOR_MUSIC_ROOT", str(music_root_with_files))
    from trackharbor.config import reset_settings
    reset_settings()

    scan_resp = client.post("/api/v1/ingest/scan", json={"music_root": str(music_root_with_files)})
    scan_id = scan_resp.json()["scan_run_id"]
    _wait_for_scan(client, scan_id)

    resp = client.post(f"/api/v1/ingest/scans/{scan_id}/commit", json={"dry_run": True})
    assert resp.status_code == 200
    body = resp.json()
    assert body["dry_run"] is True
    assert body["move_count"] == 1
    assert body["skip_count"] == 0

    # File should not have moved.
    assert (music_root_with_files / "track1.flac").exists()


def test_commit_real(client, music_root_with_files: Path, monkeypatch):
    # Set the library root to the same dir so commit works (reorganise in place).
    monkeypatch.setenv("TRACKHARBOR_MUSIC_ROOT", str(music_root_with_files))
    from trackharbor.config import reset_settings
    reset_settings()

    scan_resp = client.post("/api/v1/ingest/scan", json={"music_root": str(music_root_with_files)})
    scan_id = scan_resp.json()["scan_run_id"]
    _wait_for_scan(client, scan_id)

    resp = client.post(f"/api/v1/ingest/scans/{scan_id}/commit", json={"dry_run": False})
    assert resp.status_code == 200
    body = resp.json()
    assert body["dry_run"] is False
    assert body["move_count"] == 1
    assert len(body["sidecars_written"]) == 1

    # File should have moved to canonical path.
    assert (music_root_with_files / "API Artist" / "2020 - API Album" / "01 - First.flac").exists()
    assert not (music_root_with_files / "track1.flac").exists()


def test_scan_without_music_root_returns_400(client):
    # No music_root in request and no TRACKHARBOR_MUSIC_ROOT in settings.
    resp = client.post("/api/v1/ingest/scan", json={})
    assert resp.status_code == 400


def test_scan_nonexistent_dir_returns_404(client, tmp_path: Path):
    resp = client.post("/api/v1/ingest/scan", json={"music_root": str(tmp_path / "nonexistent")})
    assert resp.status_code == 404


def test_commit_scan_not_found(client, monkeypatch, tmp_path: Path):
    # Set a library root so we get past the config check, then test 404.
    monkeypatch.setenv("TRACKHARBOR_MUSIC_ROOT", str(tmp_path))
    from trackharbor.config import reset_settings
    reset_settings()

    resp = client.post("/api/v1/ingest/scans/999999/commit", json={"dry_run": True})
    assert resp.status_code == 404
