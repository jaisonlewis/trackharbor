"""Default job handler registration.

Imports all feature-owned handler modules and registers their handlers
with the registry. This is the single point where feature handlers are
wired into the worker — the runner calls ``register_default_handlers()``
and never imports feature internals directly.
"""

from __future__ import annotations


def register_default_handlers() -> None:
    """Register all default job handlers from feature modules."""
    from .catalog import register_catalog_handlers
    from .maintenance import register_maintenance_handlers
    from .playback import register_playback_handlers
    from .radio import register_radio_handlers
    from .ripping import register_ripping_handlers

    register_catalog_handlers()
    register_radio_handlers()
    register_ripping_handlers()
    register_playback_handlers()
    register_maintenance_handlers()
