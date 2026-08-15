"""Streaming subsystem: original file streaming and FFmpeg transcoding.

Plan phase S6 (basic). Implements:
- StreamingBackend abstraction (replaceable, Navidrome adapter later)
- Original file streaming for LAN playback
- FFmpeg-based transcoding for remote profiles
- Opus transcode profile for remote
- Derived files stored outside the canonical library (derived_data_root)

Plan rule 0.1.3: derived files must not be placed in the canonical
source library.
"""
