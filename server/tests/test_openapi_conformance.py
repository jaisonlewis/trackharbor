"""P0 acceptance: schema validates, examples validate against schemas,
and the live server responses conform to the published OpenAPI document.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
import yaml
from jsonschema import Draft202012Validator
from referencing import Registry
from referencing.jsonschema import DRAFT202012, Resource

# Base URI under which the full OpenAPI document is registered. Fragment
# refs in the spec are resolved against this via absolute-URI $ref validators.
BASE_URI = "https://trackharbor.local/protocols/trackharbor-openapi.yaml"


def _load_spec(openapi_path: Path) -> dict[str, Any]:
    with openapi_path.open("r", encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def _resolve_ref(spec: dict[str, Any], ref: str) -> dict[str, Any]:
    assert ref.startswith("#/"), ref
    node: Any = spec
    for part in ref.lstrip("#/").split("/"):
        node = node[part]
    return node


def _schema_for_response(
    spec: dict[str, Any], path: str, method: str, status: str = "200"
) -> dict[str, Any] | None:
    op = spec["paths"][path][method.lower()]
    resp = op.get("responses", {}).get(status)
    if not resp:
        return None
    content = resp.get("content", {}).get("application/json")
    if not content:
        return None
    return content["schema"]  # may be a $ref or inline


@pytest.fixture(scope="module")
def spec(openapi_path: Path) -> dict[str, Any]:
    return _load_spec(openapi_path)


@pytest.fixture(scope="module")
def registry(spec: dict[str, Any]) -> Registry:
    """Registry rooted at the full OpenAPI document under :data:`BASE_URI`."""
    resource = Resource.from_contents(spec, default_specification=DRAFT202012)
    return Registry().with_resource(uri=BASE_URI, resource=resource)


def _ref_validator(registry: Registry, fragment: str) -> Draft202012Validator:
    """Build a validator that resolves ``fragment`` (e.g. ``#/components/...``)
    against the registered OpenAPI document.
    """
    return Draft202012Validator({"$ref": BASE_URI + fragment}, registry=registry)


def _validator_for_schema(registry: Registry, schema: dict[str, Any]) -> Draft202012Validator:
    """Build a validator for an inline or $ref schema from the spec."""
    if "$ref" in schema:
        ref = schema["$ref"]
        if ref.startswith("#/"):
            return _ref_validator(registry, ref)
        return Draft202012Validator(schema, registry=registry)
    return Draft202012Validator(schema, registry=registry)


def test_openapi_is_valid_3_1(spec):
    assert spec["openapi"].startswith("3.")
    assert "info" in spec
    assert "paths" in spec


def test_required_p0_paths_present(spec):
    paths = spec["paths"]
    for p in [
        "/health",
        "/api/v1/version",
        "/api/v1/server/capabilities",
        "/api/v1/server/identity",
        "/api/v1/auth",
        "/api/v1/jobs/{job_id}",
    ]:
        assert p in paths, f"missing path {p}"


def test_required_p0_schemas_present(spec):
    schemas = spec["components"]["schemas"]
    for name in [
        "ApiVersion",
        "ErrorEnvelope",
        "ErrorDetail",
        "PageMeta",
        "PaginatedEnvelope",
        "ServerIdentity",
        "ServerCapability",
        "ServerCapabilities",
        "AuthScheme",
        "AuthModel",
        "JobState",
        "EventEnvelope",
        "HealthStatus",
    ]:
        assert name in schemas, f"missing schema {name}"


@pytest.mark.parametrize(
    "example_file, schema_name",
    [
        ("api-version.json", "ApiVersion"),
        ("server-capabilities.json", "ServerCapabilities"),
        ("server-identity.json", "ServerIdentity"),
        ("auth-model.json", "AuthModel"),
        ("job-state.json", "JobState"),
        ("event-envelope.json", "EventEnvelope"),
        ("health.json", "HealthStatus"),
        ("error-envelope.json", "ErrorEnvelope"),
        ("paginated-envelope.json", "PaginatedEnvelope"),
    ],
)
def test_examples_validate_against_schemas(
    registry, examples_dir: Path, example_file: str, schema_name: str
):
    validator = _ref_validator(registry, f"#/components/schemas/{schema_name}")
    with (examples_dir / example_file).open("r", encoding="utf-8") as fh:
        example = json.load(fh)
    errors = list(validator.iter_errors(example))
    assert not errors, f"{example_file} failed: {[e.message for e in errors]}"


# --- Live server responses conform to the spec ----------------------------


def _validate_live(
    spec: dict[str, Any], registry: Registry, path: str, method: str, body: Any
) -> None:
    schema = _schema_for_response(spec, path, method, "200")
    assert schema is not None, f"no 200 schema for {method} {path}"
    validator = _validator_for_schema(registry, schema)
    errors = list(validator.iter_errors(body))
    assert not errors, f"live {method} {path} failed: {[e.message for e in errors]}"


def test_live_health_conforms(client, spec, registry):
    _validate_live(spec, registry, "/health", "get", client.get("/health").json())


def test_live_version_conforms(client, spec, registry):
    _validate_live(spec, registry, "/api/v1/version", "get", client.get("/api/v1/version").json())


def test_live_capabilities_conforms(client, spec, registry):
    _validate_live(
        spec,
        registry,
        "/api/v1/server/capabilities",
        "get",
        client.get("/api/v1/server/capabilities").json(),
    )


def test_live_identity_conforms(client, spec, registry):
    _validate_live(
        spec,
        registry,
        "/api/v1/server/identity",
        "get",
        client.get("/api/v1/server/identity").json(),
    )


def test_live_auth_conforms(client, spec, registry):
    _validate_live(spec, registry, "/api/v1/auth", "get", client.get("/api/v1/auth").json())


def test_live_job_not_found_conforms(client, spec, registry):
    resp = client.get("/api/v1/jobs/999999")
    assert resp.status_code == 404
    schema = spec["components"]["responses"]["NotFound"]["content"]["application/json"]["schema"]
    validator = _validator_for_schema(registry, schema)
    errors = list(validator.iter_errors(resp.json()))
    assert not errors, [e.message for e in errors]
