"""Spec-compliant API path aliases (distributed).

This module previously housed a single central compat router that imported
from 8 different feature API modules, creating a cross-feature hub. The
aliases have been distributed to their owning feature modules so that each
feature owns its own ``compat_router``.

The root router (``router.py``) now includes each feature module's
``compat_router`` directly instead of a central one here.

Former alias mappings (now in their owning modules):

- ``POST /api/v1/import/scan``               -> ``api/ingest.py``
- ``GET  /api/v1/import/jobs/{id}``          -> ``api/ingest.py``
- ``GET  /api/v1/import/jobs``               -> ``api/ingest.py``
- ``POST /api/v1/import/jobs/{id}/commit``   -> ``api/ingest.py``
- ``POST /api/v1/discs/identify``            -> ``api/ripping.py``
- ``POST /api/v1/discs/rip``                 -> ``api/ripping.py``
- ``GET  /api/v1/discs/drives``              -> ``api/ripping.py``
- ``GET  /api/v1/review``                    -> ``api/metadata.py``
- ``POST /api/v1/review/{id}/resolve``       -> ``api/metadata.py``
- ``POST /api/v1/library/verify``            -> ``api/integrity.py``
- ``POST /api/v1/radio/resolve-query``       -> ``api/radio.py``
- ``POST /api/v1/radio/sessions``            -> ``api/radio.py``
- ``GET  /api/v1/radio/sessions/{id}/next``  -> ``api/radio.py``
- ``GET  /api/v1/tracks/{id}/lyrics``        -> ``api/lyrics.py``
- ``PUT  /api/v1/tracks/{id}/lyrics``        -> ``api/lyrics.py``
- ``GET  /api/v1/users/{id}/devices``        -> ``api/users.py``
- ``DELETE /api/v1/devices/{id}``            -> ``api/users.py``
- ``POST /api/v1/connectivity/providers/{name}/enable`` -> ``api/connectivity.py``
"""

from __future__ import annotations
