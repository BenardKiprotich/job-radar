"""Guards the Swagger/OpenAPI mandates and that API_ENDPOINTS.md covers every route."""

from typing import Any

import pytest
from scripts.export_openapi import build_schema
from scripts.generate_api_docs import build_markdown

HTTP_METHODS = ("get", "post", "put", "patch", "delete")


@pytest.fixture(scope="module")
def schema() -> dict[str, Any]:
    return build_schema()


def operations(schema: dict[str, Any]) -> list[tuple[str, str, dict[str, Any]]]:
    return [
        (m.upper(), path, item[m])
        for path, item in schema["paths"].items()
        for m in HTTP_METHODS
        if m in item
    ]


def test_metadata_and_tags(schema: dict[str, Any]) -> None:
    info = schema["info"]
    assert info["title"] and info["description"] and info["version"] and info["contact"]
    tag_names = {t["name"] for t in schema["tags"]}
    assert {"Employers", "Jobs", "Stats", "Ingestion", "Admin", "Health"} <= tag_names
    assert all(t.get("description") for t in schema["tags"])
    for method, path, op in operations(schema):
        assert op["tags"][0] in tag_names, f"{method} {path} has unknown tag"


def test_every_operation_is_fully_documented(schema: dict[str, Any]) -> None:
    ids = [op["operationId"] for _, _, op in operations(schema)]
    assert len(ids) == len(set(ids)), "operation ids must be unique"
    for method, path, op in operations(schema):
        where = f"{method} {path}"
        assert op.get("summary"), where
        assert op.get("description"), where
        assert not op["operationId"].endswith(("_get", "_post", "_delete", "_patch")), where
        errors = {s: r for s, r in op["responses"].items() if s.startswith(("4", "5"))}
        assert errors, f"{where} documents no error responses"
        for status, response in errors.items():
            ref = response["content"]["application/json"]["schema"]["$ref"]
            assert ref.endswith("/ErrorResponse"), f"{where} {status} must use ErrorResponse"
        success = [s for s in op["responses"] if s.startswith("2")]
        assert success, where
        if success[0] != "204":
            content = op["responses"][success[0]]["content"]
            if "application/json" in content:
                assert "$ref" in content["application/json"]["schema"], where
            else:  # downloads: plain text (.ics / .csv) or a PDF
                assert all(c.startswith("text/") or c == "application/pdf" for c in content), where
        for param in op.get("parameters", []):
            assert param.get("description"), (
                f"{where} parameter {param['name']} lacks a description"
            )


def test_every_schema_field_has_description_and_example(schema: dict[str, Any]) -> None:
    for name, model in schema["components"]["schemas"].items():
        if name in {"HTTPValidationError", "ValidationError"} or "enum" in model:
            continue
        for field, prop in model.get("properties", {}).items():
            where = f"{name}.{field}"
            assert prop.get("description"), f"{where} lacks a description"
            is_collection = prop.get("type") == "array"  # examples live on the item schema
            assert is_collection or "examples" in prop, f"{where} lacks examples"


def test_markdown_covers_every_route(schema: dict[str, Any]) -> None:
    markdown = build_markdown(schema)
    for method, path, op in operations(schema):
        assert f"### `{method} {path}`" in markdown
        assert f"`{op['operationId']}`" in markdown
    for section in ("## Data models", "## Suggested screens", "X-API-Key", "JOBRADAR_CORS_ORIGINS"):
        assert section in markdown


def test_examples_are_never_placeholders(schema: dict[str, Any]) -> None:
    # "string" is what the generator falls back to when a field has no declared example.
    markdown = build_markdown(schema)
    assert '": "string"' not in markdown
