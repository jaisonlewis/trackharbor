"""Connectivity provider config sanitization.

Prevents plaintext secrets from being stored in the
``ConnectivityProviderModel.config`` column. Secrets are identified by
key name patterns and moved to ``secret_refs`` as references (env var
names, file paths) rather than values.
"""

from __future__ import annotations

import re
from typing import Any

# Key patterns that indicate a secret value.
_SECRET_KEY_PATTERNS = [
    re.compile(r"(?i)(password|passwd|pwd)"),
    re.compile(r"(?i)(secret|api[_-]?key|apikey)"),
    re.compile(r"(?i)(token|credential)"),
    re.compile(r"(?i)(private[_-]?key|priv[_-]?key)"),
    re.compile(r"(?i)(auth[_-]?header|authorization)"),
]

# Keys that look like secrets but are actually public config.
_PUBLIC_KEY_EXCEPTIONS = {
    "provider_name",
    "display_name",
    "hostname",
    "host",
    "port",
    "protocol",
    "enabled",
    "tunnel_url",
    "public_key",  # public keys are not secrets
    "server_id",
}


def is_secret_key(key: str) -> bool:
    """Check if a config key name indicates a secret value."""
    if key.lower() in _PUBLIC_KEY_EXCEPTIONS:
        return False
    return any(pattern.search(key) for pattern in _SECRET_KEY_PATTERNS)


def sanitize_provider_config(
    config: dict[str, Any],
) -> tuple[dict[str, Any], dict[str, str]]:
    """Split a provider config into (safe_config, secret_refs).

    Any key matching secret patterns is removed from ``config`` and
    added to ``secret_refs`` as an env-var reference
    (``TRACKHARBOR_PROVIDER_<KEY>``) rather than the actual value.

    Args:
        config: raw config dict that may contain plaintext secrets.

    Returns:
        (safe_config, secret_refs) where safe_config has secrets
        stripped and secret_refs maps key names to env-var references.
    """
    safe_config: dict[str, Any] = {}
    secret_refs: dict[str, str] = {}

    for key, value in config.items():
        if is_secret_key(key):
            # Store a reference to an env var, not the value itself.
            env_var = f"TRACKHARBOR_PROVIDER_{key.upper()}"
            secret_refs[key] = f"env:{env_var}"
        else:
            safe_config[key] = value

    return safe_config, secret_refs


def resolve_provider_secrets(
    safe_config: dict[str, Any],
    secret_refs: dict[str, str],
    env: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Resolve secret references back to actual values at runtime.

    Reads secret values from the environment (or a provided env dict).
    If a referenced env var is not set, the secret is omitted from the
    result (the provider should handle this gracefully).

    Args:
        safe_config: the sanitized config (no secrets).
        secret_refs: the secret references from sanitize_provider_config.
        env: optional environment dict (defaults to os.environ).

    Returns:
        A merged config dict with secrets resolved from the environment.
    """
    import os

    env = env if env is not None else dict(os.environ)
    result = dict(safe_config)

    for key, ref in secret_refs.items():
        if ref.startswith("env:"):
            env_var = ref[4:]
            value = env.get(env_var)
            if value is not None:
                result[key] = value
        # Future: support "file:" or "vault:" ref types.

    return result
