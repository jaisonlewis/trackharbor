"""Metadata subsystem: identification and correction (plan phase S2).

Matching hierarchy (plan S2):
    fingerprint / disc identity
    → MusicBrainz recording/release
    → existing tags
    → filename/folder
    → optional AI interpretation

AI cannot overwrite a high-confidence deterministic match automatically.
Original tags remain recoverable (tag_snapshots table).
"""
