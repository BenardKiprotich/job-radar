"""Generates docs/API_ENDPOINTS.md from the live OpenAPI schema (so it cannot drift).

Every example value comes from the `examples` declared on the Pydantic fields.
Run with: uv run python scripts/generate_api_docs.py   (or `make docs`)
"""

import json
import re
from pathlib import Path
from typing import Any
from urllib.parse import quote

try:  # imported as a package (tests, `python -m scripts...`)
    from scripts.export_openapi import build_schema
except ModuleNotFoundError:  # run as a file: `python scripts/generate_api_docs.py`
    from export_openapi import build_schema  # type: ignore[no-redef,import-not-found,unused-ignore]

ROOT = Path(__file__).resolve().parent.parent
OUTPUT = ROOT / "docs" / "API_ENDPOINTS.md"
HTTP_METHODS = ("get", "post", "put", "patch", "delete")
SKIPPED_MODELS = {"HTTPValidationError", "ValidationError"}
MAX_OPTIONAL_QUERY_PARAMS = 3

# (screen, what it shows, operation_ids). Operation ids are checked against the schema.
SCREENS: list[tuple[str, str, list[str]]] = [
    (
        "Dashboard",
        "Headline numbers (Kenya open jobs and new today first, then other regions, active "
        "employers, last successful run), a postings-over-time chart and top titles / employers / "
        "skills lists. Default the stats to `region=kenya` with an 'All regions' toggle.",
        [
            "get_stats_summary",
            "get_postings_over_time",
            "get_top_titles",
            "get_top_employers",
            "get_skills",
        ],
    ),
    (
        "My hunt (job-hunt page with sidebar)",
        "One call (`get_hunt`) returns every live job already analysed against the user's role "
        "profile: role group 1-6, fit score and reasons, detected tech stack, salary and deadline "
        "exactly as published (null / 'not stated' otherwise), work arrangement, employment type, "
        "verification status and the user's decision. Filter client-side in a sticky left sidebar "
        "(status, role group with counts, location, arrangement, employment, technology, employer, "
        "closing soon, decisions). Show 'Confirmed open' and 'Status can't be verified' as two "
        "separate sections; keep jobs with `filtered_reason` in a collapsed 'Filtered out' group. "
        "Save / Applied / Rule out call the decision endpoints; applied and ruled-out jobs are "
        "hidden by default.",
        ["get_hunt", "set_hunt_decision", "clear_hunt_decision"],
    ),
    (
        "Jobs list",
        "Search box (`q`), a Kenya-first / Kenya-only / Outside-Kenya switch (`region`), filters "
        "(employer, location, remote, employment type, first-seen range), sort selector, "
        "limit/offset pagination, and a 'new since' badge/tab using the new-jobs endpoint. Kenyan "
        "jobs (`is_kenya: true`) are listed first; show other jobs as secondary (muted, with an "
        "'Outside Kenya' badge) rather than hiding them.",
        ["list_jobs", "list_new_jobs", "list_employers"],
    ),
    (
        "Job detail",
        "Full posting with description, salary, first/last seen and closed dates.",
        ["get_job"],
    ),
    (
        "Employers management",
        "Table of employers with create/edit/deactivate/delete. Show a note that delete also "
        "removes the employer's jobs; prefer toggling `is_active`.",
        ["list_employers", "create_employer", "get_employer", "update_employer", "delete_employer"],
    ),
    (
        "Ingestion runs",
        "History table of runs with status and counts, a run-detail drawer with per-employer "
        "results/errors, and a 'Run now' button (poll the run until `status` is not `running`).",
        ["list_ingestion_runs", "get_ingestion_run", "start_ingestion_run"],
    ),
    (
        "Admin / retention (optional)",
        "Confirmation dialog that purges closed jobs older than a chosen date.",
        ["purge_jobs"],
    ),
]


# ---------------------------------------------------------------- schema helpers


class Spec:
    def __init__(self, schema: dict[str, Any]) -> None:
        self.schema = schema
        self.components: dict[str, Any] = schema.get("components", {}).get("schemas", {})

    def resolve(self, node: dict[str, Any]) -> dict[str, Any]:
        while "$ref" in node:
            node = self.components[node["$ref"].rsplit("/", 1)[-1]]
        return node

    def ref_name(self, node: dict[str, Any]) -> str | None:
        ref = node.get("$ref")
        return ref.rsplit("/", 1)[-1] if ref else None

    def example(self, node: dict[str, Any], depth: int = 0) -> Any:
        """Builds an example value, preferring `examples` declared on the schema itself."""
        if depth > 8:
            return None
        if node.get("examples"):
            return node["examples"][0]
        if "example" in node:
            return node["example"]
        node = self.resolve(node)
        if node.get("examples"):
            return node["examples"][0]
        for key in ("allOf", "anyOf", "oneOf"):
            options = [o for o in node.get(key, []) if o.get("type") != "null"]
            if options:
                return self.example(options[0], depth + 1)
        if node.get("enum"):
            return node["enum"][0]
        kind = node.get("type")
        if kind == "object" or "properties" in node:
            return {
                name: self.example(prop, depth + 1)
                for name, prop in node.get("properties", {}).items()
            }
        if kind == "array":
            return [self.example(node.get("items", {}), depth + 1)]
        if kind == "string":
            return {"date-time": "2026-10-12T07:00:00Z", "date": "2026-10-12"}.get(
                node.get("format", ""), "string"
            )
        if kind == "integer":
            return 1
        if kind == "number":
            return 1.0
        if kind == "boolean":
            return True
        return None

    def is_nullable(self, node: dict[str, Any]) -> bool:
        return any(o.get("type") == "null" for o in node.get("anyOf", []))

    def type_label(self, node: dict[str, Any]) -> str:
        """Human type for parameter tables."""
        if "anyOf" in node:
            parts = [self.type_label(o) for o in node["anyOf"] if o.get("type") != "null"]
            label = " | ".join(parts)
            return f"{label} | null" if self.is_nullable(node) else label
        name = self.ref_name(node)
        if name:
            return (
                self.type_label(self.components[name]) if "enum" in self.components[name] else name
            )
        if "allOf" in node:
            return self.type_label(node["allOf"][0])
        if "enum" in node:
            return " | ".join(json.dumps(v) for v in node["enum"])
        kind = node.get("type", "any")
        if kind == "array":
            return f"{self.type_label(node.get('items', {}))}[]"
        if node.get("format"):
            return f"{kind} ({node['format']})"
        return str(kind)

    def ts_type(self, node: dict[str, Any]) -> str:
        if "anyOf" in node:
            parts = [self.ts_type(o) for o in node["anyOf"] if o.get("type") != "null"]
            return " | ".join(parts + (["null"] if self.is_nullable(node) else []))
        name = self.ref_name(node)
        if name:
            return display_name(name)
        if "allOf" in node:
            return self.ts_type(node["allOf"][0])
        if "enum" in node:
            return " | ".join(json.dumps(v) for v in node["enum"])
        kind = node.get("type")
        if kind in ("integer", "number"):
            return "number"
        if kind == "string":
            return "string"
        if kind == "boolean":
            return "boolean"
        if kind == "array":
            inner = self.ts_type(node.get("items", {}))
            return f"({inner})[]" if "|" in inner else f"{inner}[]"
        if kind == "object":
            return "Record<string, unknown>"
        return "unknown"


_GENERIC = re.compile(r"^(Page|StatsSeries)_(.+)_$")


def display_name(name: str) -> str:
    """`Page_JobOut_` -> `Page<JobOut>`."""
    match = _GENERIC.match(name)
    return f"{match.group(1)}<{match.group(2)}>" if match else name


def js(value: Any) -> str:
    return json.dumps(value, indent=2, ensure_ascii=False)


def cell(text: str) -> str:
    return text.replace("|", "\\|").replace("\n", " ")


# ---------------------------------------------------------------- markdown sections


def constraints(node: dict[str, Any]) -> str:
    bits = []
    for key, label in (("minimum", "min"), ("maximum", "max"), ("minLength", "min length"),
                       ("maxLength", "max length"), ("pattern", "pattern")):  # fmt: skip
        if key in node:
            bits.append(f"{label} `{node[key]}`")
    return ", ".join(bits)


def param_rows(spec: Spec, parameters: list[dict[str, Any]]) -> list[str]:
    rows = []
    for p in parameters:
        schema = p.get("schema", {})
        default = schema.get("default", None)
        description = p.get("description", "")
        extra = constraints(schema)
        if extra:
            description = f"{description} ({extra})".strip()
        rows.append(
            f"| `{p['name']}` | {p['in']} | {cell(spec.type_label(schema))} | "
            f"{'yes' if p.get('required') else 'no'} | "
            f"{'—' if default is None else '`' + json.dumps(default) + '`'} | {cell(description)} |"
        )
    return rows


def body_rows(spec: Spec, schema: dict[str, Any]) -> list[str]:
    resolved = spec.resolve(schema)
    required = set(resolved.get("required", []))
    rows = []
    for name, prop in resolved.get("properties", {}).items():
        default = prop.get("default")
        description = prop.get("description", "")
        extra = constraints(prop)
        if extra:
            description = f"{description} ({extra})".strip()
        rows.append(
            f"| `{name}` | {cell(spec.type_label(prop))} | {'yes' if name in required else 'no'} | "
            f"{'—' if default is None else '`' + json.dumps(default) + '`'} | {cell(description)} |"
        )
    return rows


def example_url(spec: Spec, path: str, parameters: list[dict[str, Any]]) -> str:
    for p in parameters:
        if p["in"] == "path":
            value = spec.example(p.get("schema", {}))
            if p.get("examples"):
                value = next(iter(p["examples"].values()))["value"]
            path = path.replace("{" + p["name"] + "}", str(value))
    queries = [p for p in parameters if p["in"] == "query"]
    chosen = [p for p in queries if p.get("required")]
    optional = [
        p
        for p in queries
        if (not p.get("required") and p.get("examples")) or p.get("schema", {}).get("examples")
    ]
    chosen += [p for p in optional if p not in chosen][:MAX_OPTIONAL_QUERY_PARAMS]
    pairs = []
    for p in chosen:
        value = spec.example(p.get("schema", {}))
        if p.get("examples"):
            value = next(iter(p["examples"].values()))["value"]
        text = json.dumps(value) if isinstance(value, bool) else str(value)
        pairs.append(f"{p['name']}={quote(text, safe=':,-')}")
    return path + ("?" + "&".join(pairs) if pairs else "")


def error_example(spec: Spec, status: str, description: str) -> dict[str, Any]:
    error_schema = spec.components["ErrorBody"]["properties"]
    codes: list[str] = error_schema["code"]["examples"]
    by_status = {"400": "BAD_REQUEST", "401": "UNAUTHORIZED", "404": "NOT_FOUND", "409": "CONFLICT",
                 "422": "VALIDATION_ERROR", "500": "INTERNAL_ERROR", "503": "SERVICE_UNAVAILABLE"}  # fmt: skip
    code = by_status.get(status, "ERROR")
    assert code in codes, f"ErrorBody.code examples must include {code}"
    body: dict[str, Any] = {
        "code": code,
        "message": description,
        "request_id": error_schema["request_id"]["examples"][0],
    }
    if status == "422":
        body["details"] = [spec.example(spec.components["ErrorDetail"])]
    return {"error": body}


def render_operation(spec: Spec, path: str, method: str, op: dict[str, Any]) -> str:
    params = op.get("parameters", [])
    lines = [
        f"### `{method.upper()} {path}`",
        "",
        f"**{op['summary']}** — operation id `{op['operationId']}`",
        "",
    ]
    lines += [op.get("description", ""), ""]
    if op.get("security"):
        header = next(iter(spec.schema["components"]["securitySchemes"].values()))["name"]
        lines += [f"**Auth:** send `{header}` when the server has an API key configured.", ""]

    if params:
        lines += ["**Parameters**", "", "| Name | In | Type | Required | Default | Description |",
                  "|---|---|---|---|---|---|", *param_rows(spec, params), ""]  # fmt: skip

    body = op.get("requestBody", {}).get("content", {}).get("application/json")
    if body:
        lines += ["**Request body** (`application/json`)", "",
                  "| Field | Type | Required | Default | Description |", "|---|---|---|---|---|",
                  *body_rows(spec, body["schema"]), ""]  # fmt: skip

    url = example_url(spec, path, params)
    lines += ["**Example request**", "", "```http", f"{method.upper()} {{BASE_URL}}{url}"]
    if body:
        lines += ["Content-Type: application/json", "", js(spec.example(body["schema"]))]
    lines += ["```", ""]

    for status, response in op["responses"].items():
        if status.startswith("2"):
            content = response.get("content", {}).get("application/json")
            lines += [f"**Example response — {status} {response.get('description', '')}**", ""]
            if content:
                lines += ["```json", js(spec.example(content["schema"])), "```", ""]
            else:
                lines += ["_No response body._", ""]

    errors = [(s, r) for s, r in op["responses"].items() if s.startswith(("4", "5"))]
    if errors:
        lines += ["**Error responses**", ""]
        for status, response in errors:
            description = response.get("description", "Error")
            lines += [f"`{status}` — {description}", "", "```json",
                      js(error_example(spec, status, description)), "```", ""]  # fmt: skip
    return "\n".join(lines)


def render_models(spec: Spec) -> str:
    out = ["## Data models", "", "TypeScript-style definitions of every request/response schema. "
           "`T | null` fields are always present but may be `null`; `field?` may be omitted "
           "in requests.", ""]  # fmt: skip
    enums = {n: s for n, s in spec.components.items() if "enum" in s and n not in SKIPPED_MODELS}
    for name, schema in enums.items():
        out += [
            "```ts",
            f"type {name} = {' | '.join(json.dumps(v) for v in schema['enum'])};",
            "```",
            "",
        ]
    emitted_generic: set[str] = set()
    for name, schema in spec.components.items():
        if name in enums or name in SKIPPED_MODELS:
            continue
        shown = display_name(name)
        match = _GENERIC.match(name)
        if match:
            if match.group(1) in emitted_generic:
                continue
            emitted_generic.add(match.group(1))
            shown = f"{match.group(1)}<T>"
        required = set(schema.get("required", []))
        out += ["```ts", f"interface {shown} {{"]
        for field, prop in schema.get("properties", {}).items():
            ts = spec.ts_type(prop)
            if match and field == "items":
                ts = "T[]"
            note = f"  // {prop['description']}" if prop.get("description") else ""
            out.append(f"  {field}{'' if field in required else '?'}: {ts};{note}")
        out += ["}", "```", ""]
    return "\n".join(out)


def render_screens(spec: Spec, routes: dict[str, tuple[str, str]]) -> str:
    out = ["## Suggested screens", ""]
    for title, description, operation_ids in SCREENS:
        out += [f"### {title}", "", description, ""]
        for op_id in operation_ids:
            if op_id not in routes:
                raise SystemExit(f"Screen '{title}' references unknown operation '{op_id}'")
            method, path = routes[op_id]
            out.append(f"- `{method.upper()} {path}`")
        out.append("")
    return "\n".join(out)


OVERVIEW = """# Job Radar API — endpoint reference

> Generated from the live OpenAPI schema by `scripts/generate_api_docs.py`. Do not edit by hand;
> run `make docs` to regenerate. Interactive docs are served at `/docs` (Swagger UI) and
> `/redoc`; the raw schema is at `/openapi.json`.

## Conventions

- **Base URL:** `{BASE_URL}` — replace with the deployed API origin (for example
  `https://job-radar-api.onrender.com`; locally `http://localhost:8000`).
- **Versioning:** all business endpoints live under `/api/v1`. The health probes
  (`/health`, `/health/ready`) are outside the version prefix.
- **Content type:** JSON (`application/json`); field names are `snake_case`.
- **Datetimes:** ISO 8601 in UTC, e.g. `2026-10-12T07:00:00Z`. Naive datetimes sent by clients
  are treated as UTC.
- **Authentication:** write, admin and ingestion endpoints require the header
  `@@HEADER@@: <key>` **only when** the server has `JOBRADAR_API_KEY` set. Without a key they are
  open. Never embed the key in a public frontend bundle.
- **CORS:** the browser origin must be listed in the server's `JOBRADAR_CORS_ORIGINS`
  (comma-separated). Defaults: `http://localhost:3000`, `http://127.0.0.1:3000`, `http://localhost:5173`, `http://localhost:8080`. **Add the
  deployed Lovable URL there**, otherwise the browser will block requests.
- **Request ids:** every response carries `X-Request-ID`; send your own to correlate logs.
- **Pagination:** paginated list endpoints take `limit` (default 20, max 100) and `offset` and return

```json
@@PAGINATION@@
```

- **Stats lists** (`/stats/*`) return `{ "from", "to", "items": [...] }` — the effective date
  range plus the aggregated rows (no pagination).
- **Errors** always use one envelope; validation errors (`422`) add a `details` list:

```json
@@ERROR@@
```

"""


def build_markdown(schema: dict[str, Any]) -> str:
    spec = Spec(schema)
    header = next(iter(schema["components"]["securitySchemes"].values()))["name"]
    page_schema = next(s for n, s in spec.components.items() if n.startswith("Page_"))
    pagination = {k: spec.example(v) for k, v in page_schema["properties"].items()}
    pagination["items"] = ["..."]
    error = error_example(spec, "404", "Job 42 not found")

    overview = (
        OVERVIEW.replace("@@HEADER@@", header)
        .replace("@@PAGINATION@@", js(pagination))
        .replace("@@ERROR@@", js(error))
    )
    out = [overview]

    routes: dict[str, tuple[str, str]] = {}
    by_tag: dict[str, list[tuple[str, str, dict[str, Any]]]] = {}
    for path, item in schema["paths"].items():
        for method in HTTP_METHODS:
            if method in item:
                op = item[method]
                routes[op["operationId"]] = (method, path)
                by_tag.setdefault(op["tags"][0], []).append((path, method, op))

    out.append("## Endpoints\n")
    for tag in schema.get("tags", []):
        operations = by_tag.pop(tag["name"], [])
        if not operations:
            continue
        out += [f"## {tag['name']}", "", tag.get("description", ""), ""]
        out += [render_operation(spec, p, m, o) for p, m, o in operations]
    if by_tag:
        raise SystemExit(f"Operations with untagged/unknown tags: {list(by_tag)}")

    out.append(render_models(spec))
    out.append(render_screens(spec, routes))
    return "\n".join(out).rstrip() + "\n"


def main() -> None:
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    markdown = build_markdown(build_schema())
    OUTPUT.write_text(markdown, encoding="utf-8")
    print(f"wrote {OUTPUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
