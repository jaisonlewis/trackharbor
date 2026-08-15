"""Root API router aggregating all sub-routers."""

from __future__ import annotations

from fastapi import APIRouter

from . import (
    analysis,
    artwork,
    capabilities,
    connectivity,
    downloads,
    exports,
    federation,
    health,
    ingest,
    integrity,
    invitations,
    jobs,
    library,
    lyrics,
    metadata,
    opensubsonic,
    playback,
    radio,
    replication,
    ripping,
    settings,
    streaming,
    users,
    version,
    wantlist,
)

router = APIRouter()
router.include_router(health.router)
router.include_router(version.router)
router.include_router(capabilities.router)
router.include_router(settings.router)
router.include_router(jobs.router)
router.include_router(ingest.router)
router.include_router(metadata.router)
router.include_router(artwork.router)
router.include_router(lyrics.router)
router.include_router(streaming.router)
router.include_router(users.router)
router.include_router(library.router)
router.include_router(integrity.router)
router.include_router(connectivity.router)
router.include_router(ripping.router)
router.include_router(analysis.router)
router.include_router(radio.router)
router.include_router(federation.router)
router.include_router(replication.router)
router.include_router(opensubsonic.router)
router.include_router(playback.router)
router.include_router(downloads.router)
router.include_router(exports.router)
router.include_router(invitations.router)
router.include_router(wantlist.router)
# S11: Self-hostable relay/rendezvous server for P2P signaling.
from ..relay import router as relay_router  # noqa: E402

router.include_router(relay_router)
# Spec-compliant path aliases — each feature module owns its own compat router.
router.include_router(ingest.compat_router)
router.include_router(ripping.compat_router)
router.include_router(metadata.compat_router)
router.include_router(integrity.compat_router)
router.include_router(radio.compat_router)
router.include_router(lyrics.compat_router)
router.include_router(users.compat_router)
router.include_router(connectivity.compat_router)

__all__ = ["router"]
