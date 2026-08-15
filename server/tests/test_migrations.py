"""S0 acceptance: Alembic migrations apply cleanly to a fresh DB and reach head.

This guards the 'fresh database auto-migrates' acceptance criterion. It runs
the real Alembic migration chain (not Base.create_all) against a temp SQLite
file and asserts the resulting schema contains the S0 tables.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from sqlalchemy import inspect

SERVER_DIR = Path(__file__).resolve().parents[1]


def test_alembic_upgrade_head_creates_s0_tables(tmp_path: Path):
    db_file = tmp_path / "mig.db"
    url = f"sqlite:///{db_file.as_posix()}"
    # Pass through the full environment (Windows needs SYSTEMROOT, TEMP, etc.)
    # and only override the TrackHarbor-specific variables.
    env = dict(os.environ)
    env.update(
        {
            "TRACKHARBOR_DATABASE_URL": url,
            "TRACKHARBOR_LOG_LEVEL": "WARNING",
        }
    )
    result = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=SERVER_DIR,
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert result.returncode == 0, (
        f"alembic failed:\nSTDOUT:\n{result.stdout}\nSTDERR:\n{result.stderr}"
    )

    from sqlalchemy import create_engine

    eng = create_engine(url)
    tables = set(inspect(eng).get_table_names())
    eng.dispose()
    expected = {"schema_version", "server_identity", "settings", "users", "devices", "jobs"}
    assert expected <= tables, f"missing: {expected - tables}"
    # alembic_version must also exist.
    assert "alembic_version" in tables
