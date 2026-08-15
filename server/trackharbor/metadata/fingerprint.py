"""Chromaprint fingerprint generation via fpcalc CLI.

Calls ``fpcalc`` as a subprocess (plan section 2.1, ADR-0002). This is NOT
a Python wrapper dependency — fpcalc is a standalone binary. If fpcalc is
not installed, fingerprinting gracefully degrades to None and the matcher
falls back to existing tags / filename.
"""

from __future__ import annotations

import subprocess
from dataclasses import dataclass
from pathlib import Path

from ..logging import get_logger

log = get_logger("trackharbor.metadata.fingerprint")


@dataclass
class Fingerprint:
    """A Chromaprint fingerprint result."""

    duration: float
    fingerprint: str  # Chromaprint base64 fingerprint string


class FpcalcError(Exception):
    """Raised when fpcalc fails or is not available."""


def is_available() -> bool:
    """Return True if fpcalc is installed and callable."""
    try:
        subprocess.run(["fpcalc", "-version"], capture_output=True, timeout=5, check=True)
        return True
    except (FileNotFoundError, subprocess.CalledProcessError, subprocess.TimeoutExpired):
        return False


def generate_fingerprint(path: Path) -> Fingerprint | None:
    """Generate a Chromaprint fingerprint for ``path``.

    Returns None if fpcalc is not installed (graceful degradation). Raises
    :class:`FpcalcError` if fpcalc is installed but fails on this file.
    """
    cmd = ["fpcalc", "-length", "120", "-json", str(path)]
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=60, check=True)
    except FileNotFoundError:
        log.warning("fpcalc.not_found", path=str(path))
        return None
    except subprocess.TimeoutExpired as exc:
        raise FpcalcError(f"fpcalc timed out on {path}") from exc
    except subprocess.CalledProcessError as exc:
        raise FpcalcError(f"fpcalc failed on {path}: {exc.stderr}") from exc

    import json

    try:
        data = json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        raise FpcalcError(f"fpcalc returned invalid JSON for {path}") from exc

    return Fingerprint(
        duration=float(data["duration"]),
        fingerprint=data["fingerprint"],
    )
