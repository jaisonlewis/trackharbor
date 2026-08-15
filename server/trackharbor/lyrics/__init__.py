"""Lyrics subsystem: TrackHarbor-owned lyrics sidecars.

Plan phase S4. Uses a TrackHarbor-owned schema ``trackharbor.lyrics/1``
for the canonical in-memory representation. Three sidecar formats are
written beside every audio file:

- ``*.lyrics.json`` — TrackHarbor canonical JSON (in-memory schema mirror).
- ``*.lyricsfile.yaml`` — Lyricsfile 1.0, the project document's "preferred
  rich master" (§5.1, §8.1).
- ``*.lrc`` — portable synchronized-lyrics compatibility export.

LRCLIB is used for fetching synced lyrics. Forced alignment is supported
for plain lyrics. The library can be rebuilt from any of the sidecar
formats.
"""
