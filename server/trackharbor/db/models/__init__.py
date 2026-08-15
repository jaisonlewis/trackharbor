"""SQLAlchemy models split by bounded context.

All models share the same ``Base`` and ``metadata`` from ``db.base``.
Importing this package registers all models with the declarative base,
making ``Base.metadata`` complete for Alembic autogenerate and
``create_all``.

Import specific models from ``db.models.<context>`` rather than from
this facade. The facade exists to:
    1. Ensure all context modules are loaded (model registration).
    2. Provide backward-compatible re-exports for tests and Alembic.

Context modules:
    - ``shared``: SchemaVersion, Setting
    - ``accounts``: User, Device, PairingCode, DeviceInvitation, UserLibraryPermission
    - ``catalog``: Artist, Album, Track, AudioFile, ScanRun, ImportManifest, ImportJob, Library, TagSnapshot
    - ``enrichment``: MetadataCandidate, MetadataReview, MetadataAssertion, MetadataRevision, Fingerprint, ArtworkAsset, LyricsAsset, ReleaseGroup, Release, Disc, Recording
    - ``radio``: TrackAnalysis, AudioEmbedding, RadioStation, RadioSession, RadioFeedback
    - ``playback``: Playlist, PlaylistTrack, Favourite, PlayHistory, PlayEvent, StreamSession, TranscodeProfile, TranscodeCacheEntry, OfflineDownload, ExportJob
    - ``ripping``: RipJob
    - ``jobs``: Job
    - ``connectivity``: ConnectivitySession, ConnectivityProviderModel
    - ``federation``: ServerIdentity, FederatedHost, HostProfile, FederatedTrackRef, ReplicationManifest
"""

from __future__ import annotations

# Import all context modules to register models with Base.metadata.
from . import (  # noqa: F401
    accounts,
    catalog,
    connectivity,
    enrichment,
    federation,
    jobs,
    playback,
    radio,
    ripping,
    shared,
)

# Lazy re-exports for backward compatibility (tests, Alembic).
# Using __getattr__ avoids creating hard import edges in the dependency graph
# while still allowing `from trackharbor.db.models import User` to work.
_MODEL_MAP: dict[str, str] = {
    # shared
    "SchemaVersion": "shared",
    "Setting": "shared",
    # accounts
    "User": "accounts",
    "Device": "accounts",
    "PairingCode": "accounts",
    "DeviceInvitation": "accounts",
    "UserLibraryPermission": "accounts",
    # catalog
    "Artist": "catalog",
    "Album": "catalog",
    "Track": "catalog",
    "AudioFile": "catalog",
    "ScanRun": "catalog",
    "ImportManifest": "catalog",
    "ImportJob": "catalog",
    "Library": "catalog",
    "TagSnapshot": "catalog",
    # enrichment
    "MetadataCandidate": "enrichment",
    "MetadataReview": "enrichment",
    "MetadataAssertion": "enrichment",
    "MetadataRevision": "enrichment",
    "Fingerprint": "enrichment",
    "ArtworkAsset": "enrichment",
    "LyricsAsset": "enrichment",
    "ReleaseGroup": "enrichment",
    "Release": "enrichment",
    "Disc": "enrichment",
    "Recording": "enrichment",
    # radio
    "TrackAnalysis": "radio",
    "AudioEmbedding": "radio",
    "RadioStation": "radio",
    "RadioSession": "radio",
    "RadioFeedback": "radio",
    # playback
    "Playlist": "playback",
    "PlaylistTrack": "playback",
    "Favourite": "playback",
    "PlayHistory": "playback",
    "PlayEvent": "playback",
    "StreamSession": "playback",
    "TranscodeProfile": "playback",
    "TranscodeCacheEntry": "playback",
    "OfflineDownload": "playback",
    "ExportJob": "playback",
    # ripping
    "RipJob": "ripping",
    # jobs
    "Job": "jobs",
    # connectivity
    "ConnectivitySession": "connectivity",
    "ConnectivityProviderModel": "connectivity",
    # federation
    "ServerIdentity": "federation",
    "FederatedHost": "federation",
    "HostProfile": "federation",
    "FederatedTrackRef": "federation",
    "ReplicationManifest": "federation",
}


def __getattr__(name: str):  # type: ignore[no-untyped-def]
    """Lazy re-export of model classes for backward compatibility."""
    import importlib

    if name == "Base":
        from ..base import Base

        return Base
    if name in _MODEL_MAP:
        ctx = _MODEL_MAP[name]
        mod = importlib.import_module(f"trackharbor.db.models.{ctx}")
        return getattr(mod, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def __dir__() -> list[str]:
    return list(_MODEL_MAP.keys())
