"""Ingest subsystem: filesystem scanning, media inspection, and import.

Plan phase S1 — Filesystem Scanner and Canonical Library.

The scanner is strictly read-only: it never modifies input files. The
commit operation (``commit.py``) is the only code that moves files, and
it requires explicit user approval.
"""
