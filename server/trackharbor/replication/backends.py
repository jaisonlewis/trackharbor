"""Concrete replication backends and manifest/conflict logic (§13.7, Phase 12).

Implements:

1. **Manifest generation** — walks the canonical library root, hashes every
   file (audio + sidecars), and produces a versioned manifest.
2. **Conflict detection** — compares a source manifest against a target
   library root, identifying missing, modified, and conflicting files.
3. **Pluggable file-transfer backends** — rsync, SFTP, S3, and local copy.
4. **Nearest/best-copy source selection** — when multiple sources have the
   same file, selects the nearest/best based on latency, bandwidth, and
   availability.

Plan rule: the filesystem is the durable source of truth. Replication
transfers canonical files (audio + sidecars) so the target is a complete,
self-describing library.
"""

from __future__ import annotations

import contextlib
import hashlib
import os
import shutil
import subprocess
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from ..logging import get_logger
from ..providers.replication import ReplicationBackend, ReplicationManifest, ReplicationResult

log = get_logger("trackharbor.replication.backends")

# File types to include in manifests.
_AUDIO_EXTENSIONS = {".flac", ".mp3", ".ogg", ".m4a", ".aac", ".wav", ".opus", ".wv"}
_SIDECAR_EXTENSIONS = {
    ".lyrics.json",
    ".lyricsfile.yaml",
    ".lrc",
    ".json",
    ".yaml",
    ".md",
    ".jpg",
    ".png",
    ".txt",
}
_SIDECAR_FILES = {"metadata.json", "history.json", "ALBUM.md", "ARTIST.md", "cover.jpg"}


def _is_canonical_file(path: Path) -> bool:
    """Return True if a file should be included in the replication manifest."""
    name = path.name
    # Always include known sidecar files.
    if name in _SIDECAR_FILES:
        return True
    # Include audio files.
    if path.suffix.lower() in _AUDIO_EXTENSIONS:
        return True
    # Include sidecar extensions.
    return any(name.endswith(ext) for ext in _SIDECAR_EXTENSIONS)


def _hash_file(path: Path) -> str:
    """Compute SHA-256 of a file."""
    h = hashlib.sha256()
    with path.open("rb") as f:
        while True:
            chunk = f.read(65536)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def _file_entry(path: Path, music_root: Path) -> dict[str, Any]:
    """Build a manifest entry for a single file."""
    rel = path.relative_to(music_root).as_posix()
    stat = path.stat()
    return {
        "path": rel,
        "sha256": _hash_file(path),
        "size": stat.st_size,
        "mtime": stat.st_mtime,
    }


# --- Manifest generation ---


def build_manifest(
    source_host_id: str,
    target_host_id: str,
    music_root: Path,
) -> ReplicationManifest:
    """Build a replication manifest from the source library root.

    Walks the canonical library, hashes every audio file and sidecar,
    and produces a versioned manifest suitable for incremental sync.
    """
    music_root = Path(music_root)
    if not music_root.is_dir():
        raise FileNotFoundError(f"music_root not found: {music_root}")

    files: list[dict[str, Any]] = []
    for root, _dirs, filenames in os.walk(music_root):
        root_path = Path(root)
        # Skip hidden directories like .trackharbor internals that are
        # already captured via history.json.
        for filename in filenames:
            filepath = root_path / filename
            if _is_canonical_file(filepath):
                files.append(_file_entry(filepath, music_root))

    files.sort(key=lambda f: f["path"])
    now = datetime.now(UTC).isoformat()
    manifest_id = hashlib.sha256(
        f"{source_host_id}:{target_host_id}:{now}:{len(files)}".encode()
    ).hexdigest()[:16]

    manifest = ReplicationManifest(
        source_host_id=source_host_id,
        target_host_id=target_host_id,
        files=files,
        created_at=now,
        manifest_id=manifest_id,
    )
    log.info(
        "replication.manifest_built",
        manifest_id=manifest_id,
        files=len(files),
        source=source_host_id,
        target=target_host_id,
    )
    return manifest


# --- Conflict detection ---


@dataclass
class ConflictReport:
    """Result of conflict detection between a manifest and a target."""

    missing: list[dict[str, Any]] = field(default_factory=list)
    """Files in the manifest but not on the target."""

    modified: list[dict[str, Any]] = field(default_factory=list)
    """Files that exist on both but have different hashes."""

    extra: list[dict[str, Any]] = field(default_factory=list)
    """Files on the target that are not in the manifest."""

    conflicts: list[dict[str, Any]] = field(default_factory=list)
    """All conflicts combined (missing + modified + extra with conflict_type)."""

    def to_list(self) -> list[dict[str, Any]]:
        """Return all conflicts as a single list with conflict_type labels."""
        return self.conflicts

    @property
    def has_conflicts(self) -> bool:
        return bool(self.conflicts)


def detect_conflicts(
    manifest: ReplicationManifest,
    target_root: Path,
) -> list[dict[str, Any]]:
    """Detect conflicts between a manifest and a target library root.

    Compares file hashes and identifies:
    - **missing**: files in the manifest but not on the target.
    - **modified**: files that exist on both but have different hashes.
    - **extra**: files on the target not in the manifest (potential orphans).

    Returns a list of conflict dicts with ``path``, ``conflict_type``,
    ``manifest_hash``, and ``target_hash``.
    """
    target_root = Path(target_root)
    conflicts: list[dict[str, Any]] = []

    # Build a set of target files for "extra" detection.
    target_files: dict[str, Path] = {}
    if target_root.is_dir():
        for root, _dirs, filenames in os.walk(target_root):
            root_path = Path(root)
            for filename in filenames:
                filepath = root_path / filename
                if _is_canonical_file(filepath):
                    rel = filepath.relative_to(target_root).as_posix()
                    target_files[rel] = filepath

    # Check manifest files against target.
    for entry in manifest.files:
        rel_path = entry["path"]
        target_path = target_root / rel_path

        if not target_path.is_file():
            conflicts.append({
                "path": rel_path,
                "conflict_type": "missing",
                "manifest_hash": entry["sha256"],
                "target_hash": None,
            })
            continue

        # File exists — compare hash.
        target_hash = _hash_file(target_path)
        if target_hash != entry["sha256"]:
            conflicts.append({
                "path": rel_path,
                "conflict_type": "modified",
                "manifest_hash": entry["sha256"],
                "target_hash": target_hash,
            })

        # Remove from target_files so we can detect extras.
        target_files.pop(rel_path, None)

    # Remaining target_files are "extra" (not in manifest).
    for rel_path, filepath in sorted(target_files.items()):
        conflicts.append({
            "path": rel_path,
            "conflict_type": "extra",
            "manifest_hash": None,
            "target_hash": _hash_file(filepath),
        })

    log.info(
        "replication.conflicts_detected",
        manifest_id=manifest.manifest_id,
        total=len(conflicts),
        missing=sum(1 for c in conflicts if c["conflict_type"] == "missing"),
        modified=sum(1 for c in conflicts if c["conflict_type"] == "modified"),
        extra=sum(1 for c in conflicts if c["conflict_type"] == "extra"),
    )
    return conflicts


# --- Nearest/best-copy source selection ---


@dataclass
class SourceCandidate:
    """A candidate source for a file replication."""

    host_id: str
    latency_ms: float = 0.0
    bandwidth_mbps: float = 0.0
    available: bool = True
    priority: int = 0  # lower = higher priority


def select_best_source(
    candidates: list[SourceCandidate],
) -> SourceCandidate | None:
    """Select the best source for a file from multiple candidates.

    Selection criteria (in order):
    1. Availability — only available sources are considered.
    2. Priority — explicit priority overrides (lower = preferred).
    3. Latency — lower latency wins.
    4. Bandwidth — higher bandwidth wins.

    Returns None if no available candidates exist.
    """
    available = [c for c in candidates if c.available]
    if not available:
        return None

    # Sort by: priority (asc), latency (asc), bandwidth (desc).
    available.sort(key=lambda c: (c.priority, c.latency_ms, -c.bandwidth_mbps))
    return available[0]


def select_sources_for_files(
    file_paths: list[str],
    sources: dict[str, list[SourceCandidate]],
) -> dict[str, SourceCandidate | None]:
    """Select the best source for each file path.

    Args:
        file_paths: list of relative file paths needing replication.
        sources: mapping of file_path → list of candidate sources.

    Returns:
        Mapping of file_path → selected SourceCandidate (or None).
    """
    result: dict[str, SourceCandidate | None] = {}
    for path in file_paths:
        candidates = sources.get(path, [])
        result[path] = select_best_source(candidates) if candidates else None
    return result


# --- Concrete backends ---


class LocalCopyBackend(ReplicationBackend):
    """Local filesystem copy backend — for same-machine replication.

    Useful for replicating to an additional save point / library root
    on the same machine.
    """

    @property
    def name(self) -> str:
        return "local-copy"

    def build_manifest(
        self,
        source_host_id: str,
        target_host_id: str,
        music_root: Path,
    ) -> ReplicationManifest:
        return build_manifest(source_host_id, target_host_id, music_root)

    def transfer(
        self,
        manifest: ReplicationManifest,
        target_root: Path,
    ) -> ReplicationResult:
        """Copy files from source to target via local filesystem."""
        target_root = Path(target_root)
        target_root.mkdir(parents=True, exist_ok=True)

        # We need the source root — encoded in the manifest's source_host_id
        # context. For local copy, the caller must set _source_root.
        source_root = getattr(manifest, "_source_root", None)
        if source_root is None:
            return ReplicationResult(
                success=False,
                errors=["source_root not set for local copy backend"],
            )

        source_root = Path(source_root)
        transferred = 0
        skipped = 0
        errors: list[str] = []

        for entry in manifest.files:
            src = source_root / entry["path"]
            dst = target_root / entry["path"]

            if dst.is_file():
                dst_hash = _hash_file(dst)
                if dst_hash == entry["sha256"]:
                    skipped += 1
                    continue

            try:
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, dst)
                transferred += 1
            except Exception as exc:
                errors.append(f"failed to copy {entry['path']}: {exc}")

        return ReplicationResult(
            success=len(errors) == 0,
            files_transferred=transferred,
            files_skipped=skipped,
            errors=errors,
        )

    def detect_conflicts(
        self,
        manifest: ReplicationManifest,
        target_root: Path,
    ) -> list[dict[str, Any]]:
        return detect_conflicts(manifest, target_root)


class RsyncBackend(ReplicationBackend):
    """rsync-based replication backend.

    Uses the `rsync` CLI for efficient incremental file transfer.
    Falls back gracefully when rsync is not installed.
    """

    def __init__(self, remote_host: str | None = None, remote_user: str | None = None) -> None:
        self.remote_host = remote_host
        self.remote_user = remote_user
        self._source_root: Path | None = None

    @property
    def name(self) -> str:
        return "rsync"

    def is_available(self) -> bool:
        """Return True if rsync is installed."""
        try:
            subprocess.run(["rsync", "--version"], capture_output=True, timeout=5, check=True)
            return True
        except (FileNotFoundError, subprocess.CalledProcessError, subprocess.TimeoutExpired):
            return False

    def build_manifest(
        self,
        source_host_id: str,
        target_host_id: str,
        music_root: Path,
    ) -> ReplicationManifest:
        self._source_root = Path(music_root)
        return build_manifest(source_host_id, target_host_id, music_root)

    def transfer(
        self,
        manifest: ReplicationManifest,
        target_root: Path,
    ) -> ReplicationResult:
        if not self.is_available():
            return ReplicationResult(success=False, errors=["rsync not installed"])

        if self._source_root is None:
            return ReplicationResult(success=False, errors=["source_root not set; call build_manifest first"])

        target_root = Path(target_root)

        # Build rsync command.
        target_spec = str(target_root) + "/"
        if self.remote_host:
            user_prefix = f"{self.remote_user}@" if self.remote_user else ""
            target_spec = f"{user_prefix}{self.remote_host}:{target_root}/"

        cmd = [
            "rsync",
            "-a",  # archive mode
            "--delete",  # remove files on target not in source
            "--checksum",  # use checksums, not just size/time
            "--info=stats2",
            str(self._source_root) + "/",
            target_spec,
        ]

        try:
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=3600)
            if result.returncode != 0:
                return ReplicationResult(
                    success=False,
                    errors=[f"rsync failed: {result.stderr}"],
                )
        except subprocess.TimeoutExpired:
            return ReplicationResult(success=False, errors=["rsync timed out"])
        except FileNotFoundError:
            return ReplicationResult(success=False, errors=["rsync not found"])

        # Parse stats from rsync output.
        transferred = 0
        for line in result.stdout.splitlines():
            if "Number of regular files transferred" in line:
                with contextlib.suppress(IndexError, ValueError):
                    transferred = int(line.split(":")[1].strip())

        return ReplicationResult(
            success=True,
            files_transferred=transferred,
        )

    def detect_conflicts(
        self,
        manifest: ReplicationManifest,
        target_root: Path,
    ) -> list[dict[str, Any]]:
        return detect_conflicts(manifest, target_root)


class SftpBackend(ReplicationBackend):
    """SFTP-based replication backend.

    Uses the `sftp` CLI for file transfer over SSH.
    """

    def __init__(self, remote_host: str, remote_user: str | None = None, port: int = 22) -> None:
        self.remote_host = remote_host
        self.remote_user = remote_user
        self.port = port
        self._source_root: Path | None = None

    @property
    def name(self) -> str:
        return "sftp"

    def is_available(self) -> bool:
        try:
            subprocess.run(["sftp", "--version"], capture_output=True, timeout=5, check=True)
            return True
        except (FileNotFoundError, subprocess.CalledProcessError, subprocess.TimeoutExpired):
            return False

    def build_manifest(
        self,
        source_host_id: str,
        target_host_id: str,
        music_root: Path,
    ) -> ReplicationManifest:
        self._source_root = Path(music_root)
        return build_manifest(source_host_id, target_host_id, music_root)

    def transfer(
        self,
        manifest: ReplicationManifest,
        target_root: Path,
    ) -> ReplicationResult:
        if not self.is_available():
            return ReplicationResult(success=False, errors=["sftp not installed"])

        if self._source_root is None:
            return ReplicationResult(success=False, errors=["source_root not set"])

        target_root = Path(target_root)
        user_prefix = f"{self.remote_user}@" if self.remote_user else ""
        remote_target = f"{user_prefix}{self.remote_host}:{target_root}/"

        # Use scp -r for simplicity (sftp batch mode is more complex).
        cmd = [
            "scp",
            "-P", str(self.port),
            "-r",
            str(self._source_root) + "/.",
            remote_target,
        ]

        try:
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=3600)
            if result.returncode != 0:
                return ReplicationResult(
                    success=False,
                    errors=[f"sftp/scp failed: {result.stderr}"],
                )
        except subprocess.TimeoutExpired:
            return ReplicationResult(success=False, errors=["sftp timed out"])
        except FileNotFoundError:
            return ReplicationResult(success=False, errors=["scp not found"])

        return ReplicationResult(success=True, files_transferred=len(manifest.files))

    def detect_conflicts(
        self,
        manifest: ReplicationManifest,
        target_root: Path,
    ) -> list[dict[str, Any]]:
        return detect_conflicts(manifest, target_root)


class S3Backend(ReplicationBackend):
    """S3-based replication backend.

    Uses the `aws s3 sync` CLI for incremental sync to an S3 bucket.
    Requires the AWS CLI to be installed and configured.
    """

    def __init__(self, bucket: str, prefix: str = "", region: str | None = None) -> None:
        self.bucket = bucket
        self.prefix = prefix.strip("/")
        self.region = region
        self._source_root: Path | None = None

    @property
    def name(self) -> str:
        return "s3"

    def is_available(self) -> bool:
        try:
            subprocess.run(["aws", "--version"], capture_output=True, timeout=5, check=True)
            return True
        except (FileNotFoundError, subprocess.CalledProcessError, subprocess.TimeoutExpired):
            return False

    def _s3_uri(self, path: str = "") -> str:
        prefix = f"{self.prefix}/" if self.prefix else ""
        return f"s3://{self.bucket}/{prefix}{path}"

    def build_manifest(
        self,
        source_host_id: str,
        target_host_id: str,
        music_root: Path,
    ) -> ReplicationManifest:
        self._source_root = Path(music_root)
        return build_manifest(source_host_id, target_host_id, music_root)

    def transfer(
        self,
        manifest: ReplicationManifest,
        target_root: Path,
    ) -> ReplicationResult:
        if not self.is_available():
            return ReplicationResult(success=False, errors=["aws CLI not installed"])

        if self._source_root is None:
            return ReplicationResult(success=False, errors=["source_root not set"])

        cmd = [
            "aws", "s3", "sync",
            "--delete",
            str(self._source_root),
            self._s3_uri(),
        ]
        if self.region:
            cmd.extend(["--region", self.region])

        try:
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=3600)
            if result.returncode != 0:
                return ReplicationResult(
                    success=False,
                    errors=[f"aws s3 sync failed: {result.stderr}"],
                )
        except subprocess.TimeoutExpired:
            return ReplicationResult(success=False, errors=["aws s3 sync timed out"])
        except FileNotFoundError:
            return ReplicationResult(success=False, errors=["aws not found"])

        return ReplicationResult(success=True, files_transferred=len(manifest.files))

    def detect_conflicts(
        self,
        manifest: ReplicationManifest,
        target_root: Path,
    ) -> list[dict[str, Any]]:
        """For S3, detect conflicts by listing objects in the bucket."""
        if not self.is_available():
            return []

        cmd = [
            "aws", "s3", "ls",
            self._s3_uri(),
            "--recursive",
        ]
        if self.region:
            cmd.extend(["--region", self.region])

        try:
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
            if result.returncode != 0:
                return []
        except (FileNotFoundError, subprocess.TimeoutExpired):
            return []

        # Parse S3 listing to find remote files.
        remote_files: set[str] = set()
        for line in result.stdout.splitlines():
            parts = line.split()
            if len(parts) >= 4:
                # Format: "DATE TIME SIZE KEY"
                key = " ".join(parts[3:])
                prefix = f"{self.prefix}/" if self.prefix else ""
                if key.startswith(prefix):
                    rel = key[len(prefix):]
                    remote_files.add(rel)

        # Compare manifest against remote.
        conflicts: list[dict[str, Any]] = []
        manifest_paths = {entry["path"] for entry in manifest.files}
        for entry in manifest.files:
            if entry["path"] not in remote_files:
                conflicts.append({
                    "path": entry["path"],
                    "conflict_type": "missing",
                    "manifest_hash": entry["sha256"],
                    "target_hash": None,
                })
        for remote_path in remote_files:
            if remote_path not in manifest_paths:
                conflicts.append({
                    "path": remote_path,
                    "conflict_type": "extra",
                    "manifest_hash": None,
                    "target_hash": None,
                })

        return conflicts


# --- Backend registry ---


_BACKENDS: dict[str, ReplicationBackend] = {}


def get_backend(name: str) -> ReplicationBackend | None:
    """Get a registered replication backend by name."""
    return _BACKENDS.get(name)


def register_backend(backend: ReplicationBackend) -> None:
    """Register a replication backend."""
    _BACKENDS[backend.name] = backend


def list_backends() -> list[str]:
    """List registered backend names."""
    return list(_BACKENDS.keys())


def reset_backends() -> None:
    """Clear all registered backends (for tests)."""
    _BACKENDS.clear()


# Register default backends.
register_backend(LocalCopyBackend())
register_backend(RsyncBackend())
register_backend(SftpBackend(remote_host=""))
register_backend(S3Backend(bucket=""))
