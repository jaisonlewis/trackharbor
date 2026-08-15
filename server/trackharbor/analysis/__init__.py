"""Library analysis subsystem (S9).

Duplicate detection, integrity auditing, and backup/export. None of these
operations perform automatic destructive deletion — duplicate cleanup
quarantines files to a directory outside the canonical library instead.
"""
