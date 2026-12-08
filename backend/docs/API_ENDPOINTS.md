# Job Radar API — endpoint reference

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
  `X-API-Key: <key>` **only when** the server has `JOBRADAR_API_KEY` set. Without a key they are
  open. Never embed the key in a public frontend bundle.
- **CORS:** the browser origin must be listed in the server's `JOBRADAR_CORS_ORIGINS`
  (comma-separated). Defaults: `http://localhost:3000`, `http://127.0.0.1:3000`, `http://localhost:5173`, `http://localhost:8080`. **Add the
  deployed Lovable URL there**, otherwise the browser will block requests.
- **Request ids:** every response carries `X-Request-ID`; send your own to correlate logs.
- **Pagination:** paginated list endpoints take `limit` (default 20, max 100) and `offset` and return

```json
{
  "items": [
    "..."
  ],
  "total": 135,
  "limit": 20,
  "offset": 0
}
```

- **Stats lists** (`/stats/*`) return `{ "from", "to", "items": [...] }` — the effective date
  range plus the aggregated rows (no pagination).
- **Errors** always use one envelope; validation errors (`422`) add a `details` list:

```json
{
  "error": {
    "code": "NOT_FOUND",
    "message": "Job 42 not found",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```


## Endpoints

## Employers

Companies whose career pages / ATS boards are tracked.

### `POST /api/v1/employers/discover`

**Detect an employer's ATS from its careers URL** — operation id `discover_employer`

Looks for a known applicant-tracking-system board (Greenhouse, Lever, Ashby, Workable, SmartRecruiters, BambooHR, Workday, Taleo, Oracle Cloud) in the URL or in the page's links, then checks the identifier against the live source. Identifiers are only ever read from URLs, never guessed. Nothing is saved: create the employer with the result. Requires X-API-Key when auth is enabled.

**Auth:** send `X-API-Key` when the server has an API key configured.

**Request body** (`application/json`)

| Field | Type | Required | Default | Description |
|---|---|---|---|---|
| `url` | string | yes | — | An employer's careers page or a direct ATS board URL. (min length `8`, max length `2000`) |

**Example request**

```http
POST {BASE_URL}/api/v1/employers/discover
Content-Type: application/json

{
  "url": "https://careers.safaricom.co.ke/"
}
```

**Example response — 200 Successful Response**

```json
{
  "url": "https://acme.co.ke/careers",
  "detected": true,
  "ats_type": "greenhouse",
  "ats_identifier": "acme",
  "matched_url": "https://boards.greenhouse.io/acme",
  "selector_config": null,
  "suggested_name": "Acme",
  "suggested_slug": "acme",
  "verified": true,
  "jobs_found": 14,
  "sample_titles": [
    "string"
  ],
  "already_tracked_as": null,
  "notes": [
    "string"
  ]
}
```

**Error responses**

`400` — Bad request

```json
{
  "error": {
    "code": "BAD_REQUEST",
    "message": "Bad request",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

`401` — Missing or invalid API key

```json
{
  "error": {
    "code": "UNAUTHORIZED",
    "message": "Missing or invalid API key",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

`422` — Validation error

```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "Validation error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f",
    "details": [
      {
        "loc": "query.limit",
        "message": "Input should be less than or equal to 100",
        "type": "less_than_equal"
      }
    ]
  }
}
```

`500` — Unexpected server error

```json
{
  "error": {
    "code": "INTERNAL_ERROR",
    "message": "Unexpected server error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

### `GET /api/v1/employers/suggestions`

**Your inbox of careers pages to look at** — operation id `list_employer_suggestions`

Newest first. `status` narrows to new, accepted or dismissed.

**Auth:** send `X-API-Key` when the server has an API key configured.

**Parameters**

| Name | In | Type | Required | Default | Description |
|---|---|---|---|---|---|
| `status` | query | string \| null | no | — | Only this status. |

**Example request**

```http
GET {BASE_URL}/api/v1/employers/suggestions?status=new
```

**Example response — 200 Successful Response**

```json
{
  "items": [
    {
      "id": 1,
      "careers_url": "https://careers.finserve.africa/",
      "name": "Finserve Africa",
      "note": "Payments, Nairobi",
      "source": "manual",
      "status": "new",
      "discovery": null,
      "employer_id": null,
      "created_at": "2026-11-07T20:00:00Z"
    }
  ]
}
```

**Error responses**

`401` — Missing or invalid API key

```json
{
  "error": {
    "code": "UNAUTHORIZED",
    "message": "Missing or invalid API key",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

`422` — Validation error

```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "Validation error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f",
    "details": [
      {
        "loc": "query.limit",
        "message": "Input should be less than or equal to 100",
        "type": "less_than_equal"
      }
    ]
  }
}
```

`500` — Unexpected server error

```json
{
  "error": {
    "code": "INTERNAL_ERROR",
    "message": "Unexpected server error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

### `POST /api/v1/employers/suggestions`

**Add a careers page to the inbox** — operation id `add_employer_suggestion`

Checks the page the same way as discovery (a known job board in the URL or the page's links, verified against the live source) and keeps the result for later. Nothing is tracked until you accept it. Answers 409 if the page is already in the inbox.

**Auth:** send `X-API-Key` when the server has an API key configured.

**Request body** (`application/json`)

| Field | Type | Required | Default | Description |
|---|---|---|---|---|
| `careers_url` | string | yes | — | The employer's careers page or a direct ATS board URL. (min length `8`, max length `2000`) |
| `name` | string \| null | no | — | What to call the employer (default: guessed from the page). |
| `note` | string \| null | no | — | Why you want to track it. |

**Example request**

```http
POST {BASE_URL}/api/v1/employers/suggestions
Content-Type: application/json

{
  "careers_url": "https://careers.finserve.africa/",
  "name": "Finserve Africa",
  "note": "Payments, Nairobi; posts Java roles"
}
```

**Example response — 201 Successful Response**

```json
{
  "id": 1,
  "careers_url": "https://careers.finserve.africa/",
  "name": "Finserve Africa",
  "note": "Payments, Nairobi",
  "source": "manual",
  "status": "new",
  "discovery": null,
  "employer_id": null,
  "created_at": "2026-11-07T20:00:00Z"
}
```

**Error responses**

`400` — Bad request

```json
{
  "error": {
    "code": "BAD_REQUEST",
    "message": "Bad request",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

`401` — Missing or invalid API key

```json
{
  "error": {
    "code": "UNAUTHORIZED",
    "message": "Missing or invalid API key",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

`409` — Conflict with existing data

```json
{
  "error": {
    "code": "CONFLICT",
    "message": "Conflict with existing data",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

`422` — Validation error

```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "Validation error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f",
    "details": [
      {
        "loc": "query.limit",
        "message": "Input should be less than or equal to 100",
        "type": "less_than_equal"
      }
    ]
  }
}
```

`500` — Unexpected server error

```json
{
  "error": {
    "code": "INTERNAL_ERROR",
    "message": "Unexpected server error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

### `POST /api/v1/employers/suggestions/scan`

**Look for new employers in live job adverts** — operation id `scan_employer_suggestions`

Adds careers pages linked from live adverts that are not an employer you track (a job board link, or a host such as careers.<company>). Text rules only; nothing is fetched until you check a suggestion.

**Auth:** send `X-API-Key` when the server has an API key configured.

**Example request**

```http
POST {BASE_URL}/api/v1/employers/suggestions/scan
```

**Example response — 200 Successful Response**

```json
{
  "added": 2,
  "examined_hosts": 4
}
```

**Error responses**

`401` — Missing or invalid API key

```json
{
  "error": {
    "code": "UNAUTHORIZED",
    "message": "Missing or invalid API key",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

`500` — Unexpected server error

```json
{
  "error": {
    "code": "INTERNAL_ERROR",
    "message": "Unexpected server error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

### `POST /api/v1/employers/suggestions/{suggestion_id}/check`

**Check a suggested page again** — operation id `recheck_employer_suggestion`

Runs discovery again and stores what it finds.

**Auth:** send `X-API-Key` when the server has an API key configured.

**Parameters**

| Name | In | Type | Required | Default | Description |
|---|---|---|---|---|---|
| `suggestion_id` | path | integer | yes | — | Suggestion id. |

**Example request**

```http
POST {BASE_URL}/api/v1/employers/suggestions/1/check
```

**Example response — 200 Successful Response**

```json
{
  "id": 1,
  "careers_url": "https://careers.finserve.africa/",
  "name": "Finserve Africa",
  "note": "Payments, Nairobi",
  "source": "manual",
  "status": "new",
  "discovery": null,
  "employer_id": null,
  "created_at": "2026-11-07T20:00:00Z"
}
```

**Error responses**

`400` — Bad request

```json
{
  "error": {
    "code": "BAD_REQUEST",
    "message": "Bad request",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

`401` — Missing or invalid API key

```json
{
  "error": {
    "code": "UNAUTHORIZED",
    "message": "Missing or invalid API key",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

`404` — Resource not found

```json
{
  "error": {
    "code": "NOT_FOUND",
    "message": "Resource not found",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

`422` — Validation error

```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "Validation error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f",
    "details": [
      {
        "loc": "query.limit",
        "message": "Input should be less than or equal to 100",
        "type": "less_than_equal"
      }
    ]
  }
}
```

`500` — Unexpected server error

```json
{
  "error": {
    "code": "INTERNAL_ERROR",
    "message": "Unexpected server error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

### `POST /api/v1/employers/suggestions/{suggestion_id}/accept`

**Start tracking a suggested employer** — operation id `accept_employer_suggestion`

Creates the employer from what the page uses. Only works when a supported job board was found and read; otherwise answers 400 and you add the employer by hand with selectors. Answers 409 when the board is already tracked.

**Auth:** send `X-API-Key` when the server has an API key configured.

**Parameters**

| Name | In | Type | Required | Default | Description |
|---|---|---|---|---|---|
| `suggestion_id` | path | integer | yes | — | Suggestion id. |

**Example request**

```http
POST {BASE_URL}/api/v1/employers/suggestions/1/accept
```

**Example response — 201 Successful Response**

```json
{
  "id": 1,
  "name": "Stripe",
  "slug": "stripe",
  "careers_url": "https://stripe.com/jobs",
  "ats_type": "greenhouse",
  "ats_identifier": "stripe",
  "selector_config": null,
  "country": "United States",
  "is_active": true,
  "created_at": "2026-10-12T07:00:00Z",
  "updated_at": "2026-10-12T07:00:00Z"
}
```

**Error responses**

`400` — Bad request

```json
{
  "error": {
    "code": "BAD_REQUEST",
    "message": "Bad request",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

`401` — Missing or invalid API key

```json
{
  "error": {
    "code": "UNAUTHORIZED",
    "message": "Missing or invalid API key",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

`404` — Resource not found

```json
{
  "error": {
    "code": "NOT_FOUND",
    "message": "Resource not found",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

`409` — Conflict with existing data

```json
{
  "error": {
    "code": "CONFLICT",
    "message": "Conflict with existing data",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

`422` — Validation error

```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "Validation error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f",
    "details": [
      {
        "loc": "query.limit",
        "message": "Input should be less than or equal to 100",
        "type": "less_than_equal"
      }
    ]
  }
}
```

`500` — Unexpected server error

```json
{
  "error": {
    "code": "INTERNAL_ERROR",
    "message": "Unexpected server error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

### `POST /api/v1/employers/suggestions/{suggestion_id}/dismiss`

**Dismiss a suggestion** — operation id `dismiss_employer_suggestion`

Keeps it, marked dismissed, so it is not suggested again.

**Auth:** send `X-API-Key` when the server has an API key configured.

**Parameters**

| Name | In | Type | Required | Default | Description |
|---|---|---|---|---|---|
| `suggestion_id` | path | integer | yes | — | Suggestion id. |

**Example request**

```http
POST {BASE_URL}/api/v1/employers/suggestions/1/dismiss
```

**Example response — 200 Successful Response**

```json
{
  "id": 1,
  "careers_url": "https://careers.finserve.africa/",
  "name": "Finserve Africa",
  "note": "Payments, Nairobi",
  "source": "manual",
  "status": "new",
  "discovery": null,
  "employer_id": null,
  "created_at": "2026-11-07T20:00:00Z"
}
```

**Error responses**

`401` — Missing or invalid API key

```json
{
  "error": {
    "code": "UNAUTHORIZED",
    "message": "Missing or invalid API key",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

`404` — Resource not found

```json
{
  "error": {
    "code": "NOT_FOUND",
    "message": "Resource not found",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

`422` — Validation error

```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "Validation error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f",
    "details": [
      {
        "loc": "query.limit",
        "message": "Input should be less than or equal to 100",
        "type": "less_than_equal"
      }
    ]
  }
}
```

`500` — Unexpected server error

```json
{
  "error": {
    "code": "INTERNAL_ERROR",
    "message": "Unexpected server error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

### `DELETE /api/v1/employers/suggestions/{suggestion_id}`

**Remove a suggestion** — operation id `delete_employer_suggestion`

Deletes it from the inbox.

**Auth:** send `X-API-Key` when the server has an API key configured.

**Parameters**

| Name | In | Type | Required | Default | Description |
|---|---|---|---|---|---|
| `suggestion_id` | path | integer | yes | — | Suggestion id. |

**Example request**

```http
DELETE {BASE_URL}/api/v1/employers/suggestions/1
```

**Example response — 204 Successful Response**

_No response body._

**Error responses**

`401` — Missing or invalid API key

```json
{
  "error": {
    "code": "UNAUTHORIZED",
    "message": "Missing or invalid API key",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

`404` — Resource not found

```json
{
  "error": {
    "code": "NOT_FOUND",
    "message": "Resource not found",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

`422` — Validation error

```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "Validation error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f",
    "details": [
      {
        "loc": "query.limit",
        "message": "Input should be less than or equal to 100",
        "type": "less_than_equal"
      }
    ]
  }
}
```

`500` — Unexpected server error

```json
{
  "error": {
    "code": "INTERNAL_ERROR",
    "message": "Unexpected server error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

### `GET /api/v1/employers`

**List employers** — operation id `list_employers`

Paginated list of tracked employers: Kenyan employers first, then by name.

**Parameters**

| Name | In | Type | Required | Default | Description |
|---|---|---|---|---|---|
| `is_active` | query | boolean \| null | no | — | Only employers with this active flag. |
| `ats_type` | query | "greenhouse" \| "lever" \| "ashby" \| "workable" \| "smartrecruiters" \| "generic_html" \| "oracle_cloud" \| "wordpress" \| "workday" \| "taleo" \| "bamboohr" \| "successfactors" \| "cornerstone" \| "postbank" \| "snapstar" \| "peopleshr" \| "wp_rest" \| null | no | — | Only employers using this ATS. |
| `with_jobs` | query | boolean | no | `false` | Only employers that currently have at least one open job. |
| `q` | query | string \| null | no | — | Case-insensitive search in name, slug, careers URL and country. |
| `limit` | query | integer | no | `20` | Maximum number of items to return. (min `1`, max `100`) |
| `offset` | query | integer | no | `0` | Number of items to skip. (min `0`) |

**Example request**

```http
GET {BASE_URL}/api/v1/employers?is_active=true&ats_type=greenhouse&with_jobs=true
```

**Example response — 200 Successful Response**

```json
{
  "items": [
    {
      "id": 1,
      "name": "Stripe",
      "slug": "stripe",
      "careers_url": "https://stripe.com/jobs",
      "ats_type": "greenhouse",
      "ats_identifier": "stripe",
      "selector_config": null,
      "country": "United States",
      "is_active": true,
      "created_at": "2026-10-12T07:00:00Z",
      "updated_at": "2026-10-12T07:00:00Z"
    }
  ],
  "total": 135,
  "limit": 20,
  "offset": 0
}
```

**Error responses**

`422` — Validation error

```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "Validation error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f",
    "details": [
      {
        "loc": "query.limit",
        "message": "Input should be less than or equal to 100",
        "type": "less_than_equal"
      }
    ]
  }
}
```

`500` — Unexpected server error

```json
{
  "error": {
    "code": "INTERNAL_ERROR",
    "message": "Unexpected server error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

### `POST /api/v1/employers`

**Create an employer** — operation id `create_employer`

Registers an employer to be scraped. Requires X-API-Key when auth is enabled.

**Auth:** send `X-API-Key` when the server has an API key configured.

**Request body** (`application/json`)

| Field | Type | Required | Default | Description |
|---|---|---|---|---|
| `name` | string | yes | — | Display name. (min length `1`, max length `200`) |
| `slug` | string | yes | — | Unique URL-safe identifier (lowercase letters, digits, hyphens). (max length `100`, pattern `^[a-z0-9]+(?:-[a-z0-9]+)*$`) |
| `careers_url` | string | yes | — | Public careers page of the employer. |
| `ats_type` | "greenhouse" \| "lever" \| "ashby" \| "workable" \| "smartrecruiters" \| "generic_html" \| "oracle_cloud" \| "wordpress" \| "workday" \| "taleo" \| "bamboohr" \| "successfactors" \| "cornerstone" \| "postbank" \| "snapstar" \| "peopleshr" \| "wp_rest" | yes | — | Which adapter fetches this employer's jobs. |
| `ats_identifier` | string \| null | no | — | Board token / company slug on the ATS. Required unless ats_type is generic_html. |
| `selector_config` | object \| null | no | — | CSS selector configuration; only used when ats_type is generic_html. |
| `country` | string \| null | no | — | Country (free text). |
| `is_active` | boolean | no | `true` | Inactive employers are skipped by ingestion. |

**Example request**

```http
POST {BASE_URL}/api/v1/employers
Content-Type: application/json

{
  "name": "Stripe",
  "slug": "stripe",
  "careers_url": "https://stripe.com/jobs",
  "ats_type": "greenhouse",
  "ats_identifier": "stripe",
  "selector_config": null,
  "country": "United States",
  "is_active": true
}
```

**Example response — 201 Successful Response**

```json
{
  "id": 1,
  "name": "Stripe",
  "slug": "stripe",
  "careers_url": "https://stripe.com/jobs",
  "ats_type": "greenhouse",
  "ats_identifier": "stripe",
  "selector_config": null,
  "country": "United States",
  "is_active": true,
  "created_at": "2026-10-12T07:00:00Z",
  "updated_at": "2026-10-12T07:00:00Z"
}
```

**Error responses**

`400` — Bad request

```json
{
  "error": {
    "code": "BAD_REQUEST",
    "message": "Bad request",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

`401` — Missing or invalid API key

```json
{
  "error": {
    "code": "UNAUTHORIZED",
    "message": "Missing or invalid API key",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

`409` — Conflict with existing data

```json
{
  "error": {
    "code": "CONFLICT",
    "message": "Conflict with existing data",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

`422` — Validation error

```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "Validation error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f",
    "details": [
      {
        "loc": "query.limit",
        "message": "Input should be less than or equal to 100",
        "type": "less_than_equal"
      }
    ]
  }
}
```

`500` — Unexpected server error

```json
{
  "error": {
    "code": "INTERNAL_ERROR",
    "message": "Unexpected server error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

### `GET /api/v1/employers/{employer_id}`

**Get an employer** — operation id `get_employer`

Returns one employer by id.

**Parameters**

| Name | In | Type | Required | Default | Description |
|---|---|---|---|---|---|
| `employer_id` | path | integer | yes | — | Employer id. |

**Example request**

```http
GET {BASE_URL}/api/v1/employers/1
```

**Example response — 200 Successful Response**

```json
{
  "id": 1,
  "name": "Stripe",
  "slug": "stripe",
  "careers_url": "https://stripe.com/jobs",
  "ats_type": "greenhouse",
  "ats_identifier": "stripe",
  "selector_config": null,
  "country": "United States",
  "is_active": true,
  "created_at": "2026-10-12T07:00:00Z",
  "updated_at": "2026-10-12T07:00:00Z"
}
```

**Error responses**

`404` — Resource not found

```json
{
  "error": {
    "code": "NOT_FOUND",
    "message": "Resource not found",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

`422` — Validation error

```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "Validation error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f",
    "details": [
      {
        "loc": "query.limit",
        "message": "Input should be less than or equal to 100",
        "type": "less_than_equal"
      }
    ]
  }
}
```

`500` — Unexpected server error

```json
{
  "error": {
    "code": "INTERNAL_ERROR",
    "message": "Unexpected server error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

### `PATCH /api/v1/employers/{employer_id}`

**Update an employer** — operation id `update_employer`

Partially updates an employer; only the fields sent are changed. Requires X-API-Key when auth is enabled.

**Auth:** send `X-API-Key` when the server has an API key configured.

**Parameters**

| Name | In | Type | Required | Default | Description |
|---|---|---|---|---|---|
| `employer_id` | path | integer | yes | — | Employer id. |

**Request body** (`application/json`)

| Field | Type | Required | Default | Description |
|---|---|---|---|---|
| `name` | string \| null | no | — | Display name. |
| `slug` | string \| null | no | — | Unique URL-safe identifier. |
| `careers_url` | string \| null | no | — | Public careers page. |
| `ats_type` | "greenhouse" \| "lever" \| "ashby" \| "workable" \| "smartrecruiters" \| "generic_html" \| "oracle_cloud" \| "wordpress" \| "workday" \| "taleo" \| "bamboohr" \| "successfactors" \| "cornerstone" \| "postbank" \| "snapstar" \| "peopleshr" \| "wp_rest" \| null | no | — | Adapter type. |
| `ats_identifier` | string \| null | no | — | Board token / company slug. |
| `selector_config` | object \| null | no | — | CSS selector configuration (generic_html). |
| `country` | string \| null | no | — | Country. |
| `is_active` | boolean \| null | no | — | Whether ingestion should fetch this employer. |

**Example request**

```http
PATCH {BASE_URL}/api/v1/employers/1
Content-Type: application/json

{
  "name": "Stripe",
  "slug": "stripe",
  "careers_url": "https://stripe.com/jobs",
  "ats_type": "greenhouse",
  "ats_identifier": "stripe",
  "selector_config": null,
  "country": "United States",
  "is_active": false
}
```

**Example response — 200 Successful Response**

```json
{
  "id": 1,
  "name": "Stripe",
  "slug": "stripe",
  "careers_url": "https://stripe.com/jobs",
  "ats_type": "greenhouse",
  "ats_identifier": "stripe",
  "selector_config": null,
  "country": "United States",
  "is_active": true,
  "created_at": "2026-10-12T07:00:00Z",
  "updated_at": "2026-10-12T07:00:00Z"
}
```

**Error responses**

`400` — Bad request

```json
{
  "error": {
    "code": "BAD_REQUEST",
    "message": "Bad request",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

`401` — Missing or invalid API key

```json
{
  "error": {
    "code": "UNAUTHORIZED",
    "message": "Missing or invalid API key",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

`404` — Resource not found

```json
{
  "error": {
    "code": "NOT_FOUND",
    "message": "Resource not found",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

`409` — Conflict with existing data

```json
{
  "error": {
    "code": "CONFLICT",
    "message": "Conflict with existing data",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

`422` — Validation error

```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "Validation error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f",
    "details": [
      {
        "loc": "query.limit",
        "message": "Input should be less than or equal to 100",
        "type": "less_than_equal"
      }
    ]
  }
}
```

`500` — Unexpected server error

```json
{
  "error": {
    "code": "INTERNAL_ERROR",
    "message": "Unexpected server error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

### `DELETE /api/v1/employers/{employer_id}`

**Delete an employer** — operation id `delete_employer`

Deletes the employer **and all of its jobs** (cascade). Prefer PATCH is_active=false to merely stop scraping. Requires X-API-Key when auth is enabled.

**Auth:** send `X-API-Key` when the server has an API key configured.

**Parameters**

| Name | In | Type | Required | Default | Description |
|---|---|---|---|---|---|
| `employer_id` | path | integer | yes | — | Employer id. |

**Example request**

```http
DELETE {BASE_URL}/api/v1/employers/1
```

**Example response — 204 Successful Response**

_No response body._

**Error responses**

`401` — Missing or invalid API key

```json
{
  "error": {
    "code": "UNAUTHORIZED",
    "message": "Missing or invalid API key",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

`404` — Resource not found

```json
{
  "error": {
    "code": "NOT_FOUND",
    "message": "Resource not found",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

`422` — Validation error

```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "Validation error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f",
    "details": [
      {
        "loc": "query.limit",
        "message": "Input should be less than or equal to 100",
        "type": "less_than_equal"
      }
    ]
  }
}
```

`500` — Unexpected server error

```json
{
  "error": {
    "code": "INTERNAL_ERROR",
    "message": "Unexpected server error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

## Jobs

Job postings with freshness tracking (open/closed).

### `GET /api/v1/jobs`

**Search jobs** — operation id `list_jobs`

Filterable, sortable, paginated list of live jobs (closed and expired jobs are never returned). Kenyan jobs (`is_kenya`) are listed before all others unless `kenya_first=false`; within each group, jobs matching your role keywords (`role_match`) come first unless `role_first=false`; then the chosen `sort` applies. Use `region` to restrict to one side.

**Parameters**

| Name | In | Type | Required | Default | Description |
|---|---|---|---|---|---|
| `q` | query | string \| null | no | — | Case-insensitive search in title, description and employer name. |
| `employer_id` | query | integer \| null | no | — | Only jobs of this employer. |
| `location` | query | string \| null | no | — | Case-insensitive substring of the location. |
| `remote` | query | boolean \| null | no | — | Only remote (true) or on-site (false) jobs. |
| `employment_type` | query | string \| null | no | — | Exact employment type, case-insensitive. |
| `first_seen_from` | query | string (date-time) \| null | no | — | First seen at or after this ISO 8601 time (naive = UTC). |
| `first_seen_to` | query | string (date-time) \| null | no | — | First seen at or before this ISO 8601 time (naive = UTC). |
| `sort` | query | "first_seen_at" \| "-first_seen_at" \| "last_seen_at" \| "-last_seen_at" \| "title" \| "-title" | no | `"-first_seen_at"` | Sort field; prefix '-' for descending. |
| `region` | query | "kenya" \| "other" \| null | no | — | Only Kenyan jobs ('kenya') or only jobs elsewhere ('other'). |
| `kenya_first` | query | boolean | no | `true` | List Kenyan jobs before others, then apply `sort`. |
| `role_first` | query | boolean | no | `true` | Within each group, list jobs related to your role first (title match before description match), then apply `sort`. |
| `collapse_duplicates` | query | boolean | no | `false` | Show one posting per vacancy: postings with the same employer, title and location are folded into the newest, and `duplicates` says how many. |
| `limit` | query | integer | no | `20` | Maximum number of items to return. (min `1`, max `100`) |
| `offset` | query | integer | no | `0` | Number of items to skip. (min `0`) |

**Example request**

```http
GET {BASE_URL}/api/v1/jobs?q=java&employer_id=1&location=Nairobi
```

**Example response — 200 Successful Response**

```json
{
  "items": [
    {
      "id": 101,
      "employer_id": 1,
      "employer_name": "Stripe",
      "external_id": "5832104",
      "title": "Senior Backend Engineer (Java)",
      "location": "Nairobi, Kenya",
      "is_remote": false,
      "department": "Engineering",
      "employment_type": "Full-time",
      "description_text": "We are looking for an engineer to...",
      "url": "https://boards.greenhouse.io/stripe/jobs/5832104",
      "posted_at": "2026-10-10T08:00:00Z",
      "expires_at": "2026-11-15T00:00:00Z",
      "salary_text": "KES 300,000 - 450,000",
      "status": "open",
      "first_seen_at": "2026-10-11T06:00:00Z",
      "last_seen_at": "2026-10-12T06:00:00Z",
      "closed_at": null,
      "duplicates": 0,
      "role_match": true,
      "is_kenya": true
    }
  ],
  "total": 135,
  "limit": 20,
  "offset": 0
}
```

**Error responses**

`422` — Validation error

```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "Validation error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f",
    "details": [
      {
        "loc": "query.limit",
        "message": "Input should be less than or equal to 100",
        "type": "less_than_equal"
      }
    ]
  }
}
```

`500` — Unexpected server error

```json
{
  "error": {
    "code": "INTERNAL_ERROR",
    "message": "Unexpected server error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

### `GET /api/v1/jobs/new`

**Jobs first seen recently** — operation id `list_new_jobs`

Open jobs first seen at or after `since` (default: the last 24 hours), Kenyan jobs first, then jobs related to your role.

**Parameters**

| Name | In | Type | Required | Default | Description |
|---|---|---|---|---|---|
| `since` | query | string (date-time) \| null | no | — | ISO 8601 timestamp (naive = UTC). Defaults to 24 hours ago. |
| `region` | query | "kenya" \| "other" \| null | no | — | Only Kenyan jobs ('kenya') or only jobs elsewhere ('other'). |
| `limit` | query | integer | no | `20` | Maximum number of items to return. (min `1`, max `100`) |
| `offset` | query | integer | no | `0` | Number of items to skip. (min `0`) |

**Example request**

```http
GET {BASE_URL}/api/v1/jobs/new?since=2026-10-11T00:00:00Z&region=kenya&limit=20
```

**Example response — 200 Successful Response**

```json
{
  "items": [
    {
      "id": 101,
      "employer_id": 1,
      "employer_name": "Stripe",
      "external_id": "5832104",
      "title": "Senior Backend Engineer (Java)",
      "location": "Nairobi, Kenya",
      "is_remote": false,
      "department": "Engineering",
      "employment_type": "Full-time",
      "description_text": "We are looking for an engineer to...",
      "url": "https://boards.greenhouse.io/stripe/jobs/5832104",
      "posted_at": "2026-10-10T08:00:00Z",
      "expires_at": "2026-11-15T00:00:00Z",
      "salary_text": "KES 300,000 - 450,000",
      "status": "open",
      "first_seen_at": "2026-10-11T06:00:00Z",
      "last_seen_at": "2026-10-12T06:00:00Z",
      "closed_at": null,
      "duplicates": 0,
      "role_match": true,
      "is_kenya": true
    }
  ],
  "total": 135,
  "limit": 20,
  "offset": 0
}
```

**Error responses**

`422` — Validation error

```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "Validation error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f",
    "details": [
      {
        "loc": "query.limit",
        "message": "Input should be less than or equal to 100",
        "type": "less_than_equal"
      }
    ]
  }
}
```

`500` — Unexpected server error

```json
{
  "error": {
    "code": "INTERNAL_ERROR",
    "message": "Unexpected server error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

### `GET /api/v1/jobs/export.csv`

**Export jobs as CSV** — operation id `export_jobs_csv`

The same filters and ordering as `GET /jobs`, as a CSV download (up to 5000 rows, no paging).

**Parameters**

| Name | In | Type | Required | Default | Description |
|---|---|---|---|---|---|
| `q` | query | string \| null | no | — | Search text. |
| `employer_id` | query | integer \| null | no | — | Only this employer. |
| `location` | query | string \| null | no | — | Location substring. |
| `remote` | query | boolean \| null | no | — | Only remote / on-site jobs. |
| `employment_type` | query | string \| null | no | — | Exact employment type. |
| `region` | query | "kenya" \| "other" \| null | no | — | 'kenya' or 'other'. |
| `sort` | query | "first_seen_at" \| "-first_seen_at" \| "last_seen_at" \| "-last_seen_at" \| "title" \| "-title" | no | `"-first_seen_at"` | Sort field; '-' prefix = descending. |
| `collapse_duplicates` | query | boolean | no | `false` | One posting per vacancy. |

**Example request**

```http
GET {BASE_URL}/api/v1/jobs/export.csv?q=java&employer_id=1&location=Nairobi
```

**Example response — 200 CSV document.**

_No response body._

**Error responses**

`422` — Validation error

```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "Validation error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f",
    "details": [
      {
        "loc": "query.limit",
        "message": "Input should be less than or equal to 100",
        "type": "less_than_equal"
      }
    ]
  }
}
```

`500` — Unexpected server error

```json
{
  "error": {
    "code": "INTERNAL_ERROR",
    "message": "Unexpected server error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

### `GET /api/v1/jobs/{job_id}/privacy`

**Sensitive data an application asks for** — operation id `get_job_privacy`

Flags adverts that ask for an ID number, passport, payslip or bank statement, gender, age, marital status, religion, ethnicity, a photo, medical details or statutory numbers, using plain text rules (no model). It only sees the advert: record what an application form asks for on the employer with `selector_config.sensitive_application` (a list of short notes) and it is shown on all of that employer's jobs.

**Parameters**

| Name | In | Type | Required | Default | Description |
|---|---|---|---|---|---|
| `job_id` | path | integer | yes | — | Job id. |

**Example request**

```http
GET {BASE_URL}/api/v1/jobs/101/privacy
```

**Example response — 200 Successful Response**

```json
{
  "job_id": 101,
  "flags": [
    {
      "kind": "national_id",
      "label": "National ID or identity number",
      "severity": "high",
      "source": "advert",
      "snippet": "...attach a copy of your National ID and payslip..."
    }
  ]
}
```

**Error responses**

`404` — Resource not found

```json
{
  "error": {
    "code": "NOT_FOUND",
    "message": "Resource not found",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

`422` — Validation error

```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "Validation error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f",
    "details": [
      {
        "loc": "query.limit",
        "message": "Input should be less than or equal to 100",
        "type": "less_than_equal"
      }
    ]
  }
}
```

`500` — Unexpected server error

```json
{
  "error": {
    "code": "INTERNAL_ERROR",
    "message": "Unexpected server error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

### `GET /api/v1/jobs/{job_id}`

**Get a job** — operation id `get_job`

Returns one live job by id. Closed or expired jobs answer 404.

**Parameters**

| Name | In | Type | Required | Default | Description |
|---|---|---|---|---|---|
| `job_id` | path | integer | yes | — | Job id. |

**Example request**

```http
GET {BASE_URL}/api/v1/jobs/101
```

**Example response — 200 Successful Response**

```json
{
  "id": 101,
  "employer_id": 1,
  "employer_name": "Stripe",
  "external_id": "5832104",
  "title": "Senior Backend Engineer (Java)",
  "location": "Nairobi, Kenya",
  "is_remote": false,
  "department": "Engineering",
  "employment_type": "Full-time",
  "description_text": "We are looking for an engineer to...",
  "url": "https://boards.greenhouse.io/stripe/jobs/5832104",
  "posted_at": "2026-10-10T08:00:00Z",
  "expires_at": "2026-11-15T00:00:00Z",
  "salary_text": "KES 300,000 - 450,000",
  "status": "open",
  "first_seen_at": "2026-10-11T06:00:00Z",
  "last_seen_at": "2026-10-12T06:00:00Z",
  "closed_at": null,
  "duplicates": 0,
  "role_match": true,
  "is_kenya": true
}
```

**Error responses**

`404` — Resource not found

```json
{
  "error": {
    "code": "NOT_FOUND",
    "message": "Resource not found",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

`422` — Validation error

```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "Validation error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f",
    "details": [
      {
        "loc": "query.limit",
        "message": "Input should be less than or equal to 100",
        "type": "less_than_equal"
      }
    ]
  }
}
```

`500` — Unexpected server error

```json
{
  "error": {
    "code": "INTERNAL_ERROR",
    "message": "Unexpected server error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

### `GET /api/v1/jobs/{job_id}/history`

**Get what changed in a job posting** — operation id `get_job_history`

Edits the employer made to this posting since Job Radar first saw it: changed title, location, employment type, salary and deadline, plus a line diff of the description. Newest first; empty when the posting never changed.

**Parameters**

| Name | In | Type | Required | Default | Description |
|---|---|---|---|---|---|
| `job_id` | path | integer | yes | — | Job id. |

**Example request**

```http
GET {BASE_URL}/api/v1/jobs/101/history
```

**Example response — 200 Successful Response**

```json
{
  "job_id": 101,
  "changes": [
    {
      "changed_at": "2026-10-12T06:00:00Z",
      "fields": [
        {
          "field": "expires_at",
          "before": "2026-10-30",
          "after": "2026-11-15"
        }
      ],
      "description_diff": [
        {
          "op": "+",
          "text": "Apply by 15 Nov"
        }
      ]
    }
  ]
}
```

**Error responses**

`404` — Resource not found

```json
{
  "error": {
    "code": "NOT_FOUND",
    "message": "Resource not found",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

`422` — Validation error

```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "Validation error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f",
    "details": [
      {
        "loc": "query.limit",
        "message": "Input should be less than or equal to 100",
        "type": "less_than_equal"
      }
    ]
  }
}
```

`500` — Unexpected server error

```json
{
  "error": {
    "code": "INTERNAL_ERROR",
    "message": "Unexpected server error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

## Hunt

Your job hunt: jobs analysed against your role profile, with saved / applied decisions.

### `GET /api/v1/hunt`

**Job-hunt analysis** — operation id `get_hunt`

Every live job analysed against your hunt profile: role group, fit score with reasons, detected tech stack, salary / deadline as published, work arrangement, employment type, whether it is confirmed open, and your saved / applied / ruled-out decision. Sorted best fit first. Jobs outside your criteria are included with `filtered_reason` set so the client can group them. Nothing is invented: values a posting does not state are null or 'not stated'.

**Example request**

```http
GET {BASE_URL}/api/v1/hunt
```

**Example response — 200 Successful Response**

```json
{
  "generated_at": "2026-10-12T09:00:00Z",
  "total": 82,
  "categories": [
    {
      "id": 1,
      "name": "Java Backend Development"
    }
  ],
  "priority_stack": [
    "string"
  ],
  "items": [
    {
      "job_id": 101,
      "employer_id": 1,
      "employer_name": "Safaricom",
      "title": "Senior Java Developer",
      "location": "Nairobi, Kenya",
      "location_tier": "Nairobi",
      "arrangement": "hybrid",
      "employment_class": "permanent / full-time",
      "salary": "KES 250,000 - 350,000 gross per month",
      "posted_at": "2026-10-05T00:00:00Z",
      "expires_at": "2026-10-30T00:00:00Z",
      "days_left": 18,
      "apply_url": "https://careers.example.co.ke/job/123",
      "category_id": 1,
      "category_name": "Java Backend Development",
      "score": 82,
      "reasons": [
        "string"
      ],
      "stack": [
        "string"
      ],
      "first_seen_at": "2026-10-11T06:00:00Z",
      "experience_years": 5,
      "seniority": "mid",
      "cv_match": {
        "matched": [
          "Java"
        ],
        "missing": [
          "Kafka"
        ],
        "score": 75
      },
      "skills": [
        {
          "name": "Kafka",
          "level": "required",
          "yours": false
        }
      ],
      "flags": [
        "string"
      ],
      "filtered_reason": "Contract / short-term / internship",
      "verification": "confirmed",
      "verification_reason": "Listed on the employer's page; deadline in the future",
      "duplicates": 2,
      "decision": "saved",
      "note": "Applied via careers portal 12 Oct",
      "previous_application": null,
      "apply_email": "jobs@bank.example",
      "apply_subject": "AI-IE/IID/2026"
    }
  ]
}
```

**Error responses**

`500` — Unexpected server error

```json
{
  "error": {
    "code": "INTERNAL_ERROR",
    "message": "Unexpected server error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

### `GET /api/v1/hunt/jobs/{job_id}`

**Fit analysis of one job** — operation id `get_hunt_job`

The same analysis `GET /hunt` gives every job (score and reasons, role group, city, work arrangement, skills split into yours and the gap), for a single live job. Closed or expired jobs answer 404.

**Parameters**

| Name | In | Type | Required | Default | Description |
|---|---|---|---|---|---|
| `job_id` | path | integer | yes | — | Job id. |

**Example request**

```http
GET {BASE_URL}/api/v1/hunt/jobs/101
```

**Example response — 200 Successful Response**

```json
{
  "job_id": 101,
  "employer_id": 1,
  "employer_name": "Safaricom",
  "title": "Senior Java Developer",
  "location": "Nairobi, Kenya",
  "location_tier": "Nairobi",
  "arrangement": "hybrid",
  "employment_class": "permanent / full-time",
  "salary": "KES 250,000 - 350,000 gross per month",
  "posted_at": "2026-10-05T00:00:00Z",
  "expires_at": "2026-10-30T00:00:00Z",
  "days_left": 18,
  "apply_url": "https://careers.example.co.ke/job/123",
  "category_id": 1,
  "category_name": "Java Backend Development",
  "score": 82,
  "reasons": [
    "string"
  ],
  "stack": [
    "string"
  ],
  "first_seen_at": "2026-10-11T06:00:00Z",
  "experience_years": 5,
  "seniority": "mid",
  "cv_match": {
    "matched": [
      "Java"
    ],
    "missing": [
      "Kafka"
    ],
    "score": 75
  },
  "skills": [
    {
      "name": "Kafka",
      "level": "required",
      "yours": false
    }
  ],
  "flags": [
    "string"
  ],
  "filtered_reason": "Contract / short-term / internship",
  "verification": "confirmed",
  "verification_reason": "Listed on the employer's page; deadline in the future",
  "duplicates": 2,
  "decision": "saved",
  "note": "Applied via careers portal 12 Oct",
  "previous_application": null,
  "apply_email": "jobs@bank.example",
  "apply_subject": "AI-IE/IID/2026"
}
```

**Error responses**

`404` — Resource not found

```json
{
  "error": {
    "code": "NOT_FOUND",
    "message": "Resource not found",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

`422` — Validation error

```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "Validation error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f",
    "details": [
      {
        "loc": "query.limit",
        "message": "Input should be less than or equal to 100",
        "type": "less_than_equal"
      }
    ]
  }
}
```

`500` — Unexpected server error

```json
{
  "error": {
    "code": "INTERNAL_ERROR",
    "message": "Unexpected server error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

### `GET /api/v1/hunt/weekly-review`

**This week against last week** — operation id `get_weekly_review`

How many jobs you saved, applied to, took to interview, got offers for or were rejected from, and how many new matching postings appeared: this week (Monday until now, UTC) and the previous week. Stage counts come from the history in your tracker.

**Example request**

```http
GET {BASE_URL}/api/v1/hunt/weekly-review
```

**Example response — 200 Successful Response**

```json
{
  "week_start": "2026-10-12T00:00:00Z",
  "this_week": {
    "applied": 3,
    "interviews": 1,
    "new_matches": 6,
    "offers": 0,
    "rejected": 1,
    "saved": 4
  },
  "last_week": {
    "applied": 3,
    "interviews": 1,
    "new_matches": 6,
    "offers": 0,
    "rejected": 1,
    "saved": 4
  }
}
```

**Error responses**

`500` — Unexpected server error

```json
{
  "error": {
    "code": "INTERNAL_ERROR",
    "message": "Unexpected server error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

### `GET /api/v1/hunt/tracker`

**Application tracker** — operation id `get_tracker`

Every job you decided on, with its pipeline stage (saved, applied, interview, offer, rejected), notes, follow-up day, deadline and stage history. Ruled-out jobs are left out unless asked for.

**Parameters**

| Name | In | Type | Required | Default | Description |
|---|---|---|---|---|---|
| `include_ruled_out` | query | boolean | no | `false` | Also list jobs you ruled out. |

**Example request**

```http
GET {BASE_URL}/api/v1/hunt/tracker?include_ruled_out=false
```

**Example response — 200 Successful Response**

```json
{
  "generated_at": "2026-10-12T09:00:00Z",
  "stages": [
    "saved"
  ],
  "items": [
    {
      "job_id": 101,
      "employer_id": 1,
      "employer_name": "Safaricom",
      "title": "Senior Java Developer",
      "location": "Nairobi, Kenya",
      "url": "https://careers.example.com/jobs/1",
      "decision": "applied",
      "note": "Referred by a friend",
      "follow_up_on": "2026-10-20",
      "is_live": true,
      "expires_at": null,
      "closed_at": null,
      "days_left": 9,
      "stage_changed_at": "2026-10-12T09:00:00Z",
      "history": [
        {
          "stage": "applied",
          "at": "2026-10-12T09:00:00Z"
        }
      ],
      "contacts": [
        {
          "name": "Jane Wanjiru",
          "role": "Talent partner",
          "email": "jane@example.co.ke",
          "phone": "+254 700 000000"
        }
      ],
      "interviews": [
        {
          "at": "2026-10-20T07:00:00Z",
          "kind": "Technical interview",
          "notes": "Bring laptop for pairing"
        }
      ],
      "checklist": [
        {
          "text": "Tailor your CV",
          "done": false
        }
      ]
    }
  ]
}
```

**Error responses**

`422` — Validation error

```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "Validation error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f",
    "details": [
      {
        "loc": "query.limit",
        "message": "Input should be less than or equal to 100",
        "type": "less_than_equal"
      }
    ]
  }
}
```

`500` — Unexpected server error

```json
{
  "error": {
    "code": "INTERNAL_ERROR",
    "message": "Unexpected server error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

### `GET /api/v1/hunt/applications.pdf`

**Your applications as a PDF** — operation id `get_applications_pdf`

One row per job you applied for, oldest application first: #, employer, job title (linked to the posting), location, date of application, closing day, status, follow-up day and note, with counts per stage at the top. Landscape A4, header row repeated on every page, pages numbered. Dates are shown in the configured time zone.

**Parameters**

| Name | In | Type | Required | Default | Description |
|---|---|---|---|---|---|
| `stage` | query | "applied" \| "interview" \| "offer" \| "rejected" \| null | no | — | Only applications now at this stage. Empty = every job you applied for. |

**Example request**

```http
GET {BASE_URL}/api/v1/hunt/applications.pdf?stage=interview
```

**Example response — 200 The PDF report.**

_No response body._

**Error responses**

`422` — Validation error

```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "Validation error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f",
    "details": [
      {
        "loc": "query.limit",
        "message": "Input should be less than or equal to 100",
        "type": "less_than_equal"
      }
    ]
  }
}
```

`500` — Unexpected server error

```json
{
  "error": {
    "code": "INTERNAL_ERROR",
    "message": "Unexpected server error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

### `POST /api/v1/hunt/applications/email`

**E-mail your applications as a PDF** — operation id `email_applications_pdf`

Sends the same PDF as an attachment through the SMTP account set up in the backend .env. `to` is one plain address (empty = your notification address). Answers 400 when no valid address or no mail setup exists, and 503 when the mail server refuses or cannot be reached. Requires X-API-Key when auth is enabled.

**Auth:** send `X-API-Key` when the server has an API key configured.

**Request body** (`application/json`)

| Field | Type | Required | Default | Description |
|---|---|---|---|---|
| `to` | string \| null | no | — | Where to send the PDF: one plain e-mail address. Empty = the address set under Settings > Notifications. |
| `message` | string \| null | no | — | A few words to put above the attachment in the e-mail. |
| `stage` | "applied" \| "interview" \| "offer" \| "rejected" \| null | no | — | Only applications now at this stage. Empty = every job you applied for. |

**Example request**

```http
POST {BASE_URL}/api/v1/hunt/applications/email
Content-Type: application/json

{
  "to": "me@example.com",
  "message": "Here are my applications so far.",
  "stage": "interview"
}
```

**Example response — 200 Successful Response**

```json
{
  "sent_to": "me@example.com",
  "attachment": "job-applications-2026-11-10.pdf",
  "applications": 3
}
```

**Error responses**

`400` — Bad request

```json
{
  "error": {
    "code": "BAD_REQUEST",
    "message": "Bad request",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

`401` — Missing or invalid API key

```json
{
  "error": {
    "code": "UNAUTHORIZED",
    "message": "Missing or invalid API key",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

`422` — Validation error

```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "Validation error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f",
    "details": [
      {
        "loc": "query.limit",
        "message": "Input should be less than or equal to 100",
        "type": "less_than_equal"
      }
    ]
  }
}
```

`503` — Service unavailable

```json
{
  "error": {
    "code": "SERVICE_UNAVAILABLE",
    "message": "Service unavailable",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

`500` — Unexpected server error

```json
{
  "error": {
    "code": "INTERNAL_ERROR",
    "message": "Unexpected server error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

### `GET /api/v1/hunt/calendar.ics`

**Deadlines and follow-ups as a calendar file** — operation id `get_hunt_calendar`

An iCalendar (.ics) file with the deadline of every saved, applied or interview-stage job that is still open, plus your follow-up days. Import it into any calendar app or subscribe to this URL.

**Example request**

```http
GET {BASE_URL}/api/v1/hunt/calendar.ics
```

**Example response — 200 iCalendar document.**

_No response body._

**Error responses**

`500` — Unexpected server error

```json
{
  "error": {
    "code": "INTERNAL_ERROR",
    "message": "Unexpected server error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

### `PUT /api/v1/hunt/decisions`

**Save / mark applied / rule out a job** — operation id `set_hunt_decision`

Stores your decision for a job (replacing any previous one) and records stage changes in its history. Applied and ruled-out jobs are hidden from the hunt by default. Requires X-API-Key when auth is enabled.

**Auth:** send `X-API-Key` when the server has an API key configured.

**Request body** (`application/json`)

| Field | Type | Required | Default | Description |
|---|---|---|---|---|
| `job_id` | integer | yes | — | Job to decide on. |
| `decision` | "saved" \| "applied" \| "interview" \| "offer" \| "rejected" \| "ruled_out" | yes | — | saved, applied, interview, offer, rejected or ruled_out. |
| `note` | string \| null | no | — | Optional note. |
| `follow_up_on` | string (date) \| null | no | — | Day you want to be reminded to follow up (shown in the digest and calendar). Omit to keep the current one; send null to clear it. |
| `contacts` | Contact[] \| null | no | — | People you deal with for this job (omit to keep). |
| `interviews` | Interview[] \| null | no | — | Interviews scheduled (omit to keep). |
| `checklist` | ChecklistItem[] \| null | no | — | Preparation checklist (omit to keep; new jobs start with a default one). |

**Example request**

```http
PUT {BASE_URL}/api/v1/hunt/decisions
Content-Type: application/json

{
  "job_id": 101,
  "decision": "applied",
  "note": "Applied 12 Oct",
  "follow_up_on": "2026-10-20",
  "contacts": [
    {
      "name": "Jane Wanjiru",
      "role": "Talent partner"
    }
  ],
  "interviews": [
    {
      "at": "2026-10-20T07:00:00Z",
      "kind": "Technical interview"
    }
  ],
  "checklist": [
    {
      "done": false,
      "text": "Tailor your CV"
    }
  ]
}
```

**Example response — 200 Successful Response**

```json
{
  "job_id": 101,
  "decision": "applied",
  "note": "Applied 12 Oct",
  "follow_up_on": "2026-10-20",
  "contacts": [
    {
      "name": "Jane Wanjiru",
      "role": "Talent partner",
      "email": "jane@example.co.ke",
      "phone": "+254 700 000000"
    }
  ],
  "interviews": [
    {
      "at": "2026-10-20T07:00:00Z",
      "kind": "Technical interview",
      "notes": "Bring laptop for pairing"
    }
  ],
  "checklist": [
    {
      "text": "Tailor your CV",
      "done": false
    }
  ]
}
```

**Error responses**

`401` — Missing or invalid API key

```json
{
  "error": {
    "code": "UNAUTHORIZED",
    "message": "Missing or invalid API key",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

`404` — Resource not found

```json
{
  "error": {
    "code": "NOT_FOUND",
    "message": "Resource not found",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

`422` — Validation error

```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "Validation error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f",
    "details": [
      {
        "loc": "query.limit",
        "message": "Input should be less than or equal to 100",
        "type": "less_than_equal"
      }
    ]
  }
}
```

`500` — Unexpected server error

```json
{
  "error": {
    "code": "INTERNAL_ERROR",
    "message": "Unexpected server error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

### `DELETE /api/v1/hunt/decisions/{job_id}`

**Clear your decision about a job** — operation id `clear_hunt_decision`

Removes the saved / applied / ruled-out mark. Requires X-API-Key when auth is enabled.

**Auth:** send `X-API-Key` when the server has an API key configured.

**Parameters**

| Name | In | Type | Required | Default | Description |
|---|---|---|---|---|---|
| `job_id` | path | integer | yes | — | Job id. |

**Example request**

```http
DELETE {BASE_URL}/api/v1/hunt/decisions/101
```

**Example response — 204 Successful Response**

_No response body._

**Error responses**

`401` — Missing or invalid API key

```json
{
  "error": {
    "code": "UNAUTHORIZED",
    "message": "Missing or invalid API key",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

`404` — Resource not found

```json
{
  "error": {
    "code": "NOT_FOUND",
    "message": "Resource not found",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

`422` — Validation error

```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "Validation error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f",
    "details": [
      {
        "loc": "query.limit",
        "message": "Input should be less than or equal to 100",
        "type": "less_than_equal"
      }
    ]
  }
}
```

`500` — Unexpected server error

```json
{
  "error": {
    "code": "INTERNAL_ERROR",
    "message": "Unexpected server error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

## Stats

Aggregations: top titles, employers, trends, skills, summary.

### `GET /api/v1/stats/top-titles`

**Most frequently posted titles** — operation id `get_top_titles`

Normalised job titles with the number of postings first seen in the date range. Titles related to your role keywords come first (`role_first`), then the most frequent.

**Parameters**

| Name | In | Type | Required | Default | Description |
|---|---|---|---|---|---|
| `role_first` | query | boolean | no | `true` | List titles related to your role first, then by frequency. |
| `limit` | query | integer | no | `10` | Maximum number of rows to return. (min `1`, max `100`) |
| `from` | query | string (date-time) \| null | no | — | Range start, ISO 8601 (naive = UTC). Default: 30 days before `to`. |
| `to` | query | string (date-time) \| null | no | — | Range end, ISO 8601 (naive = UTC). Default: now. |
| `region` | query | "kenya" \| "other" \| null | no | — | Only Kenyan jobs ('kenya') or only jobs elsewhere ('other'). Default: all. |

**Example request**

```http
GET {BASE_URL}/api/v1/stats/top-titles?role_first=true&limit=10&from=2026-09-12T00:00:00Z
```

**Example response — 200 Successful Response**

```json
{
  "from": "2026-09-12T00:00:00Z",
  "to": "2026-10-12T00:00:00Z",
  "items": [
    {
      "title": "senior backend engineer",
      "count": 14,
      "role_match": true
    }
  ]
}
```

**Error responses**

`400` — Bad request

```json
{
  "error": {
    "code": "BAD_REQUEST",
    "message": "Bad request",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

`422` — Validation error

```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "Validation error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f",
    "details": [
      {
        "loc": "query.limit",
        "message": "Input should be less than or equal to 100",
        "type": "less_than_equal"
      }
    ]
  }
}
```

`500` — Unexpected server error

```json
{
  "error": {
    "code": "INTERNAL_ERROR",
    "message": "Unexpected server error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

### `GET /api/v1/stats/top-employers`

**Employers with the most postings** — operation id `get_top_employers`

Employers ranked by number of postings first seen in the date range.

**Parameters**

| Name | In | Type | Required | Default | Description |
|---|---|---|---|---|---|
| `limit` | query | integer | no | `10` | Maximum number of rows to return. (min `1`, max `100`) |
| `from` | query | string (date-time) \| null | no | — | Range start, ISO 8601 (naive = UTC). Default: 30 days before `to`. |
| `to` | query | string (date-time) \| null | no | — | Range end, ISO 8601 (naive = UTC). Default: now. |
| `region` | query | "kenya" \| "other" \| null | no | — | Only Kenyan jobs ('kenya') or only jobs elsewhere ('other'). Default: all. |

**Example request**

```http
GET {BASE_URL}/api/v1/stats/top-employers?limit=10&from=2026-09-12T00:00:00Z&to=2026-10-12T00:00:00Z
```

**Example response — 200 Successful Response**

```json
{
  "from": "2026-09-12T00:00:00Z",
  "to": "2026-10-12T00:00:00Z",
  "items": [
    {
      "employer_id": 1,
      "employer_name": "Stripe",
      "count": 23
    }
  ]
}
```

**Error responses**

`400` — Bad request

```json
{
  "error": {
    "code": "BAD_REQUEST",
    "message": "Bad request",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

`422` — Validation error

```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "Validation error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f",
    "details": [
      {
        "loc": "query.limit",
        "message": "Input should be less than or equal to 100",
        "type": "less_than_equal"
      }
    ]
  }
}
```

`500` — Unexpected server error

```json
{
  "error": {
    "code": "INTERNAL_ERROR",
    "message": "Unexpected server error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

### `GET /api/v1/stats/trends`

**Weekly hiring trends** — operation id `get_trends`

Postings first seen and postings detected as gone, per week, overall and for the employers with the most new postings. Includes closed postings, so it shows history (unlike the live-only counts elsewhere).

**Parameters**

| Name | In | Type | Required | Default | Description |
|---|---|---|---|---|---|
| `weeks` | query | integer | no | `12` | How many weeks to cover. (min `2`, max `52`) |
| `region` | query | "kenya" \| "other" \| null | no | — | Only Kenyan ('kenya') or only other jobs ('other'). |

**Example request**

```http
GET {BASE_URL}/api/v1/stats/trends?weeks=12&region=kenya
```

**Example response — 200 Successful Response**

```json
{
  "weeks": [
    "2026-10-12T07:00:00Z"
  ],
  "new_per_week": [
    1
  ],
  "closed_per_week": [
    1
  ],
  "employers": [
    {
      "employer_id": 1,
      "employer_name": "Safaricom",
      "total": 24,
      "new_per_week": [
        1
      ]
    }
  ]
}
```

**Error responses**

`400` — Bad request

```json
{
  "error": {
    "code": "BAD_REQUEST",
    "message": "Bad request",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

`422` — Validation error

```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "Validation error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f",
    "details": [
      {
        "loc": "query.limit",
        "message": "Input should be less than or equal to 100",
        "type": "less_than_equal"
      }
    ]
  }
}
```

`500` — Unexpected server error

```json
{
  "error": {
    "code": "INTERNAL_ERROR",
    "message": "Unexpected server error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

### `GET /api/v1/stats/time-to-close`

**How long postings stay open, per employer** — operation id `get_time_to_close`

Median days between first seen and detected gone, for employers with at least 3 closed postings. Fastest first. A rough guide to how long you have to apply.

**Parameters**

| Name | In | Type | Required | Default | Description |
|---|---|---|---|---|---|
| `region` | query | "kenya" \| "other" \| null | no | — | Only Kenyan ('kenya') or only other jobs ('other'). |

**Example request**

```http
GET {BASE_URL}/api/v1/stats/time-to-close?region=kenya
```

**Example response — 200 Successful Response**

```json
{
  "items": [
    {
      "employer_id": 1,
      "employer_name": "KCB Group",
      "closed_jobs": 12,
      "median_days": 18.5
    }
  ]
}
```

**Error responses**

`400` — Bad request

```json
{
  "error": {
    "code": "BAD_REQUEST",
    "message": "Bad request",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

`422` — Validation error

```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "Validation error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f",
    "details": [
      {
        "loc": "query.limit",
        "message": "Input should be less than or equal to 100",
        "type": "less_than_equal"
      }
    ]
  }
}
```

`500` — Unexpected server error

```json
{
  "error": {
    "code": "INTERNAL_ERROR",
    "message": "Unexpected server error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

### `GET /api/v1/stats/postings-over-time`

**New postings per day or week** — operation id `get_postings_over_time`

Number of postings first seen per bucket (UTC; weeks start Monday). Buckets without postings are included with count 0.

**Parameters**

| Name | In | Type | Required | Default | Description |
|---|---|---|---|---|---|
| `interval` | query | "day" \| "week" | no | `"day"` | Bucket size. |
| `from` | query | string (date-time) \| null | no | — | Range start, ISO 8601 (naive = UTC). Default: 30 days before `to`. |
| `to` | query | string (date-time) \| null | no | — | Range end, ISO 8601 (naive = UTC). Default: now. |
| `region` | query | "kenya" \| "other" \| null | no | — | Only Kenyan jobs ('kenya') or only jobs elsewhere ('other'). Default: all. |

**Example request**

```http
GET {BASE_URL}/api/v1/stats/postings-over-time?interval=day&from=2026-09-12T00:00:00Z&to=2026-10-12T00:00:00Z
```

**Example response — 200 Successful Response**

```json
{
  "from": "2026-09-12T00:00:00Z",
  "to": "2026-10-12T00:00:00Z",
  "items": [
    {
      "bucket_start": "2026-10-05T00:00:00Z",
      "count": 18
    }
  ]
}
```

**Error responses**

`400` — Bad request

```json
{
  "error": {
    "code": "BAD_REQUEST",
    "message": "Bad request",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

`422` — Validation error

```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "Validation error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f",
    "details": [
      {
        "loc": "query.limit",
        "message": "Input should be less than or equal to 100",
        "type": "less_than_equal"
      }
    ]
  }
}
```

`500` — Unexpected server error

```json
{
  "error": {
    "code": "INTERNAL_ERROR",
    "message": "Unexpected server error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

### `GET /api/v1/stats/skills`

**Skills mentioned in postings** — operation id `get_skills`

How many live postings in the range mention each technology / tool (whole-word match on title and description), split into postings that state it as expected (`required_count`) and those that only list it as an added advantage (`advantage_count`; a sentence-level heuristic). `share` is count / `jobs_considered`. This describes the postings we ingest, not the job market. Skills come from the hunt profile's technology catalog plus JOBRADAR_SKILL_KEYWORDS.

**Parameters**

| Name | In | Type | Required | Default | Description |
|---|---|---|---|---|---|
| `scope` | query | "all" \| "roles" | no | `"all"` | 'all' postings, or only 'roles' that fall in your role groups. |
| `limit` | query | integer | no | `20` | Maximum number of rows to return. (min `1`, max `100`) |
| `from` | query | string (date-time) \| null | no | — | Range start, ISO 8601 (naive = UTC). Default: 30 days before `to`. |
| `to` | query | string (date-time) \| null | no | — | Range end, ISO 8601 (naive = UTC). Default: now. |
| `region` | query | "kenya" \| "other" \| null | no | — | Only Kenyan jobs ('kenya') or only jobs elsewhere ('other'). Default: all. |

**Example request**

```http
GET {BASE_URL}/api/v1/stats/skills?scope=all&limit=10&from=2026-09-12T00:00:00Z
```

**Example response — 200 Successful Response**

```json
{
  "from": "2026-09-12T00:00:00Z",
  "to": "2026-10-12T00:00:00Z",
  "scope": "all",
  "jobs_considered": 39,
  "jobs_without_description": 4,
  "items": [
    {
      "skill": "Python",
      "count": 7,
      "required_count": 2,
      "advantage_count": 5,
      "share": 0.18
    }
  ]
}
```

**Error responses**

`400` — Bad request

```json
{
  "error": {
    "code": "BAD_REQUEST",
    "message": "Bad request",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

`422` — Validation error

```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "Validation error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f",
    "details": [
      {
        "loc": "query.limit",
        "message": "Input should be less than or equal to 100",
        "type": "less_than_equal"
      }
    ]
  }
}
```

`500` — Unexpected server error

```json
{
  "error": {
    "code": "INTERNAL_ERROR",
    "message": "Unexpected server error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

### `GET /api/v1/stats/summary`

**Dashboard summary** — operation id `get_stats_summary`

Headline numbers: open jobs, new/closed since 00:00 UTC today, active employers, and when the last successful ingestion finished.

**Example request**

```http
GET {BASE_URL}/api/v1/stats/summary
```

**Example response — 200 Successful Response**

```json
{
  "open_jobs": 842,
  "new_today": 17,
  "kenya_open_jobs": 310,
  "kenya_new_today": 6,
  "closed_today": 9,
  "employers_count": 15,
  "last_successful_run_at": "2026-10-12T06:02:41Z"
}
```

**Error responses**

`500` — Unexpected server error

```json
{
  "error": {
    "code": "INTERNAL_ERROR",
    "message": "Unexpected server error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

### `GET /api/v1/stats/funnel`

**Your applications: applied, interview, offer** — operation id `get_application_funnel`

Counts and conversion rates from the stage history in your tracker, outcomes per employer, the median days employers took to respond, and applications per week (last 12 weeks). Jobs you only saved or ruled out are counted separately.

**Example request**

```http
GET {BASE_URL}/api/v1/stats/funnel
```

**Example response — 200 Successful Response**

```json
{
  "applications": 7,
  "stages": [
    {
      "stage": "interview",
      "count": 3,
      "rate_from_previous": 0.25
    }
  ],
  "rejected": 1,
  "waiting": 4,
  "median_days_to_response": 7.5,
  "saved": 2,
  "ruled_out": 5,
  "by_employer": [
    {
      "employer_id": 34,
      "employer_name": "CIC Insurance Group",
      "applications": 2,
      "interviews": 1,
      "offers": 0,
      "rejections": 0,
      "waiting": 1,
      "median_days_to_response": 6.0
    }
  ],
  "weekly": [
    {
      "week_start": "2026-11-02T00:00:00Z",
      "applications": 3
    }
  ]
}
```

**Error responses**

`400` — Bad request

```json
{
  "error": {
    "code": "BAD_REQUEST",
    "message": "Bad request",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

`422` — Validation error

```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "Validation error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f",
    "details": [
      {
        "loc": "query.limit",
        "message": "Input should be less than or equal to 100",
        "type": "less_than_equal"
      }
    ]
  }
}
```

`500` — Unexpected server error

```json
{
  "error": {
    "code": "INTERNAL_ERROR",
    "message": "Unexpected server error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

## Digest

What changed since your last visit: new jobs, closing soon, follow-ups.

### `GET /api/v1/digest`

**What changed since your last visit** — operation id `get_digest`

New open jobs since the last time you marked the digest seen (24 hours on the first visit), saved jobs closing within 7 days, follow-ups due, and tracked jobs that closed or expired. Reading it does not change anything; call `POST /digest/seen` to move the window forward.

**Parameters**

| Name | In | Type | Required | Default | Description |
|---|---|---|---|---|---|
| `since` | query | string (date-time) \| null | no | — | Start the window here instead of at your last visit. |
| `stale_after_days` | query | integer | no | `14` | Applications with no stage change for this many days count as waiting. (min `1`, max `365`) |

**Example request**

```http
GET {BASE_URL}/api/v1/digest?since=2026-10-10T00:00:00Z&stale_after_days=14
```

**Example response — 200 Successful Response**

```json
{
  "generated_at": "2026-10-12T09:00:00Z",
  "since": "2026-10-11T18:00:00Z",
  "previous_visit_at": null,
  "new_total": 12,
  "new_jobs": [
    {
      "job_id": 101,
      "employer_name": "Safaricom",
      "title": "Senior Java Developer",
      "location": "Nairobi, Kenya",
      "url": "https://careers.example.com/jobs/1",
      "is_kenya": true,
      "role_match": true,
      "expires_at": null,
      "days_left": 3,
      "stage": "saved",
      "follow_up_on": null,
      "first_seen_at": null,
      "days_in_stage": 16
    }
  ],
  "closing_soon": [
    {
      "job_id": 101,
      "employer_name": "Safaricom",
      "title": "Senior Java Developer",
      "location": "Nairobi, Kenya",
      "url": "https://careers.example.com/jobs/1",
      "is_kenya": true,
      "role_match": true,
      "expires_at": null,
      "days_left": 3,
      "stage": "saved",
      "follow_up_on": null,
      "first_seen_at": null,
      "days_in_stage": 16
    }
  ],
  "follow_ups": [
    {
      "job_id": 101,
      "employer_name": "Safaricom",
      "title": "Senior Java Developer",
      "location": "Nairobi, Kenya",
      "url": "https://careers.example.com/jobs/1",
      "is_kenya": true,
      "role_match": true,
      "expires_at": null,
      "days_left": 3,
      "stage": "saved",
      "follow_up_on": null,
      "first_seen_at": null,
      "days_in_stage": 16
    }
  ],
  "stale_applications": [
    {
      "job_id": 101,
      "employer_name": "Safaricom",
      "title": "Senior Java Developer",
      "location": "Nairobi, Kenya",
      "url": "https://careers.example.com/jobs/1",
      "is_kenya": true,
      "role_match": true,
      "expires_at": null,
      "days_left": 3,
      "stage": "saved",
      "follow_up_on": null,
      "first_seen_at": null,
      "days_in_stage": 16
    }
  ],
  "upcoming_interviews": [
    {
      "job_id": 101,
      "title": "Senior Java Developer",
      "employer_name": "Safaricom",
      "url": "https://careers.example.com/jobs/1",
      "at": "2026-10-20T07:00:00Z",
      "kind": "Technical interview"
    }
  ],
  "gone": [
    {
      "job_id": 101,
      "employer_name": "Safaricom",
      "title": "Senior Java Developer",
      "location": "Nairobi, Kenya",
      "url": "https://careers.example.com/jobs/1",
      "is_kenya": true,
      "role_match": true,
      "expires_at": null,
      "days_left": 3,
      "stage": "saved",
      "follow_up_on": null,
      "first_seen_at": null,
      "days_in_stage": 16
    }
  ]
}
```

**Error responses**

`422` — Validation error

```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "Validation error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f",
    "details": [
      {
        "loc": "query.limit",
        "message": "Input should be less than or equal to 100",
        "type": "less_than_equal"
      }
    ]
  }
}
```

`500` — Unexpected server error

```json
{
  "error": {
    "code": "INTERNAL_ERROR",
    "message": "Unexpected server error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

### `POST /api/v1/digest/seen`

**Mark the digest as seen** — operation id `mark_digest_seen`

Records now as your last visit, so the next digest only shows newer changes. Requires X-API-Key when auth is enabled.

**Auth:** send `X-API-Key` when the server has an API key configured.

**Example request**

```http
POST {BASE_URL}/api/v1/digest/seen
```

**Example response — 200 Successful Response**

```json
{
  "last_visit_at": "2026-10-12T09:00:00Z"
}
```

**Error responses**

`401` — Missing or invalid API key

```json
{
  "error": {
    "code": "UNAUTHORIZED",
    "message": "Missing or invalid API key",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

`500` — Unexpected server error

```json
{
  "error": {
    "code": "INTERNAL_ERROR",
    "message": "Unexpected server error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

## Notifications

Desktop / e-mail announcements of new matches after a scan.

### `GET /api/v1/notifications`

**List in-app notifications** — operation id `list_notifications`

The notifications shown under the bell: new matches, broken sources and tests, newest first (at most 50), with the unread count.

**Example request**

```http
GET {BASE_URL}/api/v1/notifications
```

**Example response — 200 Successful Response**

```json
{
  "unread": 3,
  "items": [
    {
      "id": 12,
      "kind": "matches",
      "title": "Job Radar: 2 new matches",
      "body": "82 · Java Developer — KCB",
      "link": "/hunt",
      "created_at": "2026-10-13T09:00:00Z",
      "read": false
    }
  ]
}
```

**Error responses**

`500` — Unexpected server error

```json
{
  "error": {
    "code": "INTERNAL_ERROR",
    "message": "Unexpected server error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

### `DELETE /api/v1/notifications`

**Clear all notifications** — operation id `clear_notifications`

Deletes every in-app notification. Requires X-API-Key when auth is enabled.

**Auth:** send `X-API-Key` when the server has an API key configured.

**Example request**

```http
DELETE {BASE_URL}/api/v1/notifications
```

**Example response — 204 Successful Response**

_No response body._

**Error responses**

`401` — Missing or invalid API key

```json
{
  "error": {
    "code": "UNAUTHORIZED",
    "message": "Missing or invalid API key",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

`500` — Unexpected server error

```json
{
  "error": {
    "code": "INTERNAL_ERROR",
    "message": "Unexpected server error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

### `POST /api/v1/notifications/read`

**Mark notifications read** — operation id `mark_notifications_read`

Marks the given notifications (or all of them when `ids` is omitted) as read. Requires X-API-Key when auth is enabled.

**Auth:** send `X-API-Key` when the server has an API key configured.

**Request body** (`application/json`)

| Field | Type | Required | Default | Description |
|---|---|---|---|---|
| `ids` | integer[] \| null | no | — | Notifications to mark read; omit to mark every one read. |

**Example request**

```http
POST {BASE_URL}/api/v1/notifications/read
Content-Type: application/json

{
  "ids": [
    12,
    13
  ]
}
```

**Example response — 200 Successful Response**

```json
{
  "unread": 3,
  "items": [
    {
      "id": 12,
      "kind": "matches",
      "title": "Job Radar: 2 new matches",
      "body": "82 · Java Developer — KCB",
      "link": "/hunt",
      "created_at": "2026-10-13T09:00:00Z",
      "read": false
    }
  ]
}
```

**Error responses**

`401` — Missing or invalid API key

```json
{
  "error": {
    "code": "UNAUTHORIZED",
    "message": "Missing or invalid API key",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

`422` — Validation error

```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "Validation error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f",
    "details": [
      {
        "loc": "query.limit",
        "message": "Input should be less than or equal to 100",
        "type": "less_than_equal"
      }
    ]
  }
}
```

`500` — Unexpected server error

```json
{
  "error": {
    "code": "INTERNAL_ERROR",
    "message": "Unexpected server error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

### `POST /api/v1/notifications/test`

**Send a test notification** — operation id `send_test_notification`

Adds a test notification to the bell and sends it on every enabled extra channel (system pop-up and/or e-mail) so you can check the setup. Requires X-API-Key when auth is enabled.

**Auth:** send `X-API-Key` when the server has an API key configured.

**Example request**

```http
POST {BASE_URL}/api/v1/notifications/test
```

**Example response — 200 Successful Response**

```json
{
  "results": [
    {
      "channel": "desktop",
      "ok": true,
      "detail": "sent"
    }
  ]
}
```

**Error responses**

`401` — Missing or invalid API key

```json
{
  "error": {
    "code": "UNAUTHORIZED",
    "message": "Missing or invalid API key",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

`500` — Unexpected server error

```json
{
  "error": {
    "code": "INTERNAL_ERROR",
    "message": "Unexpected server error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

### `POST /api/v1/notifications/best-matches`

**Send me my current best matches** — operation id `send_best_matches`

Sends the top jobs right now (up to 5, best fit first) to the bell and every enabled channel, whether or not they are new: jobs inside your criteria that you have not decided on and that score at least your alert threshold (any score when alerts are off). Handy for checking the whole alert path. Requires X-API-Key when auth is enabled.

**Auth:** send `X-API-Key` when the server has an API key configured.

**Example request**

```http
POST {BASE_URL}/api/v1/notifications/best-matches
```

**Example response — 200 Successful Response**

```json
{
  "matches": [
    {
      "job_id": 101,
      "title": "Senior Java Developer",
      "employer_name": "Safaricom",
      "score": 82
    }
  ],
  "results": [
    {
      "channel": "desktop",
      "ok": true,
      "detail": "sent"
    }
  ]
}
```

**Error responses**

`401` — Missing or invalid API key

```json
{
  "error": {
    "code": "UNAUTHORIZED",
    "message": "Missing or invalid API key",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

`500` — Unexpected server error

```json
{
  "error": {
    "code": "INTERNAL_ERROR",
    "message": "Unexpected server error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

## Saved searches

Named filter sets for the Jobs and My hunt pages.

### `GET /api/v1/saved-searches`

**List saved searches** — operation id `list_saved_searches`

Named filter sets for the Jobs and My hunt pages, newest first.

**Parameters**

| Name | In | Type | Required | Default | Description |
|---|---|---|---|---|---|
| `page` | query | "jobs" \| "hunt" \| null | no | — | Only searches of this page. |

**Example request**

```http
GET {BASE_URL}/api/v1/saved-searches?page=jobs
```

**Example response — 200 Successful Response**

```json
{
  "items": [
    {
      "id": 3,
      "page": "jobs",
      "name": "Nairobi Java roles",
      "params": {
        "q": "java",
        "region": "kenya"
      },
      "created_at": "2026-10-12T09:00:00Z"
    }
  ]
}
```

**Error responses**

`422` — Validation error

```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "Validation error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f",
    "details": [
      {
        "loc": "query.limit",
        "message": "Input should be less than or equal to 100",
        "type": "less_than_equal"
      }
    ]
  }
}
```

`500` — Unexpected server error

```json
{
  "error": {
    "code": "INTERNAL_ERROR",
    "message": "Unexpected server error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

### `PUT /api/v1/saved-searches`

**Save a search** — operation id `save_search`

Stores a named filter set. Saving an existing name for the same page replaces its filters. Requires X-API-Key when auth is enabled.

**Auth:** send `X-API-Key` when the server has an API key configured.

**Request body** (`application/json`)

| Field | Type | Required | Default | Description |
|---|---|---|---|---|
| `page` | "jobs" \| "hunt" | yes | — | Which page the filters belong to. |
| `name` | string | yes | — | Name, unique per page. Saving an existing name replaces it. (min length `1`, max length `100`) |
| `params` | object | yes | — | The page's filters, stored as given and handed back unchanged. |

**Example request**

```http
PUT {BASE_URL}/api/v1/saved-searches
Content-Type: application/json

{
  "page": "jobs",
  "name": "Nairobi Java roles",
  "params": {
    "q": "java",
    "region": "kenya"
  }
}
```

**Example response — 200 Successful Response**

```json
{
  "id": 3,
  "page": "jobs",
  "name": "Nairobi Java roles",
  "params": {
    "q": "java",
    "region": "kenya"
  },
  "created_at": "2026-10-12T09:00:00Z"
}
```

**Error responses**

`401` — Missing or invalid API key

```json
{
  "error": {
    "code": "UNAUTHORIZED",
    "message": "Missing or invalid API key",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

`422` — Validation error

```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "Validation error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f",
    "details": [
      {
        "loc": "query.limit",
        "message": "Input should be less than or equal to 100",
        "type": "less_than_equal"
      }
    ]
  }
}
```

`500` — Unexpected server error

```json
{
  "error": {
    "code": "INTERNAL_ERROR",
    "message": "Unexpected server error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

### `DELETE /api/v1/saved-searches/{search_id}`

**Delete a saved search** — operation id `delete_saved_search`

Removes a saved search. Requires X-API-Key when auth is enabled.

**Auth:** send `X-API-Key` when the server has an API key configured.

**Parameters**

| Name | In | Type | Required | Default | Description |
|---|---|---|---|---|---|
| `search_id` | path | integer | yes | — | Saved search id. |

**Example request**

```http
DELETE {BASE_URL}/api/v1/saved-searches/3
```

**Example response — 204 Successful Response**

_No response body._

**Error responses**

`401` — Missing or invalid API key

```json
{
  "error": {
    "code": "UNAUTHORIZED",
    "message": "Missing or invalid API key",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

`404` — Resource not found

```json
{
  "error": {
    "code": "NOT_FOUND",
    "message": "Resource not found",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

`422` — Validation error

```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "Validation error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f",
    "details": [
      {
        "loc": "query.limit",
        "message": "Input should be less than or equal to 100",
        "type": "less_than_equal"
      }
    ]
  }
}
```

`500` — Unexpected server error

```json
{
  "error": {
    "code": "INTERNAL_ERROR",
    "message": "Unexpected server error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

## System

Health of the database, scans, sources, e-mail and the machine it runs on.

### `GET /api/v1/system/health`

**System health** — operation id `get_system_health`

Checks every moving part: the API, the database and its migrations, how fresh the last scan is, the employer sources, the e-mail (SMTP) login, desktop pop-ups and disk space. The SMTP check really logs in to the mail server (no message is sent), so its result is cached for a minute; pass `refresh=true` to check again now.

**Parameters**

| Name | In | Type | Required | Default | Description |
|---|---|---|---|---|---|
| `refresh` | query | boolean | no | `false` | Re-check e-mail now instead of using the cached result. |

**Example request**

```http
GET {BASE_URL}/api/v1/system/health?refresh=false
```

**Example response — 200 Successful Response**

```json
{
  "generated_at": "2026-10-13T09:00:00Z",
  "overall": "ok",
  "version": "0.1.0",
  "uptime_seconds": 3600,
  "checks": [
    {
      "id": "database",
      "name": "Database",
      "status": "ok",
      "summary": "Connected in 3 ms",
      "detail": null,
      "latency_ms": 3,
      "facts": {
        "Server": "PostgreSQL 16.4"
      }
    }
  ]
}
```

**Error responses**

`422` — Validation error

```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "Validation error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f",
    "details": [
      {
        "loc": "query.limit",
        "message": "Input should be less than or equal to 100",
        "type": "less_than_equal"
      }
    ]
  }
}
```

`500` — Unexpected server error

```json
{
  "error": {
    "code": "INTERNAL_ERROR",
    "message": "Unexpected server error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

## AI

Optional local AI (Ollama): advert requirements, eligibility, CV evidence, chat.

### `GET /api/v1/ai/status`

**Local AI status** — operation id `get_ai_status`

Whether local AI is on, whether Ollama answers, and whether the two models are installed (with the command to install a missing one).

**Example request**

```http
GET {BASE_URL}/api/v1/ai/status
```

**Example response — 200 Successful Response**

```json
{
  "enabled": true,
  "reachable": true,
  "ollama_url": "http://localhost:11434",
  "chat_model": "gemma3:4b",
  "embed_model": "embeddinggemma",
  "chat_model_ready": true,
  "embed_model_ready": true,
  "installed": [
    "string"
  ],
  "message": null,
  "analysed": 12
}
```

**Error responses**

`500` — Unexpected server error

```json
{
  "error": {
    "code": "INTERNAL_ERROR",
    "message": "Unexpected server error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

### `GET /api/v1/ai/settings`

**Read local AI settings** — operation id `get_ai_settings`

On/off, the Ollama address and the two model names.

**Example request**

```http
GET {BASE_URL}/api/v1/ai/settings
```

**Example response — 200 Successful Response**

```json
{
  "enabled": true,
  "ollama_url": "http://localhost:11434",
  "chat_model": "gemma3:4b",
  "embed_model": "embeddinggemma"
}
```

**Error responses**

`500` — Unexpected server error

```json
{
  "error": {
    "code": "INTERNAL_ERROR",
    "message": "Unexpected server error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

### `PUT /api/v1/ai/settings`

**Change local AI settings** — operation id `update_ai_settings`

Partial update. Changing a model makes existing analyses stale (they are redone on demand). Requires X-API-Key when auth is enabled.

**Auth:** send `X-API-Key` when the server has an API key configured.

**Request body** (`application/json`)

| Field | Type | Required | Default | Description |
|---|---|---|---|---|
| `enabled` | boolean \| null | no | — | Local AI on or off. |
| `ollama_url` | string \| null | no | — | Address of Ollama. |
| `chat_model` | string \| null | no | — | Reading / chat model. |
| `embed_model` | string \| null | no | — | Embedding model. |

**Example request**

```http
PUT {BASE_URL}/api/v1/ai/settings
Content-Type: application/json

{
  "enabled": true,
  "ollama_url": "http://localhost:11434",
  "chat_model": "gemma3:4b",
  "embed_model": "embeddinggemma"
}
```

**Example response — 200 Successful Response**

```json
{
  "enabled": true,
  "ollama_url": "http://localhost:11434",
  "chat_model": "gemma3:4b",
  "embed_model": "embeddinggemma"
}
```

**Error responses**

`401` — Missing or invalid API key

```json
{
  "error": {
    "code": "UNAUTHORIZED",
    "message": "Missing or invalid API key",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

`422` — Validation error

```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "Validation error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f",
    "details": [
      {
        "loc": "query.limit",
        "message": "Input should be less than or equal to 100",
        "type": "less_than_equal"
      }
    ]
  }
}
```

`500` — Unexpected server error

```json
{
  "error": {
    "code": "INTERNAL_ERROR",
    "message": "Unexpected server error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

### `GET /api/v1/ai/facts`

**Read My facts** — operation id `get_ai_facts`

Your confirmed degree, certifications and jobs (with dates and the technologies you really used). Eligibility counts experience only from these.

**Example request**

```http
GET {BASE_URL}/api/v1/ai/facts
```

**Example response — 200 Successful Response**

```json
{
  "facts": {
    "certifications": [],
    "degree": "BSc IT",
    "jobs": []
  }
}
```

**Error responses**

`500` — Unexpected server error

```json
{
  "error": {
    "code": "INTERNAL_ERROR",
    "message": "Unexpected server error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

### `PUT /api/v1/ai/facts`

**Save My facts** — operation id `save_ai_facts`

Replaces My facts. Overlapping jobs are merged when months are counted. Requires X-API-Key when auth is enabled.

**Auth:** send `X-API-Key` when the server has an API key configured.

**Request body** (`application/json`)

| Field | Type | Required | Default | Description |
|---|---|---|---|---|
| `degree` | string \| null | no | — | Highest qualification, in your words. |
| `certifications` | string[] | no | — | Certifications you hold. |
| `jobs` | FactJob[] | no | — | Your jobs, with dates and tags. |

**Example request**

```http
PUT {BASE_URL}/api/v1/ai/facts
Content-Type: application/json

{
  "degree": "Bachelor of Science in Computer Science",
  "certifications": [
    "AWS Cloud Practitioner"
  ],
  "jobs": [
    {
      "employer": "E&M Technology",
      "title": "Software Developer",
      "start": "2022-03",
      "end": "2024-08",
      "technologies": [
        "Java",
        "Spring Boot",
        "MySQL"
      ],
      "domains": [
        "payments",
        "integration"
      ]
    }
  ]
}
```

**Example response — 200 Successful Response**

```json
{
  "facts": {
    "certifications": [],
    "degree": "BSc IT",
    "jobs": []
  }
}
```

**Error responses**

`401` — Missing or invalid API key

```json
{
  "error": {
    "code": "UNAUTHORIZED",
    "message": "Missing or invalid API key",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

`422` — Validation error

```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "Validation error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f",
    "details": [
      {
        "loc": "query.limit",
        "message": "Input should be less than or equal to 100",
        "type": "less_than_equal"
      }
    ]
  }
}
```

`500` — Unexpected server error

```json
{
  "error": {
    "code": "INTERNAL_ERROR",
    "message": "Unexpected server error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

### `POST /api/v1/ai/facts/draft`

**Draft My facts from the CV** — operation id `draft_ai_facts`

Asks the local model to read your saved CV and propose My facts. Nothing is saved: check the draft, correct the technologies and dates, then save it. Can take a minute.

**Example request**

```http
POST {BASE_URL}/api/v1/ai/facts/draft
```

**Example response — 200 Successful Response**

```json
{
  "facts": {
    "certifications": [],
    "degree": "BSc IT",
    "jobs": []
  }
}
```

**Error responses**

`400` — Bad request

```json
{
  "error": {
    "code": "BAD_REQUEST",
    "message": "Bad request",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

`503` — Service unavailable

```json
{
  "error": {
    "code": "SERVICE_UNAVAILABLE",
    "message": "Service unavailable",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

`500` — Unexpected server error

```json
{
  "error": {
    "code": "INTERNAL_ERROR",
    "message": "Unexpected server error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

### `GET /api/v1/ai/jobs/{job_id}`

**A job's requirements and eligibility** — operation id `get_job_ai_analysis`

What the local model read from the advert (mandatory and desirable requirements) with eligibility decided from My facts and the closest CV line as evidence. Never calls the model: state is 'missing' until the job has been analysed.

**Parameters**

| Name | In | Type | Required | Default | Description |
|---|---|---|---|---|---|
| `job_id` | path | integer | yes | — | Job id. |

**Example request**

```http
GET {BASE_URL}/api/v1/ai/jobs/101
```

**Example response — 200 Successful Response**

```json
{
  "job_id": 101,
  "state": "ready",
  "analysed_at": "2026-11-05T09:00:00Z",
  "chat_model": "gemma3:4b",
  "embed_model": "embeddinggemma",
  "error": "Ollama is not reachable",
  "experience_years": 3,
  "degree": "Bachelor's degree in IT",
  "requirements": [
    {
      "text": "At least 3 years of Java experience",
      "kind": "mandatory",
      "category": "skill",
      "skill": "Java",
      "years": 3,
      "status": "met",
      "detail": "3 years 4 months of Java; asks for 3 years.",
      "months": 40,
      "evidence": {
        "cv_line": "Built M-Pesa integrations in Java",
        "label": "direct",
        "similarity": 0.74
      }
    }
  ],
  "summary": {
    "desirable": {
      "met": 3,
      "not_met": 1,
      "partly_met": 1,
      "unverified": 2
    },
    "mandatory": {
      "met": 3,
      "not_met": 1,
      "partly_met": 1,
      "unverified": 2
    }
  },
  "facts_filled": true
}
```

**Error responses**

`404` — Resource not found

```json
{
  "error": {
    "code": "NOT_FOUND",
    "message": "Resource not found",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

`422` — Validation error

```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "Validation error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f",
    "details": [
      {
        "loc": "query.limit",
        "message": "Input should be less than or equal to 100",
        "type": "less_than_equal"
      }
    ]
  }
}
```

`500` — Unexpected server error

```json
{
  "error": {
    "code": "INTERNAL_ERROR",
    "message": "Unexpected server error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

### `POST /api/v1/ai/jobs/{job_id}/analyse`

**Analyse (or re-analyse) one job** — operation id `analyse_job_with_ai`

Reads the advert with the local model and compares it with your CV. Without `force` nothing is redone when the advert, the CV and the models are unchanged. Can take up to a minute on a laptop. A model failure is returned as state 'failed', not an error. Requires X-API-Key when auth is enabled.

**Auth:** send `X-API-Key` when the server has an API key configured.

**Parameters**

| Name | In | Type | Required | Default | Description |
|---|---|---|---|---|---|
| `job_id` | path | integer | yes | — | Job id. |
| `force` | query | boolean | no | `false` | Redo it even when nothing changed. |

**Example request**

```http
POST {BASE_URL}/api/v1/ai/jobs/101/analyse?force=false
```

**Example response — 200 Successful Response**

```json
{
  "job_id": 101,
  "state": "ready",
  "analysed_at": "2026-11-05T09:00:00Z",
  "chat_model": "gemma3:4b",
  "embed_model": "embeddinggemma",
  "error": "Ollama is not reachable",
  "experience_years": 3,
  "degree": "Bachelor's degree in IT",
  "requirements": [
    {
      "text": "At least 3 years of Java experience",
      "kind": "mandatory",
      "category": "skill",
      "skill": "Java",
      "years": 3,
      "status": "met",
      "detail": "3 years 4 months of Java; asks for 3 years.",
      "months": 40,
      "evidence": {
        "cv_line": "Built M-Pesa integrations in Java",
        "label": "direct",
        "similarity": 0.74
      }
    }
  ],
  "summary": {
    "desirable": {
      "met": 3,
      "not_met": 1,
      "partly_met": 1,
      "unverified": 2
    },
    "mandatory": {
      "met": 3,
      "not_met": 1,
      "partly_met": 1,
      "unverified": 2
    }
  },
  "facts_filled": true
}
```

**Error responses**

`400` — Bad request

```json
{
  "error": {
    "code": "BAD_REQUEST",
    "message": "Bad request",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

`401` — Missing or invalid API key

```json
{
  "error": {
    "code": "UNAUTHORIZED",
    "message": "Missing or invalid API key",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

`404` — Resource not found

```json
{
  "error": {
    "code": "NOT_FOUND",
    "message": "Resource not found",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

`422` — Validation error

```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "Validation error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f",
    "details": [
      {
        "loc": "query.limit",
        "message": "Input should be less than or equal to 100",
        "type": "less_than_equal"
      }
    ]
  }
}
```

`500` — Unexpected server error

```json
{
  "error": {
    "code": "INTERNAL_ERROR",
    "message": "Unexpected server error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

### `POST /api/v1/ai/analyse-all`

**Analyse all role-related jobs** — operation id `analyse_all_jobs_with_ai`

Starts a background analysis of every live job whose title matches your role keywords and that is missing or out of date (all of them with `force`). Poll `/ai/analyse-all/status`. Requires X-API-Key when auth is enabled.

**Auth:** send `X-API-Key` when the server has an API key configured.

**Parameters**

| Name | In | Type | Required | Default | Description |
|---|---|---|---|---|---|
| `force` | query | boolean | no | `false` | Redo jobs that are already up to date. |

**Example request**

```http
POST {BASE_URL}/api/v1/ai/analyse-all?force=false
```

**Example response — 200 Successful Response**

```json
{
  "running": true,
  "total": 40,
  "done": 12,
  "failed": 0
}
```

**Error responses**

`400` — Bad request

```json
{
  "error": {
    "code": "BAD_REQUEST",
    "message": "Bad request",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

`401` — Missing or invalid API key

```json
{
  "error": {
    "code": "UNAUTHORIZED",
    "message": "Missing or invalid API key",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

`422` — Validation error

```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "Validation error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f",
    "details": [
      {
        "loc": "query.limit",
        "message": "Input should be less than or equal to 100",
        "type": "less_than_equal"
      }
    ]
  }
}
```

`500` — Unexpected server error

```json
{
  "error": {
    "code": "INTERNAL_ERROR",
    "message": "Unexpected server error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

### `GET /api/v1/ai/analyse-all/status`

**Progress of the bulk analysis** — operation id `get_ai_bulk_status`

How many jobs of the current batch are done.

**Example request**

```http
GET {BASE_URL}/api/v1/ai/analyse-all/status
```

**Example response — 200 Successful Response**

```json
{
  "running": true,
  "total": 40,
  "done": 12,
  "failed": 0
}
```

**Error responses**

`500` — Unexpected server error

```json
{
  "error": {
    "code": "INTERNAL_ERROR",
    "message": "Unexpected server error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

### `POST /api/v1/ai/analyse-all/stop`

**Stop the bulk analysis** — operation id `stop_ai_bulk_analysis`

Stops after the job being read right now. Chat questions also pause the batch between jobs, because the model can only do one thing at a time. Requires X-API-Key when auth is enabled.

**Auth:** send `X-API-Key` when the server has an API key configured.

**Example request**

```http
POST {BASE_URL}/api/v1/ai/analyse-all/stop
```

**Example response — 200 Successful Response**

```json
{
  "running": true,
  "total": 40,
  "done": 12,
  "failed": 0
}
```

**Error responses**

`401` — Missing or invalid API key

```json
{
  "error": {
    "code": "UNAUTHORIZED",
    "message": "Missing or invalid API key",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

`500` — Unexpected server error

```json
{
  "error": {
    "code": "INTERNAL_ERROR",
    "message": "Unexpected server error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

### `POST /api/v1/ai/chat`

**Ask the assistant** — operation id `ai_chat`

Streams the local model's answer as plain text. It is given your CV, My facts, the best-fitting live jobs and any job whose title matches your question, plus the full advert and analysis when `job_id` is set. It answers from that data only.

**Auth:** send `X-API-Key` when the server has an API key configured.

**Request body** (`application/json`)

| Field | Type | Required | Default | Description |
|---|---|---|---|---|
| `messages` | ChatMessage[] | yes | — | The conversation so far; the last one must be the user's question. |
| `job_id` | integer \| null | no | — | Job the question is about (adds its advert and analysis); null = general. |

**Example request**

```http
POST {BASE_URL}/api/v1/ai/chat
Content-Type: application/json

{
  "messages": [
    {
      "role": "user",
      "content": "Which of my saved jobs close this week?"
    }
  ],
  "job_id": 101
}
```

**Example response — 200 Successful Response**

_No response body._

**Error responses**

`400` — Bad request

```json
{
  "error": {
    "code": "BAD_REQUEST",
    "message": "Bad request",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

`401` — Missing or invalid API key

```json
{
  "error": {
    "code": "UNAUTHORIZED",
    "message": "Missing or invalid API key",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

`404` — Resource not found

```json
{
  "error": {
    "code": "NOT_FOUND",
    "message": "Resource not found",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

`422` — Validation error

```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "Validation error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f",
    "details": [
      {
        "loc": "query.limit",
        "message": "Input should be less than or equal to 100",
        "type": "less_than_equal"
      }
    ]
  }
}
```

`503` — Service unavailable

```json
{
  "error": {
    "code": "SERVICE_UNAVAILABLE",
    "message": "Service unavailable",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

`500` — Unexpected server error

```json
{
  "error": {
    "code": "INTERNAL_ERROR",
    "message": "Unexpected server error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

## Apply

Help applying to one job: your CV ordered for it, a cover letter, interview questions.

### `GET /api/v1/apply/jobs/{job_id}/cv`

**Your CV, ordered for one job (PDF)** — operation id `get_tailored_cv`

Your saved CV as a PDF with the skills lines, and the bullets inside each role, put in the order that fits this job best (by meaning when local AI is on, otherwise by shared words). Nothing is added, removed or reworded; roles stay in date order. `headline` replaces the line under your name with your own words. The header `X-Ordering` says how relevance was judged.

**Auth:** send `X-API-Key` when the server has an API key configured.

**Parameters**

| Name | In | Type | Required | Default | Description |
|---|---|---|---|---|---|
| `job_id` | path | integer | yes | — | Job id. |
| `headline` | query | string \| null | no | — | Your own headline to print under your name. Default: the one in your CV. |

**Example request**

```http
GET {BASE_URL}/api/v1/apply/jobs/3437/cv?headline=Observability%20%26%20Automation%20Engineer
```

**Example response — 200 The PDF.**

_No response body._

**Error responses**

`400` — Bad request

```json
{
  "error": {
    "code": "BAD_REQUEST",
    "message": "Bad request",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

`401` — Missing or invalid API key

```json
{
  "error": {
    "code": "UNAUTHORIZED",
    "message": "Missing or invalid API key",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

`404` — Resource not found

```json
{
  "error": {
    "code": "NOT_FOUND",
    "message": "Resource not found",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

`422` — Validation error

```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "Validation error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f",
    "details": [
      {
        "loc": "query.limit",
        "message": "Input should be less than or equal to 100",
        "type": "less_than_equal"
      }
    ]
  }
}
```

`500` — Unexpected server error

```json
{
  "error": {
    "code": "INTERNAL_ERROR",
    "message": "Unexpected server error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

### `POST /api/v1/apply/jobs/{job_id}/cover-letter`

**A cover letter for one job (PDF)** — operation id `make_cover_letter`

A short letter built from the lines of your CV that fit the job best. With local AI on the model drafts it, but only from those lines, and code rejects the draft if it contains a number or capitalised name your CV does not (a plain template made of your own words is used instead). Headers: `X-Letter-Source` is `model` or `template`; `X-Letter-Notes` says why a draft was not used. A model draft can take a minute or two.

**Auth:** send `X-API-Key` when the server has an API key configured.

**Parameters**

| Name | In | Type | Required | Default | Description |
|---|---|---|---|---|---|
| `job_id` | path | integer | yes | — | Job id. |
| `use_model` | query | boolean | no | `true` | False skips the model and uses the template straight away. |

**Example request**

```http
POST {BASE_URL}/api/v1/apply/jobs/3437/cover-letter?use_model=true
```

**Example response — 200 The PDF.**

_No response body._

**Error responses**

`400` — Bad request

```json
{
  "error": {
    "code": "BAD_REQUEST",
    "message": "Bad request",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

`401` — Missing or invalid API key

```json
{
  "error": {
    "code": "UNAUTHORIZED",
    "message": "Missing or invalid API key",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

`404` — Resource not found

```json
{
  "error": {
    "code": "NOT_FOUND",
    "message": "Resource not found",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

`422` — Validation error

```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "Validation error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f",
    "details": [
      {
        "loc": "query.limit",
        "message": "Input should be less than or equal to 100",
        "type": "less_than_equal"
      }
    ]
  }
}
```

`500` — Unexpected server error

```json
{
  "error": {
    "code": "INTERNAL_ERROR",
    "message": "Unexpected server error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

### `GET /api/v1/apply/jobs/{job_id}/interview-prep`

**Saved interview preparation for a job** — operation id `get_interview_prep`

Returns what was made earlier, or state 'missing'. Never calls the model.

**Auth:** send `X-API-Key` when the server has an API key configured.

**Parameters**

| Name | In | Type | Required | Default | Description |
|---|---|---|---|---|---|
| `job_id` | path | integer | yes | — | Job id. |

**Example request**

```http
GET {BASE_URL}/api/v1/apply/jobs/3437/interview-prep
```

**Example response — 200 Successful Response**

```json
{
  "job_id": 3437,
  "state": "ready",
  "created_at": "2026-11-07T18:00:00Z",
  "chat_model": "gemma3:4b",
  "error": null,
  "questions": [
    {
      "question": "How have you made a production automation retry-safe?",
      "checks": "Practical knowledge of idempotency and failure handling.",
      "evidence": null
    }
  ],
  "gaps": [
    {
      "requirement": "Experience in Kubernetes/Linux and VMware.",
      "kind": "mandatory",
      "status": "not_met"
    }
  ],
  "analysed": true
}
```

**Error responses**

`401` — Missing or invalid API key

```json
{
  "error": {
    "code": "UNAUTHORIZED",
    "message": "Missing or invalid API key",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

`404` — Resource not found

```json
{
  "error": {
    "code": "NOT_FOUND",
    "message": "Resource not found",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

`422` — Validation error

```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "Validation error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f",
    "details": [
      {
        "loc": "query.limit",
        "message": "Input should be less than or equal to 100",
        "type": "less_than_equal"
      }
    ]
  }
}
```

`500` — Unexpected server error

```json
{
  "error": {
    "code": "INTERNAL_ERROR",
    "message": "Unexpected server error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

### `POST /api/v1/apply/jobs/{job_id}/interview-prep`

**Prepare for the interview for a job** — operation id `make_interview_prep`

The local model writes the questions an interviewer is likely to ask, from the advert only. For each question your closest CV line is attached (found by code, copied verbatim; null when nothing comes close), and the requirements nothing backs are listed as gaps. The result is kept until the job, your CV or the model changes; it takes a minute or two. Needs local AI on.

**Auth:** send `X-API-Key` when the server has an API key configured.

**Parameters**

| Name | In | Type | Required | Default | Description |
|---|---|---|---|---|---|
| `job_id` | path | integer | yes | — | Job id. |
| `force` | query | boolean | no | `false` | Make it again even if a current one is saved. |

**Example request**

```http
POST {BASE_URL}/api/v1/apply/jobs/3437/interview-prep?force=false
```

**Example response — 200 Successful Response**

```json
{
  "job_id": 3437,
  "state": "ready",
  "created_at": "2026-11-07T18:00:00Z",
  "chat_model": "gemma3:4b",
  "error": null,
  "questions": [
    {
      "question": "How have you made a production automation retry-safe?",
      "checks": "Practical knowledge of idempotency and failure handling.",
      "evidence": null
    }
  ],
  "gaps": [
    {
      "requirement": "Experience in Kubernetes/Linux and VMware.",
      "kind": "mandatory",
      "status": "not_met"
    }
  ],
  "analysed": true
}
```

**Error responses**

`400` — Bad request

```json
{
  "error": {
    "code": "BAD_REQUEST",
    "message": "Bad request",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

`401` — Missing or invalid API key

```json
{
  "error": {
    "code": "UNAUTHORIZED",
    "message": "Missing or invalid API key",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

`404` — Resource not found

```json
{
  "error": {
    "code": "NOT_FOUND",
    "message": "Resource not found",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

`422` — Validation error

```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "Validation error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f",
    "details": [
      {
        "loc": "query.limit",
        "message": "Input should be less than or equal to 100",
        "type": "less_than_equal"
      }
    ]
  }
}
```

`503` — Service unavailable

```json
{
  "error": {
    "code": "SERVICE_UNAVAILABLE",
    "message": "Service unavailable",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

`500` — Unexpected server error

```json
{
  "error": {
    "code": "INTERNAL_ERROR",
    "message": "Unexpected server error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

## Ingestion

Trigger and inspect scrape runs.

### `GET /api/v1/ingestion/runs`

**List ingestion runs** — operation id `list_ingestion_runs`

Paginated list of runs, newest first. Filter by status or search by run id, employer or error text.

**Parameters**

| Name | In | Type | Required | Default | Description |
|---|---|---|---|---|---|
| `q` | query | string \| null | no | — | Runs whose id equals this number, or that fetched an employer whose name or slug contains this text, or that recorded an error containing it. |
| `status` | query | "running" \| "success" \| "partial" \| "failed" \| null | no | — | Only runs with this status. |
| `limit` | query | integer | no | `20` | Maximum number of items to return. (min `1`, max `100`) |
| `offset` | query | integer | no | `0` | Number of items to skip. (min `0`) |

**Example request**

```http
GET {BASE_URL}/api/v1/ingestion/runs?q=safaricom&status=failed&limit=20
```

**Example response — 200 Successful Response**

```json
{
  "items": [
    {
      "id": 12,
      "started_at": "2026-10-12T06:00:03Z",
      "finished_at": "2026-10-12T06:02:41Z",
      "status": "success",
      "employers_attempted": 15,
      "employers_failed": 1,
      "jobs_found": 842,
      "jobs_new": 17,
      "jobs_closed": 9
    }
  ],
  "total": 135,
  "limit": 20,
  "offset": 0
}
```

**Error responses**

`422` — Validation error

```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "Validation error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f",
    "details": [
      {
        "loc": "query.limit",
        "message": "Input should be less than or equal to 100",
        "type": "less_than_equal"
      }
    ]
  }
}
```

`500` — Unexpected server error

```json
{
  "error": {
    "code": "INTERNAL_ERROR",
    "message": "Unexpected server error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

### `POST /api/v1/ingestion/runs`

**Start an ingestion run** — operation id `start_ingestion_run`

Creates a run and executes it in the background; returns immediately with the run id. Poll `GET /ingestion/runs/{id}` for progress. Fails with 409 if a run is already in progress. Requires X-API-Key when auth is enabled.

**Auth:** send `X-API-Key` when the server has an API key configured.

**Parameters**

| Name | In | Type | Required | Default | Description |
|---|---|---|---|---|---|
| `employer_slug` | query | string \| null | no | — | Only ingest this employer (default: all active employers). |

**Example request**

```http
POST {BASE_URL}/api/v1/ingestion/runs?employer_slug=stripe
```

**Example response — 202 Successful Response**

```json
{
  "id": 12,
  "started_at": "2026-10-12T06:00:03Z",
  "finished_at": "2026-10-12T06:02:41Z",
  "status": "success",
  "employers_attempted": 15,
  "employers_failed": 1,
  "jobs_found": 842,
  "jobs_new": 17,
  "jobs_closed": 9
}
```

**Error responses**

`401` — Missing or invalid API key

```json
{
  "error": {
    "code": "UNAUTHORIZED",
    "message": "Missing or invalid API key",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

`404` — Resource not found

```json
{
  "error": {
    "code": "NOT_FOUND",
    "message": "Resource not found",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

`409` — Conflict with existing data

```json
{
  "error": {
    "code": "CONFLICT",
    "message": "Conflict with existing data",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

`422` — Validation error

```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "Validation error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f",
    "details": [
      {
        "loc": "query.limit",
        "message": "Input should be less than or equal to 100",
        "type": "less_than_equal"
      }
    ]
  }
}
```

`500` — Unexpected server error

```json
{
  "error": {
    "code": "INTERNAL_ERROR",
    "message": "Unexpected server error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

### `GET /api/v1/ingestion/employers/health`

**Employer source health** — operation id `get_employer_health`

One row per active employer: whether its latest fetch worked, how many fetches in a row failed, when it last succeeded, and its recent job counts. Failing and empty sources come first — a source that silently returns nothing usually means a broken identifier or selector.

**Example request**

```http
GET {BASE_URL}/api/v1/ingestion/employers/health
```

**Example response — 200 Successful Response**

```json
{
  "items": [
    {
      "employer_id": 1,
      "employer_name": "Safaricom",
      "employer_slug": "safaricom",
      "ats_type": "workday",
      "health": "healthy",
      "consecutive_failures": 0,
      "last_run_at": "2026-10-12T06:00:03Z",
      "last_success_at": "2026-10-12T06:00:03Z",
      "last_error": null,
      "open_jobs": 12,
      "recent": [
        {
          "status": "success",
          "jobs_found": 54,
          "run_started_at": "2026-10-12T06:00:03Z"
        }
      ],
      "suggestion": "The page layout changed: open the careers page and update this employer's selectors."
    }
  ]
}
```

**Error responses**

`500` — Unexpected server error

```json
{
  "error": {
    "code": "INTERNAL_ERROR",
    "message": "Unexpected server error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

### `POST /api/v1/ingestion/employers/{employer_id}/test`

**Test one employer's source** — operation id `test_employer_source`

Fetches the employer's careers source right now and reports how many postings it returned, a few titles, any error and what to try next. Nothing is stored and no job is opened or closed, so it is safe to run while fixing a source. Can take up to a minute for slow sites. Requires X-API-Key when auth is enabled.

**Auth:** send `X-API-Key` when the server has an API key configured.

**Parameters**

| Name | In | Type | Required | Default | Description |
|---|---|---|---|---|---|
| `employer_id` | path | integer | yes | — | Employer id. |

**Example request**

```http
POST {BASE_URL}/api/v1/ingestion/employers/35/test
```

**Example response — 200 Successful Response**

```json
{
  "ok": true,
  "jobs_found": 12,
  "skipped_old": 11,
  "sample_titles": [
    "AI Integration Engineer",
    "Data Engineer"
  ],
  "error": null,
  "suggestion": null,
  "duration_ms": 1840
}
```

**Error responses**

`401` — Missing or invalid API key

```json
{
  "error": {
    "code": "UNAUTHORIZED",
    "message": "Missing or invalid API key",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

`404` — Resource not found

```json
{
  "error": {
    "code": "NOT_FOUND",
    "message": "Resource not found",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

`422` — Validation error

```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "Validation error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f",
    "details": [
      {
        "loc": "query.limit",
        "message": "Input should be less than or equal to 100",
        "type": "less_than_equal"
      }
    ]
  }
}
```

`500` — Unexpected server error

```json
{
  "error": {
    "code": "INTERNAL_ERROR",
    "message": "Unexpected server error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

### `GET /api/v1/ingestion/runs/{run_id}`

**Get an ingestion run** — operation id `get_ingestion_run`

One run with its per-employer results.

**Parameters**

| Name | In | Type | Required | Default | Description |
|---|---|---|---|---|---|
| `run_id` | path | integer | yes | — | Run id. |

**Example request**

```http
GET {BASE_URL}/api/v1/ingestion/runs/12
```

**Example response — 200 Successful Response**

```json
{
  "id": 12,
  "started_at": "2026-10-12T06:00:03Z",
  "finished_at": "2026-10-12T06:02:41Z",
  "status": "success",
  "employers_attempted": 15,
  "employers_failed": 1,
  "jobs_found": 842,
  "jobs_new": 17,
  "jobs_closed": 9,
  "employers": [
    {
      "employer_id": 1,
      "employer_name": "Stripe",
      "employer_slug": "stripe",
      "status": "success",
      "jobs_found": 54,
      "error_message": null,
      "duration_ms": 1280
    }
  ]
}
```

**Error responses**

`404` — Resource not found

```json
{
  "error": {
    "code": "NOT_FOUND",
    "message": "Resource not found",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

`422` — Validation error

```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "Validation error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f",
    "details": [
      {
        "loc": "query.limit",
        "message": "Input should be less than or equal to 100",
        "type": "less_than_equal"
      }
    ]
  }
}
```

`500` — Unexpected server error

```json
{
  "error": {
    "code": "INTERNAL_ERROR",
    "message": "Unexpected server error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

## Admin

Maintenance operations such as retention purges.

### `DELETE /api/v1/admin/jobs/purge`

**Purge old closed jobs** — operation id `purge_jobs`

**Irreversible.** Deletes closed jobs whose `closed_at` is before the given date, together with their sightings. Open jobs are never touched. Requires `confirm=true`, and X-API-Key when auth is enabled.

**Auth:** send `X-API-Key` when the server has an API key configured.

**Parameters**

| Name | In | Type | Required | Default | Description |
|---|---|---|---|---|---|
| `before` | query | string (date) | yes | — | Delete jobs closed before this date (YYYY-MM-DD, UTC). |
| `confirm` | query | boolean | no | `false` | Must be true, otherwise nothing is deleted. |

**Example request**

```http
DELETE {BASE_URL}/api/v1/admin/jobs/purge?before=2026-07-01&confirm=true
```

**Example response — 200 Successful Response**

```json
{
  "before": "2026-07-01",
  "jobs_deleted": 312,
  "sightings_deleted": 1840
}
```

**Error responses**

`400` — Bad request

```json
{
  "error": {
    "code": "BAD_REQUEST",
    "message": "Bad request",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

`401` — Missing or invalid API key

```json
{
  "error": {
    "code": "UNAUTHORIZED",
    "message": "Missing or invalid API key",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

`422` — Validation error

```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "Validation error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f",
    "details": [
      {
        "loc": "query.limit",
        "message": "Input should be less than or equal to 100",
        "type": "less_than_equal"
      }
    ]
  }
}
```

`500` — Unexpected server error

```json
{
  "error": {
    "code": "INTERNAL_ERROR",
    "message": "Unexpected server error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

### `DELETE /api/v1/admin/jobs`

**Delete jobs by date range / employer / status** — operation id `delete_jobs`

**Irreversible.** Deletes the jobs matching *all* given filters, cascading to their per-run sightings (and, with `include_decisions=true`, your saved / applied / ruled-out marks for them). `from` / `to` are whole days (UTC), inclusive, applied to the date selected by `by`. At least one filter, or `everything=true`, is required. Use `dry_run=true` first to see the counts without deleting; a real delete also needs `confirm=true`. Open jobs can be deleted too; they will reappear on the next ingestion run if the employer still lists them. Requires X-API-Key when auth is enabled.

**Auth:** send `X-API-Key` when the server has an API key configured.

**Parameters**

| Name | In | Type | Required | Default | Description |
|---|---|---|---|---|---|
| `from` | query | string (date) \| null | no | — | First day to include (UTC, YYYY-MM-DD). |
| `to` | query | string (date) \| null | no | — | Last day to include (UTC, YYYY-MM-DD), inclusive. |
| `by` | query | "first_seen_at" \| "last_seen_at" \| "posted_at" \| "closed_at" | no | `"first_seen_at"` | Which date the range applies to. |
| `employer_id` | query | integer \| null | no | — | Only this employer's jobs. |
| `status` | query | "open" \| "closed" \| null | no | — | Only open or only closed jobs. |
| `everything` | query | boolean | no | `false` | Required to delete every job when no other filter is given. |
| `include_decisions` | query | boolean | no | `false` | Also delete your saved / applied / ruled-out marks for these jobs. |
| `dry_run` | query | boolean | no | `false` | Preview: return the counts and delete nothing. |
| `confirm` | query | boolean | no | `false` | Must be true for a real delete. |

**Example request**

```http
DELETE {BASE_URL}/api/v1/admin/jobs?from=2026-09-01&to=2026-09-30&by=first_seen_at
```

**Example response — 200 Successful Response**

```json
{
  "dry_run": true,
  "jobs_matched": 134,
  "jobs_deleted": 0,
  "sightings_deleted": 512,
  "decisions_deleted": 0
}
```

**Error responses**

`400` — Bad request

```json
{
  "error": {
    "code": "BAD_REQUEST",
    "message": "Bad request",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

`401` — Missing or invalid API key

```json
{
  "error": {
    "code": "UNAUTHORIZED",
    "message": "Missing or invalid API key",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

`422` — Validation error

```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "Validation error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f",
    "details": [
      {
        "loc": "query.limit",
        "message": "Input should be less than or equal to 100",
        "type": "less_than_equal"
      }
    ]
  }
}
```

`500` — Unexpected server error

```json
{
  "error": {
    "code": "INTERNAL_ERROR",
    "message": "Unexpected server error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

### `DELETE /api/v1/admin/data`

**Wipe stored data by scope** — operation id `wipe_data`

**Irreversible.** `scope=jobs` deletes all jobs and their sightings. `scope=history` also deletes ingestion runs and their per-employer results. `scope=all` is a full reset: additionally deletes every employer and every decision, and also requires `confirm_text=DELETE EVERYTHING`. Your saved / applied / ruled-out marks are kept for `jobs` and `history` unless `include_decisions=true`. Database migrations are never touched. Use `dry_run=true` to preview the counts. Requires X-API-Key when auth is enabled.

**Auth:** send `X-API-Key` when the server has an API key configured.

**Parameters**

| Name | In | Type | Required | Default | Description |
|---|---|---|---|---|---|
| `scope` | query | "jobs" \| "history" \| "all" | yes | — | jobs \| history \| all (full reset). |
| `include_decisions` | query | boolean | no | `false` | Also delete saved / applied / ruled-out marks. |
| `dry_run` | query | boolean | no | `false` | Preview: return the counts and delete nothing. |
| `confirm` | query | boolean | no | `false` | Must be true for a real delete. |
| `confirm_text` | query | string \| null | no | — | For scope=all: must be exactly 'DELETE EVERYTHING'. |

**Example request**

```http
DELETE {BASE_URL}/api/v1/admin/data?scope=history&include_decisions=false&dry_run=true&confirm=true
```

**Example response — 200 Successful Response**

```json
{
  "dry_run": true,
  "scope": "history",
  "jobs": 134,
  "sightings": 512,
  "ingestion_runs": 30,
  "ingestion_run_employers": 210,
  "decisions": 3,
  "employers": 0
}
```

**Error responses**

`400` — Bad request

```json
{
  "error": {
    "code": "BAD_REQUEST",
    "message": "Bad request",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

`401` — Missing or invalid API key

```json
{
  "error": {
    "code": "UNAUTHORIZED",
    "message": "Missing or invalid API key",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

`422` — Validation error

```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "Validation error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f",
    "details": [
      {
        "loc": "query.limit",
        "message": "Input should be less than or equal to 100",
        "type": "less_than_equal"
      }
    ]
  }
}
```

`500` — Unexpected server error

```json
{
  "error": {
    "code": "INTERNAL_ERROR",
    "message": "Unexpected server error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

### `GET /api/v1/preferences`

**Read runtime preferences** — operation id `get_preferences`

Current values of the settings that can be changed without a restart (age limit for undated postings, scan freshness, role keywords) and how many open jobs the stale-posting rule currently hides.

**Example request**

```http
GET {BASE_URL}/api/v1/preferences
```

**Example response — 200 Successful Response**

```json
{
  "max_undated_age_days": 60,
  "default_max_undated_age_days": 60,
  "is_default": true,
  "hidden_jobs": 41,
  "scan_stale_after_hours": 24,
  "default_scan_stale_after_hours": 24,
  "catch_up_on_start": false,
  "role_keywords": [
    "string"
  ],
  "default_role_keywords": [
    "string"
  ],
  "role_keywords_is_default": true,
  "notify_min_score": 70,
  "source_alert_after_runs": 2,
  "notify_email_to": "you@example.com",
  "notify_desktop": true,
  "notify_email": false,
  "notify_desktop_available": true,
  "notify_email_configured": false,
  "muted_employer_ids": [
    1
  ],
  "muted_title_words": [
    "string"
  ],
  "hunt_profile_is_custom": false
}
```

**Error responses**

`500` — Unexpected server error

```json
{
  "error": {
    "code": "INTERNAL_ERROR",
    "message": "Unexpected server error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

### `PUT /api/v1/preferences`

**Change runtime preferences** — operation id `update_preferences`

Partial update: send only the fields to change; a field set to null is reset to its default. `max_undated_age_days` (0 disables) drops postings with no closing date that are older than that; it takes effect immediately for what is shown and from the next run for ingestion. `scan_stale_after_hours` and `catch_up_on_start` drive the stale-scan warning and the optional startup scan. `role_keywords` replaces the words that mark a job as related to your role. Requires X-API-Key when auth is enabled.

**Auth:** send `X-API-Key` when the server has an API key configured.

**Request body** (`application/json`)

| Field | Type | Required | Default | Description |
|---|---|---|---|---|
| `max_undated_age_days` | integer \| null | no | — | Days (0 disables) after which an undated posting is treated as not live. |
| `scan_stale_after_hours` | integer \| null | no | — | Hours after which the last scan counts as stale. |
| `catch_up_on_start` | boolean \| null | no | — | Run one scan at API startup when the last one is stale. |
| `role_keywords` | string[] \| null | no | — | Role keywords (whole words, case-insensitive). Empty list = none. |
| `notify_min_score` | integer \| null | no | — | Minimum hunt score that triggers a notification (0 = off). |
| `source_alert_after_runs` | integer \| null | no | — | Alert after this many failing or empty scans in a row (0 = off). |
| `notify_email_to` | string \| null | no | — | Address that receives e-mail alerts; null goes back to the server default. |
| `notify_desktop` | boolean \| null | no | — | Enable desktop notifications. |
| `notify_email` | boolean \| null | no | — | Enable e-mail notifications. |
| `muted_employer_ids` | integer[] \| null | no | — | Employer ids to hide from My hunt (replaces the list; null clears it). |
| `muted_title_words` | string[] \| null | no | — | Title words to hide from My hunt (replaces the list; null clears it). |

**Example request**

```http
PUT {BASE_URL}/api/v1/preferences
Content-Type: application/json

{
  "max_undated_age_days": 60,
  "scan_stale_after_hours": 24,
  "catch_up_on_start": true,
  "role_keywords": [
    "java",
    "spring boot",
    "backend"
  ],
  "notify_min_score": 70,
  "source_alert_after_runs": 2,
  "notify_email_to": "you@example.com",
  "notify_desktop": true,
  "notify_email": false,
  "muted_employer_ids": [
    12,
    40
  ],
  "muted_title_words": [
    "sales",
    "teller"
  ]
}
```

**Example response — 200 Successful Response**

```json
{
  "max_undated_age_days": 60,
  "default_max_undated_age_days": 60,
  "is_default": true,
  "hidden_jobs": 41,
  "scan_stale_after_hours": 24,
  "default_scan_stale_after_hours": 24,
  "catch_up_on_start": false,
  "role_keywords": [
    "string"
  ],
  "default_role_keywords": [
    "string"
  ],
  "role_keywords_is_default": true,
  "notify_min_score": 70,
  "source_alert_after_runs": 2,
  "notify_email_to": "you@example.com",
  "notify_desktop": true,
  "notify_email": false,
  "notify_desktop_available": true,
  "notify_email_configured": false,
  "muted_employer_ids": [
    1
  ],
  "muted_title_words": [
    "string"
  ],
  "hunt_profile_is_custom": false
}
```

**Error responses**

`401` — Missing or invalid API key

```json
{
  "error": {
    "code": "UNAUTHORIZED",
    "message": "Missing or invalid API key",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

`422` — Validation error

```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "Validation error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f",
    "details": [
      {
        "loc": "query.limit",
        "message": "Input should be less than or equal to 100",
        "type": "less_than_equal"
      }
    ]
  }
}
```

`500` — Unexpected server error

```json
{
  "error": {
    "code": "INTERNAL_ERROR",
    "message": "Unexpected server error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

### `GET /api/v1/preferences/cv`

**Read the CV used for matching** — operation id `get_cv`

The CV used to compare skills with postings: the one you saved, otherwise the default CV that ships with the app, and the skills of your hunt profile that it mentions.

**Example request**

```http
GET {BASE_URL}/api/v1/preferences/cv
```

**Example response — 200 Successful Response**

```json
{
  "text": "Java developer with 5 years of Spring Boot experience...",
  "is_custom": false,
  "words": 420,
  "skills": [
    "Java",
    "Spring Boot",
    "PostgreSQL"
  ]
}
```

**Error responses**

`500` — Unexpected server error

```json
{
  "error": {
    "code": "INTERNAL_ERROR",
    "message": "Unexpected server error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

### `PUT /api/v1/preferences/cv`

**Save, clear or reset your CV text** — operation id `update_cv`

Stores your CV as plain text (up to 60,000 characters). An empty string turns CV matching off and `text: null` restores the default CV. It is only used locally, to show each job's CV match. Requires X-API-Key when auth is enabled.

**Auth:** send `X-API-Key` when the server has an API key configured.

**Request body** (`application/json`)

| Field | Type | Required | Default | Description |
|---|---|---|---|---|
| `text` | string \| null | yes | — | Your CV as plain text; an empty string switches CV matching off; null resets to the default CV. It stays on this machine and is only used to compare skills with postings. |

**Example request**

```http
PUT {BASE_URL}/api/v1/preferences/cv
Content-Type: application/json

{
  "text": "Java developer with 5 years of Spring Boot experience..."
}
```

**Example response — 200 Successful Response**

```json
{
  "text": "Java developer with 5 years of Spring Boot experience...",
  "is_custom": false,
  "words": 420,
  "skills": [
    "Java",
    "Spring Boot",
    "PostgreSQL"
  ]
}
```

**Error responses**

`401` — Missing or invalid API key

```json
{
  "error": {
    "code": "UNAUTHORIZED",
    "message": "Missing or invalid API key",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

`422` — Validation error

```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "Validation error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f",
    "details": [
      {
        "loc": "query.limit",
        "message": "Input should be less than or equal to 100",
        "type": "less_than_equal"
      }
    ]
  }
}
```

`500` — Unexpected server error

```json
{
  "error": {
    "code": "INTERNAL_ERROR",
    "message": "Unexpected server error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

### `GET /api/v1/preferences/hunt-profile`

**Read the job-hunt profile** — operation id `get_hunt_profile`

The TOML profile that defines your role groups, technologies and exclusions: your saved version, or the packaged default.

**Example request**

```http
GET {BASE_URL}/api/v1/preferences/hunt-profile
```

**Example response — 200 Successful Response**

```json
{
  "toml": "[location]\n...",
  "is_custom": false
}
```

**Error responses**

`500` — Unexpected server error

```json
{
  "error": {
    "code": "INTERNAL_ERROR",
    "message": "Unexpected server error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

### `PUT /api/v1/preferences/hunt-profile`

**Save or reset the job-hunt profile** — operation id `update_hunt_profile`

Validates the TOML (syntax and every regular expression) and stores it; the hunt page, skills summary and role scope use it immediately. Send `toml: null` to restore the packaged default. Requires X-API-Key when auth is enabled.

**Auth:** send `X-API-Key` when the server has an API key configured.

**Request body** (`application/json`)

| Field | Type | Required | Default | Description |
|---|---|---|---|---|
| `toml` | string \| null | yes | — | Complete profile TOML to save, or null to restore the packaged default. |

**Example request**

```http
PUT {BASE_URL}/api/v1/preferences/hunt-profile
Content-Type: application/json

{
  "toml": null
}
```

**Example response — 200 Successful Response**

```json
{
  "toml": "[location]\n...",
  "is_custom": false
}
```

**Error responses**

`400` — Bad request

```json
{
  "error": {
    "code": "BAD_REQUEST",
    "message": "Bad request",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

`401` — Missing or invalid API key

```json
{
  "error": {
    "code": "UNAUTHORIZED",
    "message": "Missing or invalid API key",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

`422` — Validation error

```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "Validation error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f",
    "details": [
      {
        "loc": "query.limit",
        "message": "Input should be less than or equal to 100",
        "type": "less_than_equal"
      }
    ]
  }
}
```

`500` — Unexpected server error

```json
{
  "error": {
    "code": "INTERNAL_ERROR",
    "message": "Unexpected server error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

## Health

Liveness and readiness probes (outside /api/v1).

### `GET /health`

**Liveness probe** — operation id `health_check`

Returns 200 as long as the process is running. Does not touch the database.

**Example request**

```http
GET {BASE_URL}/health
```

**Example response — 200 Successful Response**

```json
{
  "status": "ok"
}
```

**Error responses**

`500` — Unexpected server error

```json
{
  "error": {
    "code": "INTERNAL_ERROR",
    "message": "Unexpected server error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

### `GET /health/ready`

**Readiness probe** — operation id `readiness_check`

Returns 200 when the database is reachable, otherwise 503.

**Example request**

```http
GET {BASE_URL}/health/ready
```

**Example response — 200 Successful Response**

```json
{
  "status": "ready",
  "database": "ok"
}
```

**Error responses**

`500` — Unexpected server error

```json
{
  "error": {
    "code": "INTERNAL_ERROR",
    "message": "Unexpected server error",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

`503` — Service unavailable

```json
{
  "error": {
    "code": "SERVICE_UNAVAILABLE",
    "message": "Service unavailable",
    "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"
  }
}
```

## Data models

TypeScript-style definitions of every request/response schema. `T | null` fields are always present but may be `null`; `field?` may be omitted in requests.

```ts
type AtsType = "greenhouse" | "lever" | "ashby" | "workable" | "smartrecruiters" | "generic_html" | "oracle_cloud" | "wordpress" | "workday" | "taleo" | "bamboohr" | "successfactors" | "cornerstone" | "postbank" | "snapstar" | "peopleshr" | "wp_rest";
```

```ts
type DecisionType = "saved" | "applied" | "interview" | "offer" | "rejected" | "ruled_out";
```

```ts
type EmployerRunStatus = "success" | "failed";
```

```ts
type JobStatus = "open" | "closed";
```

```ts
type RunStatus = "running" | "success" | "partial" | "failed";
```

```ts
interface AiSettingsOut {
  enabled: boolean;  // Local AI on or off.
  ollama_url: string;  // Address of Ollama.
  chat_model: string;  // Reading / chat model.
  embed_model: string;  // Embedding model.
}
```

```ts
interface AiSettingsUpdate {
  enabled?: boolean | null;  // Local AI on or off.
  ollama_url?: string | null;  // Address of Ollama.
  chat_model?: string | null;  // Reading / chat model.
  embed_model?: string | null;  // Embedding model.
}
```

```ts
interface AiStatus {
  enabled: boolean;  // Whether local AI is switched on.
  reachable: boolean;  // Whether Ollama answered.
  ollama_url: string;  // Address of Ollama.
  chat_model: string;  // Model that reads adverts and chats.
  embed_model: string;  // Model that compares text.
  chat_model_ready: boolean;  // The chat model is installed.
  embed_model_ready: boolean;  // The embedding model is installed.
  installed: string[];  // Models installed in Ollama.
  message: string | null;  // What to do when something is missing.
  analysed: number;  // Jobs analysed so far.
}
```

```ts
interface ApplicationsEmailIn {
  to?: string | null;  // Where to send the PDF: one plain e-mail address. Empty = the address set under Settings > Notifications.
  message?: string | null;  // A few words to put above the attachment in the e-mail.
  stage?: "applied" | "interview" | "offer" | "rejected" | null;  // Only applications now at this stage. Empty = every job you applied for.
}
```

```ts
interface ApplicationsEmailOut {
  sent_to: string;  // The address the e-mail was handed to.
  attachment: string;  // Name of the attached PDF.
  applications: number;  // Applications listed in the PDF.
}
```

```ts
interface BestMatch {
  job_id: number;  // Job id.
  title: string;  // Job title.
  employer_name: string;  // Employer name.
  score: number;  // My hunt fit score (0-100).
}
```

```ts
interface BestMatchesOut {
  matches: BestMatch[];  // The jobs that were sent (empty when nothing qualifies).
  results: ChannelResult[];  // One entry per channel used; empty when there was nothing to send.
}
```

```ts
interface BulkStatus {
  running: boolean;  // A bulk analysis is in progress.
  total: number;  // Jobs to analyse in this batch.
  done: number;  // Jobs finished (including failures).
  failed: number;  // Jobs that failed.
}
```

```ts
interface ChannelResult {
  channel: "app" | "desktop" | "email";  // Where it was sent.
  ok: boolean;  // True when the message was handed over.
  detail: string;  // What happened (or why not).
}
```

```ts
interface ChatMessage {
  role: "user" | "assistant";  // Who wrote it.
  content: string;  // The text.
}
```

```ts
interface ChatRequest {
  messages: ChatMessage[];  // The conversation so far; the last one must be the user's question.
  job_id?: number | null;  // Job the question is about (adds its advert and analysis); null = general.
}
```

```ts
interface CheckOut {
  id: string;  // Stable id of the check.
  name: string;  // Display name.
  status: "ok" | "warn" | "error" | "off";  // ok = working; warn = works but needs attention; error = failing; off = not configured or switched off on purpose.
  summary: string;  // One-line result.
  detail: string | null;  // What to do or what went wrong, when it is not ok.
  latency_ms: number | null;  // How long the check took, when it measures something.
  facts: Record<string, unknown>;  // Extra facts shown under the check.
}
```

```ts
interface ChecklistItem {
  text: string;  // What to do.
  done: boolean;  // Whether it is done.
}
```

```ts
interface Contact {
  name: string;  // Contact's name.
  role?: string | null;  // Their role.
  email?: string | null;  // E-mail.
  phone?: string | null;  // Phone.
}
```

```ts
interface CvMatch {
  score: number | null;  // Share of the posting's skills your CV mentions, 0-100 (required skills weigh double); null when the posting names no known skill.
  matched: string[];  // Skills in both the posting and your CV.
  missing: string[];  // Skills the posting names that your CV does not.
}
```

```ts
interface CvOut {
  text: string | null;  // The CV text you saved, or null when none is saved.
  is_custom: boolean;  // True when you saved your own CV (or cleared it); false when the default CV is in use.
  words: number;  // Number of words in the CV.
  skills: string[];  // Skills of your hunt profile's catalog that the CV mentions.
}
```

```ts
interface CvUpdate {
  text: string | null;  // Your CV as plain text; an empty string switches CV matching off; null resets to the default CV. It stays on this machine and is only used to compare skills with postings.
}
```

```ts
interface DecisionIn {
  job_id: number;  // Job to decide on.
  decision: DecisionType;  // saved, applied, interview, offer, rejected or ruled_out.
  note?: string | null;  // Optional note.
  follow_up_on?: string | null;  // Day you want to be reminded to follow up (shown in the digest and calendar). Omit to keep the current one; send null to clear it.
  contacts?: Contact[] | null;  // People you deal with for this job (omit to keep).
  interviews?: Interview[] | null;  // Interviews scheduled (omit to keep).
  checklist?: ChecklistItem[] | null;  // Preparation checklist (omit to keep; new jobs start with a default one).
}
```

```ts
interface DecisionOut {
  job_id: number;  // Job id.
  decision: DecisionType;  // saved, applied, interview, offer, rejected or ruled_out.
  note: string | null;  // Your note.
  follow_up_on: string | null;  // Follow-up reminder day.
  contacts: Contact[];  // Contacts for this job.
  interviews: Interview[];  // Interviews scheduled.
  checklist: ChecklistItem[];  // Preparation checklist.
}
```

```ts
interface DeleteJobsResult {
  dry_run: boolean;  // True when nothing was deleted (preview only).
  jobs_matched: number;  // Jobs that match the filters.
  jobs_deleted: number;  // Jobs actually deleted (0 on a dry run).
  sightings_deleted: number;  // Per-run sightings removed with the jobs (cascade); would-be count on a dry run.
  decisions_deleted: number;  // Saved / applied / ruled-out marks removed with the jobs; would-be count on a dry run.
}
```

```ts
interface DiffLineOut {
  op: "+" | "-" | " ";  // '+' added, '-' removed, ' ' unchanged context.
  text: string;  // The line of description text.
}
```

```ts
interface Digest {
  generated_at: string;  // When this was built (UTC).
  since: string;  // Start of the window: the time you last marked the digest seen (or the `since` you passed; 24 hours ago on the first visit).
  previous_visit_at: string | null;  // When you last marked the digest seen; null if never.
  new_total: number;  // Open jobs first seen since then.
  new_jobs: DigestJob[];  // Newest / best-matching of them (max 30).
  closing_soon: DigestJob[];  // Saved jobs whose deadline is within 7 days, soonest first.
  follow_ups: DigestJob[];  // Applied / interview / saved jobs whose follow-up day is today or overdue.
  stale_applications: DigestJob[];  // Applied / interview jobs with no stage change for a while (default 14 days), longest waiting first: follow up, or mark them rejected.
  upcoming_interviews: DigestInterview[];  // Interviews in the next 7 days, soonest first.
  gone: DigestJob[];  // Saved / applied / interview jobs that closed or expired since then.
}
```

```ts
interface DigestInterview {
  job_id: number;  // Job id.
  title: string;  // Job title.
  employer_name: string;  // Employer name.
  url: string;  // Posting URL.
  at: string;  // When it takes place (UTC).
  kind: string;  // Type of interview.
}
```

```ts
interface DigestJob {
  job_id: number;  // Job id.
  employer_name: string;  // Employer name.
  title: string;  // Job title.
  location: string | null;  // Location as published.
  url: string;  // Posting URL.
  is_kenya: boolean;  // True for Kenya-based jobs.
  role_match: boolean;  // Title matches your role keywords.
  expires_at: string | null;  // Deadline (UTC), if published.
  days_left: number | null;  // Days until the deadline.
  stage: DecisionType | null;  // Your pipeline stage for this job, if you decided on it.
  follow_up_on: string | null;  // Follow-up reminder day.
  first_seen_at: string | null;  // When Job Radar first saw it (UTC); only set for new jobs.
  days_in_stage: number | null;  // Days since the current stage began; only set for stale applications.
}
```

```ts
interface DigestSeen {
  last_visit_at: string;  // The time now recorded as your last visit (UTC).
}
```

```ts
interface DiscoverIn {
  url: string;  // An employer's careers page or a direct ATS board URL.
}
```

```ts
interface DiscoverOut {
  url: string;  // The URL that was examined.
  detected: boolean;  // True when a supported ATS was found in the URL or the page.
  ats_type: AtsType | null;  // Detected adapter.
  ats_identifier: string | null;  // Identifier read from the matched URL (never guessed).
  matched_url: string | null;  // The URL the detection is based on.
  selector_config: Record<string, unknown> | null;  // Suggested adapter options, if any.
  suggested_name: string;  // Suggested display name.
  suggested_slug: string;  // Suggested slug.
  verified: boolean;  // True when the live source answered and returned a job list.
  jobs_found: number | null;  // Jobs the live source returned (null if it could not be read).
  sample_titles: string[];  // Up to 5 titles from the live source.
  already_tracked_as: string | null;  // Slug of an existing employer that already uses this source.
  notes: string[];  // What happened, in plain words.
}
```

```ts
interface EligibilitySummary {
  mandatory: StatusCounts;  // Counts for mandatory requirements.
  desirable: StatusCounts;  // Counts for desirable requirements.
}
```

```ts
interface EmployerCount {
  employer_id: number;  // Employer id.
  employer_name: string;  // Employer name.
  count: number;  // Postings first seen in the range.
}
```

```ts
interface EmployerCreate {
  name: string;  // Display name.
  slug: string;  // Unique URL-safe identifier (lowercase letters, digits, hyphens).
  careers_url: string;  // Public careers page of the employer.
  ats_type: AtsType;  // Which adapter fetches this employer's jobs.
  ats_identifier?: string | null;  // Board token / company slug on the ATS. Required unless ats_type is generic_html.
  selector_config?: Record<string, unknown> | null;  // CSS selector configuration; only used when ats_type is generic_html.
  country?: string | null;  // Country (free text).
  is_active?: boolean;  // Inactive employers are skipped by ingestion.
}
```

```ts
interface EmployerHealth {
  employer_id: number;  // Employer id.
  employer_name: string;  // Employer name.
  employer_slug: string;  // Employer slug.
  ats_type: string;  // Source adapter used.
  health: "healthy" | "failing" | "empty" | "never_run";  // failing = the latest fetch failed; empty = the latest fetch worked but returned no jobs; never_run = no fetch recorded yet.
  consecutive_failures: number;  // Failed fetches in a row, counting back from the latest.
  last_run_at: string | null;  // When the latest fetch happened (UTC).
  last_success_at: string | null;  // When a fetch last succeeded (UTC).
  last_error: string | null;  // Error of the latest fetch, if it failed.
  open_jobs: number;  // Jobs currently shown for this employer.
  recent: RecentResult[];  // Latest results, oldest first (for a trend).
  suggestion: string | null;  // What to try for a failing, empty or never-scanned source; null when healthy.
}
```

```ts
interface EmployerHealthReport {
  items: EmployerHealth[];  // Active employers, failing and empty sources first.
}
```

```ts
interface EmployerOut {
  id: number;  // Employer id.
  name: string;  // Display name.
  slug: string;  // Unique URL-safe identifier.
  careers_url: string;  // Public careers page.
  ats_type: AtsType;  // Adapter type.
  ats_identifier: string | null;  // Board token / company slug.
  selector_config: Record<string, unknown> | null;  // CSS selector configuration (generic_html only).
  country: string | null;  // Country.
  is_active: boolean;  // Whether ingestion fetches this employer.
  created_at: string;  // Creation time (UTC).
  updated_at: string;  // Last update time (UTC).
}
```

```ts
interface EmployerOutcome {
  employer_id: number;  // Employer id.
  employer_name: string;  // Employer name.
  applications: number;  // Applications sent to this employer.
  interviews: number;  // Of those, how many reached an interview.
  offers: number;  // Of those, how many became an offer.
  rejections: number;  // Of those, how many were rejected.
  waiting: number;  // Applied and no later stage recorded.
  median_days_to_response: number | null;  // Median days from applying to the first later stage; null when none yet.
}
```

```ts
interface EmployerTrend {
  employer_id: number;  // Employer id.
  employer_name: string;  // Employer name.
  total: number;  // Postings first seen over all the weeks.
  new_per_week: number[];  // New postings per week, aligned with `weeks`.
}
```

```ts
interface EmployerUpdate {
  name?: string | null;  // Display name.
  slug?: string | null;  // Unique URL-safe identifier.
  careers_url?: string | null;  // Public careers page.
  ats_type?: AtsType | null;  // Adapter type.
  ats_identifier?: string | null;  // Board token / company slug.
  selector_config?: Record<string, unknown> | null;  // CSS selector configuration (generic_html).
  country?: string | null;  // Country.
  is_active?: boolean | null;  // Whether ingestion should fetch this employer.
}
```

```ts
interface ErrorBody {
  code: string;  // Stable machine-readable error code.
  message: string;  // Human-readable explanation.
  request_id?: string | null;  // Value of the X-Request-ID header; quote it when reporting a problem.
  details?: ErrorDetail[] | null;  // Per-field problems (only for VALIDATION_ERROR).
}
```

```ts
interface ErrorDetail {
  loc: string;  // Where the problem is (e.g. 'query.limit').
  message: string;  // What is wrong.
  type: string;  // Machine-readable validation error type.
}
```

```ts
interface ErrorResponse {
  error: ErrorBody;  // Error details.
}
```

```ts
interface Evidence {
  label: "direct" | "transferable" | "missing";  // direct = a CV line says nearly the same; transferable = a related CV line; missing = nothing close. A guide, not proof: read the line.
  similarity: number;  // Cosine similarity of the requirement and the closest CV line (0-1).
  cv_line: string | null;  // The closest line of your CV; null when the CV is empty.
}
```

```ts
interface FactJob {
  employer: string;  // Where you worked.
  title: string;  // Your job title there.
  start: string;  // First month, YYYY-MM.
  end?: string | null;  // Last month, YYYY-MM; null = still there.
  technologies?: string[];  // Tools you really used in this job.
  domains?: string[];  // Areas you really worked in during this job.
}
```

```ts
interface Facts {
  degree?: string | null;  // Highest qualification, in your words.
  certifications?: string[];  // Certifications you hold.
  jobs?: FactJob[];  // Your jobs, with dates and tags.
}
```

```ts
interface FactsOut {
  facts: Facts | null;  // What you saved; null until then.
}
```

```ts
interface FieldChangeOut {
  field: string;  // Which field changed.
  before: string | null;  // Previous value.
  after: string | null;  // New value.
}
```

```ts
interface FunnelOut {
  applications: number;  // Jobs you applied for (ever).
  stages: FunnelStage[];  // Applied, interview and offer counts and rates.
  rejected: number;  // Applications recorded as rejected.
  waiting: number;  // Applications with no later stage yet.
  median_days_to_response: number | null;  // Median days from applying to the first later stage across all employers.
  saved: number;  // Jobs currently saved and not yet applied for.
  ruled_out: number;  // Jobs you ruled out.
  by_employer: EmployerOutcome[];  // Outcomes per employer, most first.
  weekly: WeekCount[];  // Applications per week, last 12 weeks, oldest first.
}
```

```ts
interface FunnelStage {
  stage: string;  // Pipeline stage: applied, interview or offer.
  count: number;  // Applications that reached this stage.
  rate_from_previous: number | null;  // Share of the previous stage that got here (0-1); null for the first stage.
}
```

```ts
interface Gap {
  requirement: string;  // A requirement of the advert that My facts and your CV do not back.
  kind: "mandatory" | "desirable";  // How the advert marks it.
  status: string;  // Eligibility from My facts (not_met or unverified).
}
```

```ts
interface HealthOut {
  status: string;  // Always 'ok' while the process is up.
}
```

```ts
interface HuntCategory {
  id: number;  // Role group number (99 = no profile group, but the title matches your role keywords).
  name: string;  // Role group name.
}
```

```ts
interface HuntJob {
  job_id: number;  // Job id (use with /jobs/{id} and decisions).
  employer_id: number;  // Employer id.
  employer_name: string;  // Employer name.
  title: string;  // Job title as published.
  location: string | null;  // Location as published.
  location_tier: "Nairobi" | "Kenya" | "outside Kenya";  // Nairobi ranks above the rest of Kenya.
  arrangement: "on-site" | "hybrid" | "remote" | "not stated";  // Work arrangement, only when the posting says so.
  employment_class: "permanent / full-time" | "contract / short-term" | "not stated";  // Employment type, only when the posting says so.
  salary: string | null;  // Salary exactly as disclosed by the posting; null when not stated.
  posted_at: string | null;  // Posted time (UTC), if published.
  expires_at: string | null;  // Application deadline (UTC), if published.
  days_left: number | null;  // Days until the deadline (0 = today); null if unknown.
  apply_url: string;  // Direct link to the employer's posting / application page.
  category_id: number | null;  // Matched role group, or null for 'other roles'.
  category_name: string | null;  // Matched role group name.
  score: number;  // Fit score 0-100 (explained by `reasons`).
  reasons: string[];  // Why this job is relevant, one short sentence each.
  stack: string[];  // Technologies detected in the posting (priority ones first).
  first_seen_at: string;  // When Job Radar first saw this posting (UTC).
  experience_years: number | null;  // Years of experience the posting asks for (largest minimum it states); null when it states none.
  seniority: "entry" | "mid" | "senior" | "not stated";  // From the stated years (0-2 entry, 3-5 mid, 6+ senior), else from the title's seniority words.
  cv_match: CvMatch | null;  // How well your saved CV covers the posting's skills; null when no CV is saved.
  skills: JobSkill[];  // Every known skill the posting names: yours first, then the other required ones (the gap), then nice-to-haves.
  flags: string[];  // Things to check, e.g. 'employment type not stated', 'closing soon'.
  filtered_reason: string | null;  // Why it falls outside your criteria (outside Kenya, contract, remote-only, frontend); null if it fits.
  verification: "confirmed" | "unverified";  // 'confirmed' = on the employer's official listing, recently seen, and not past a deadline.
  verification_reason: string;  // One line explaining the verification status.
  duplicates: number;  // Other live postings of the same title and location by this employer that were folded into this one.
  decision: DecisionType | null;  // Your decision about this job, if any.
  note: string | null;  // Your note on this job, if any.
  previous_application: PreviousApplication | null;  // Set when you already applied for a near-identical posting at this employer (a repost of the same role); null otherwise.
  apply_email: string | null;  // E-mail address the posting asks you to send your application to; null when it names none.
  apply_subject: string | null;  // Reference the posting asks you to put in the e-mail subject; null when it names none.
}
```

```ts
interface HuntProfileOut {
  toml: string;  // The effective hunt profile as TOML text.
  is_custom: boolean;  // False when this is the packaged default.
}
```

```ts
interface HuntProfileUpdate {
  toml: string | null;  // Complete profile TOML to save, or null to restore the packaged default.
}
```

```ts
interface HuntResponse {
  generated_at: string;  // When the analysis ran (UTC).
  total: number;  // Live jobs analysed.
  categories: HuntCategory[];  // Role groups, for the sidebar.
  priority_stack: string[];  // Technologies you prioritise, in profile order.
  items: HuntJob[];  // Every live job with its analysis, best fit first.
}
```

```ts
interface IngestionRunDetail {
  id: number;  // Run id.
  started_at: string;  // When the run started (UTC).
  finished_at: string | null;  // When it finished (UTC); null while running.
  status: RunStatus;  // running, success, partial (some employers failed) or failed.
  employers_attempted: number;  // Employers fetched in this run.
  employers_failed: number;  // Employers whose fetch failed.
  jobs_found: number;  // Jobs returned by successful fetches.
  jobs_new: number;  // Jobs seen for the first time.
  jobs_closed: number;  // Jobs detected as gone.
  employers: RunEmployerOut[];  // Per-employer results.
}
```

```ts
interface IngestionRunOut {
  id: number;  // Run id.
  started_at: string;  // When the run started (UTC).
  finished_at: string | null;  // When it finished (UTC); null while running.
  status: RunStatus;  // running, success, partial (some employers failed) or failed.
  employers_attempted: number;  // Employers fetched in this run.
  employers_failed: number;  // Employers whose fetch failed.
  jobs_found: number;  // Jobs returned by successful fetches.
  jobs_new: number;  // Jobs seen for the first time.
  jobs_closed: number;  // Jobs detected as gone.
}
```

```ts
interface Interview {
  at: string;  // When it takes place (UTC).
  kind: string;  // Type of interview.
  notes?: string | null;  // Notes.
}
```

```ts
interface InterviewPrepOut {
  job_id: number;  // Job id.
  state: "missing" | "ready" | "stale" | "failed";  // missing = never made; stale = the job, your CV or the model changed since; failed = the last attempt failed (see error).
  created_at: string | null;  // When it was made (UTC).
  chat_model: string | null;  // Model that wrote the questions.
  error: string | null;  // Why the last attempt failed.
  questions: InterviewQuestion[];  // Questions written by the local model from the advert. Only the questions come from the model: the evidence beside each is copied from your CV by code.
  gaps: Gap[];  // Requirements neither your facts nor your CV back, worked out by code. Empty when the job has not been analysed.
  analysed: boolean;  // True when the job has been analysed (gaps need that).
}
```

```ts
interface InterviewQuestion {
  question: string;  // A question the advert suggests you will be asked.
  checks: string;  // What the interviewer is probably checking.
  evidence: QuestionEvidence | null;  // Your closest CV line, or null when nothing in your CV comes close: prepare an honest answer instead of stretching.
}
```

```ts
interface JobAiAnalysis {
  job_id: number;  // Job id.
  state: "ready" | "stale" | "missing" | "failed";  // ready = up to date; stale = the advert, CV or a model changed since; missing = not analysed yet; failed = the last attempt failed.
  analysed_at: string | null;  // When it was read by the model.
  chat_model: string | null;  // Model that read the advert.
  embed_model: string | null;  // Model that compared it with the CV.
  error: string | null;  // Why the last attempt failed.
  experience_years: number | null;  // Overall years of experience the advert asks for.
  degree: string | null;  // Qualification the advert asks for.
  requirements: RequirementResult[];  // Requirements, mandatory first, with eligibility and evidence.
  summary: EligibilitySummary;  // How many of each kind are met.
  facts_filled: boolean;  // False while My facts is empty, so experience cannot be checked.
}
```

```ts
interface JobChangeOut {
  changed_at: string;  // When Job Radar noticed the edit (UTC).
  fields: FieldChangeOut[];  // Structured fields that changed.
  description_diff: DiffLineOut[];  // Line diff of the description (empty when it did not change; max 200 lines).
}
```

```ts
interface JobHistory {
  job_id: number;  // Job id.
  changes: JobChangeOut[];  // Edits the employer made since Job Radar first saw it, newest first.
}
```

```ts
interface JobOut {
  id: number;  // Job id.
  employer_id: number;  // Owning employer id.
  employer_name: string;  // Owning employer's display name.
  external_id: string;  // Id of the posting on the source system.
  title: string;  // Job title as published.
  location: string | null;  // Location text as published.
  is_remote: boolean;  // True if the posting is remote.
  department: string | null;  // Department / team.
  employment_type: string | null;  // Employment type as published.
  description_text: string;  // Plain-text description.
  url: string;  // Link to the posting.
  posted_at: string | null;  // Publication time, if the source provides it (UTC).
  expires_at: string | null;  // Application deadline (UTC, date precision) when the source publishes one; the job is live through that day. Null when unknown.
  salary_text: string | null;  // Salary text, if published.
  status: JobStatus;  // 'open' while listed at the source; 'closed' once it disappears.
  first_seen_at: string;  // When Job Radar first saw it (UTC).
  last_seen_at: string;  // Last ingestion run that saw it (UTC).
  closed_at: string | null;  // When it was detected as gone (UTC).
  duplicates?: number;  // With `collapse_duplicates=true`: other matching postings of the same employer, title and location that this one stands for. Otherwise 0.
  role_match?: boolean;  // True when the job title contains one of your role keywords (JOBRADAR_ROLE_KEYWORDS). Such jobs are listed first within Kenya / outside Kenya, followed by jobs that only mention a keyword in the description.
  is_kenya: boolean;  // True when the job is located in Kenya (primary market). False jobs are secondary.
}
```

```ts
interface JobSkill {
  name: string;  // Technology or tool named in the posting.
  level: "required" | "advantage";  // 'required' = in the title or stated as expected; 'advantage' = only listed as preferred / nice to have.
  yours: boolean;  // True when it is one of your priority technologies (see your hunt profile).
}
```

```ts
interface MarkReadIn {
  ids?: number[] | null;  // Notifications to mark read; omit to mark every one read.
}
```

```ts
interface NotificationList {
  unread: number;  // How many are unread.
  items: NotificationOut[];  // Newest first (at most 50).
}
```

```ts
interface NotificationOut {
  id: number;  // Notification id.
  kind: "matches" | "source" | "test" | "info";  // What it is about: new matches, a broken source, a test, or general info.
  title: string;  // Headline.
  body: string;  // Details, one item per line.
  link: string | null;  // App page to open for it.
  created_at: string;  // When it was created (UTC).
  read: boolean;  // True once you opened or marked it read.
}
```

```ts
interface Page<T> {
  items: T[];  // Items on this page.
  total: number;  // Total number of items matching the filters.
  limit: number;  // Page size that was applied.
  offset: number;  // Number of items skipped.
}
```

```ts
interface PostingBucket {
  bucket_start: string;  // Start of the day/week bucket (UTC).
  count: number;  // New postings first seen in the bucket (0 when none).
}
```

```ts
interface PreferencesOut {
  max_undated_age_days: number;  // Postings with NO closing date that were posted more than this many days ago are treated as no longer live: not ingested, not listed, not counted. 0 = keep all.
  default_max_undated_age_days: number;  // The server default (JOBRADAR_MAX_UNDATED_AGE_DAYS) used when not overridden.
  is_default: boolean;  // True when no override is stored for max_undated_age_days.
  hidden_jobs: number;  // Open jobs the stale-posting rule currently hides (0 when the rule is off).
  scan_stale_after_hours: number;  // The UI warns when the last successful scan is older than this many hours.
  default_scan_stale_after_hours: number;  // Server default for scan_stale_after_hours.
  catch_up_on_start: boolean;  // When true, the API runs one scan at startup if the last one is stale.
  role_keywords: string[];  // Whole words that mark a job as related to your role (listed first).
  default_role_keywords: string[];  // Server default role keywords.
  role_keywords_is_default: boolean;  // True when no override is stored for role_keywords.
  notify_min_score: number;  // After a scan, a new job scoring at least this (My hunt score, 0-100) triggers a notification. 0 = notifications off.
  source_alert_after_runs: number;  // Notify me when an employer's source fails, or suddenly returns no jobs, this many scans in a row. 0 = off.
  notify_email_to: string | null;  // E-mail address that receives alerts (set in Settings, else the server's JOBRADAR_NOTIFY_EMAIL_TO, else the sender address).
  notify_desktop: boolean;  // Send notifications as desktop notifications (notify-send).
  notify_email: boolean;  // Also send them by e-mail (needs the SMTP settings on the server).
  notify_desktop_available: boolean;  // True when `notify-send` exists on the server's machine.
  notify_email_configured: boolean;  // True when SMTP host and recipient are configured on the server.
  muted_employer_ids: number[];  // Employers hidden from My hunt (their jobs go to the filtered-out group).
  muted_title_words: string[];  // Whole words that hide a job from My hunt when they appear in its title.
  hunt_profile_is_custom: boolean;  // True when you have saved your own hunt profile (TOML).
}
```

```ts
interface PreferencesUpdate {
  max_undated_age_days?: number | null;  // Days (0 disables) after which an undated posting is treated as not live.
  scan_stale_after_hours?: number | null;  // Hours after which the last scan counts as stale.
  catch_up_on_start?: boolean | null;  // Run one scan at API startup when the last one is stale.
  role_keywords?: string[] | null;  // Role keywords (whole words, case-insensitive). Empty list = none.
  notify_min_score?: number | null;  // Minimum hunt score that triggers a notification (0 = off).
  source_alert_after_runs?: number | null;  // Alert after this many failing or empty scans in a row (0 = off).
  notify_email_to?: string | null;  // Address that receives e-mail alerts; null goes back to the server default.
  notify_desktop?: boolean | null;  // Enable desktop notifications.
  notify_email?: boolean | null;  // Enable e-mail notifications.
  muted_employer_ids?: number[] | null;  // Employer ids to hide from My hunt (replaces the list; null clears it).
  muted_title_words?: string[] | null;  // Title words to hide from My hunt (replaces the list; null clears it).
}
```

```ts
interface PreviousApplication {
  title: string;  // Title of the earlier posting you applied for.
  stage: DecisionType;  // Where that application got to: applied, interview, offer or rejected.
  applied_on: string | null;  // Day you marked it applied, if recorded.
  updated_on: string | null;  // Day of its latest stage change.
}
```

```ts
interface PrivacyFlagOut {
  kind: string;  // What is asked for.
  label: string;  // Plain-language description.
  severity: "high" | "medium";  // 'high' for identity and personal details, 'medium' for salary, photo and statutory numbers.
  source: "advert" | "employer";  // 'advert' = found in the advert text; 'employer' = a note you recorded on the employer (selector_config.sensitive_application).
  snippet: string;  // The text around the match, so you can judge it yourself.
}
```

```ts
interface PrivacyOut {
  job_id: number;  // Job id.
  flags: PrivacyFlagOut[];  // Sensitive data the advert (or your note on the employer) says is requested. Empty means none was found in the advert, not that the application form asks for none.
}
```

```ts
interface PurgeOut {
  before: string;  // Cut-off date that was applied.
  jobs_deleted: number;  // Closed jobs deleted.
  sightings_deleted: number;  // Job sightings deleted with them.
}
```

```ts
interface QuestionEvidence {
  cv_line: string;  // The line of your CV closest in meaning to the question, copied verbatim.
  similarity: number;  // Closeness of that line to the question (0-1).
  label: "direct" | "transferable" | "missing";  // How close: this ranks CV lines, it does not prove a skill.
}
```

```ts
interface ReadinessOut {
  status: string;  // 'ready' when dependencies are reachable.
  database: string;  // Result of the database connectivity check.
}
```

```ts
interface RecentResult {
  status: EmployerRunStatus;  // Result of that run.
  jobs_found: number;  // Jobs returned by that run.
  run_started_at: string;  // When that run started (UTC).
}
```

```ts
interface RequirementResult {
  text: string;  // The requirement as the advert states it.
  kind: "mandatory" | "desirable";  // mandatory = the advert requires it; desirable = preferred / an advantage.
  category: "experience" | "education" | "certification" | "skill" | "other";  // What sort of requirement.
  skill: string | null;  // The single technology or tool it is about, when there is one.
  years: number | null;  // Years the advert asks for, when stated.
  status: "met" | "partly_met" | "not_met" | "unverified";  // Decided by code from My facts, not by the model.
  detail: string;  // One line explaining the status.
  months: number | null;  // Months of matching experience in My facts, when measured.
  evidence: Evidence | null;  // Closest CV line; null when embeddings were not available.
}
```

```ts
interface RunEmployerOut {
  employer_id: number;  // Employer id.
  employer_name: string;  // Employer name.
  employer_slug: string;  // Employer slug.
  status: EmployerRunStatus;  // Result for this employer.
  jobs_found: number;  // Jobs returned for this employer.
  error_message: string | null;  // Why the fetch failed, if it did.
  duration_ms: number;  // Fetch duration in milliseconds.
}
```

```ts
interface SavedSearchIn {
  page: "jobs" | "hunt";  // Which page the filters belong to.
  name: string;  // Name, unique per page. Saving an existing name replaces it.
  params: Record<string, unknown>;  // The page's filters, stored as given and handed back unchanged.
}
```

```ts
interface SavedSearchList {
  items: SavedSearchOut[];  // Saved searches, newest first.
}
```

```ts
interface SavedSearchOut {
  id: number;  // Saved search id.
  page: "jobs" | "hunt";  // Page it belongs to.
  name: string;  // Name.
  params: Record<string, unknown>;  // The filters.
  created_at: string;  // When saved (UTC).
}
```

```ts
interface SkillCount {
  skill: string;  // Technology or tool mentioned in postings.
  count: number;  // Postings that mention it (required or as an advantage).
  required_count: number;  // Postings where it is in the title or stated as expected.
  advantage_count: number;  // Postings that only list it as an 'added advantage' / preferred.
  share: number;  // count / jobs_considered (0-1).
}
```

```ts
interface SkillsSummary {
  from: string;  // Range start applied (UTC).
  to: string;  // Range end applied (UTC).
  scope: string;  // 'all' postings or only 'roles' in your role groups.
  jobs_considered: number;  // Live postings the shares are based on.
  jobs_without_description: number;  // Considered postings with no description text (they cannot match any skill).
  items: SkillCount[];  // Skills, most mentioned first; zero-count skills omitted.
}
```

```ts
interface SourceTestOut {
  ok: boolean;  // True when the source answered and could be read.
  jobs_found: number;  // Postings the source returned right now that a scan would keep.
  skipped_old: number;  // Postings returned but skipped because they have no closing date and are older than your 'old postings' limit (Settings).
  sample_titles: string[];  // Up to five titles it returned, so you can see it reads the right page.
  error: string | null;  // Why the fetch failed, if it did.
  suggestion: string | null;  // What to try next, in plain words; null when nothing is wrong.
  duration_ms: number;  // How long the test took.
}
```

```ts
interface StageEvent {
  stage: DecisionType;  // Stage entered.
  at: string;  // When (UTC).
}
```

```ts
interface StatsSeries<T> {
  from: string;  // Range start applied (UTC).
  to: string;  // Range end applied (UTC).
  items: T[];  // Aggregated rows.
}
```

```ts
interface StatusCounts {
  met: number;  // Requirements met.
  partly_met: number;  // Requirements partly met.
  not_met: number;  // Requirements not met.
  unverified: number;  // Requirements that could not be checked.
}
```

```ts
interface SuggestionIn {
  careers_url: string;  // The employer's careers page or a direct ATS board URL.
  name?: string | null;  // What to call the employer (default: guessed from the page).
  note?: string | null;  // Why you want to track it.
}
```

```ts
interface SuggestionList {
  items: SuggestionOut[];  // Suggestions, newest first.
}
```

```ts
interface SuggestionOut {
  id: number;  // Suggestion id.
  careers_url: string;  // The page to look at.
  name: string | null;  // Name you gave it, if any.
  note: string | null;  // Your note.
  source: string;  // 'manual' = you added it; 'advert' = a link found in a live job advert.
  status: string;  // 'new' = waiting; 'accepted' = an employer was created; 'dismissed'.
  discovery: DiscoverOut | null;  // What checking the page found (null until it has been checked).
  employer_id: number | null;  // The employer created when you accepted it.
  created_at: string;  // When it was added (UTC).
}
```

```ts
interface SuggestionScanOut {
  added: number;  // New suggestions found in live job adverts.
  examined_hosts: number;  // Hosts linked from adverts that are not an employer you track.
}
```

```ts
interface SummaryOut {
  open_jobs: number;  // Jobs currently open.
  new_today: number;  // Jobs first seen since 00:00 UTC today.
  kenya_open_jobs: number;  // Open jobs located in Kenya (primary market).
  kenya_new_today: number;  // Kenyan jobs first seen since 00:00 UTC today.
  closed_today: number;  // Jobs detected as closed since 00:00 UTC today.
  employers_count: number;  // Active employers being tracked.
  last_successful_run_at: string | null;  // Finish time of the latest run with status success or partial; null if none.
}
```

```ts
interface SystemHealth {
  generated_at: string;  // When this was checked (UTC).
  overall: "ok" | "degraded" | "down";  // down = the database is unreachable; degraded = something needs attention.
  version: string;  // API version.
  uptime_seconds: number;  // How long this API process has been running.
  checks: CheckOut[];  // Every check, in display order.
}
```

```ts
interface TestNotificationOut {
  results: ChannelResult[];  // One entry per enabled channel; empty when none is enabled.
}
```

```ts
interface TimeToClose {
  employer_id: number;  // Employer id.
  employer_name: string;  // Employer name.
  closed_jobs: number;  // Closed postings the median is based on.
  median_days: number;  // Median days from first seen to detected gone.
}
```

```ts
interface TimeToCloseReport {
  items: TimeToClose[];  // Employers, fastest-closing first.
}
```

```ts
interface TitleCount {
  title: string;  // Normalised (lower-cased) job title.
  count: number;  // Postings first seen in the range.
  role_match?: boolean;  // True when the title matches your role keywords (JOBRADAR_ROLE_KEYWORDS).
}
```

```ts
interface TrackedJob {
  job_id: number;  // Job id.
  employer_id: number;  // Employer id.
  employer_name: string;  // Employer name.
  title: string;  // Job title.
  location: string | null;  // Location as published.
  url: string;  // Posting URL.
  decision: DecisionType;  // Current stage.
  note: string | null;  // Your note.
  follow_up_on: string | null;  // Follow-up reminder day.
  is_live: boolean;  // True while the posting is still open and not past its deadline.
  expires_at: string | null;  // Deadline (UTC), if published.
  closed_at: string | null;  // When the posting was detected as gone (UTC).
  days_left: number | null;  // Days until the deadline; null if unknown.
  stage_changed_at: string;  // When the current stage was entered (UTC).
  history: StageEvent[];  // Stages entered, oldest first.
  contacts: Contact[];  // Contacts for this job.
  interviews: Interview[];  // Interviews scheduled.
  checklist: ChecklistItem[];  // Preparation checklist.
}
```

```ts
interface TrackerResponse {
  generated_at: string;  // When this was built (UTC).
  stages: DecisionType[];  // Pipeline stage order for display.
  items: TrackedJob[];  // Every tracked job, most recently changed first.
}
```

```ts
interface TrendsOut {
  weeks: string[];  // Start of each week (UTC, Monday), oldest first.
  new_per_week: number[];  // Postings first seen per week (any status).
  closed_per_week: number[];  // Postings detected as gone per week.
  employers: EmployerTrend[];  // The employers with the most new postings, busiest first.
}
```

```ts
interface WeekCount {
  week_start: string;  // Monday of the week (UTC).
  applications: number;  // Applications sent that week.
}
```

```ts
interface WeekStats {
  saved: number;  // Jobs you saved that week.
  applied: number;  // Applications you sent.
  interviews: number;  // Jobs that reached the interview stage.
  offers: number;  // Offers received.
  rejected: number;  // Rejections recorded.
  new_matches: number;  // New postings in your role groups, inside your criteria, first seen that week.
}
```

```ts
interface WeeklyReview {
  week_start: string;  // Monday 00:00 UTC of the current week.
  this_week: WeekStats;  // Monday until now.
  last_week: WeekStats;  // The previous Monday-Sunday.
}
```

```ts
interface WipeResult {
  dry_run: boolean;  // True when nothing was deleted (preview only).
  scope: "jobs" | "history" | "all";  // What was (or would be) deleted.
  jobs: number;  // Jobs removed.
  sightings: number;  // Job sightings removed.
  ingestion_runs: number;  // Ingestion runs removed.
  ingestion_run_employers: number;  // Per-employer rows of those runs removed.
  decisions: number;  // Saved / applied / ruled-out marks removed.
  employers: number;  // Employers removed.
}
```

## Suggested screens

### Dashboard

Headline numbers (Kenya open jobs and new today first, then other regions, active employers, last successful run), a postings-over-time chart and top titles / employers / skills lists. Default the stats to `region=kenya` with an 'All regions' toggle.

- `GET /api/v1/stats/summary`
- `GET /api/v1/stats/postings-over-time`
- `GET /api/v1/stats/top-titles`
- `GET /api/v1/stats/top-employers`
- `GET /api/v1/stats/skills`

### My hunt (job-hunt page with sidebar)

One call (`get_hunt`) returns every live job already analysed against the user's role profile: role group 1-6, fit score and reasons, detected tech stack, salary and deadline exactly as published (null / 'not stated' otherwise), work arrangement, employment type, verification status and the user's decision. Filter client-side in a sticky left sidebar (status, role group with counts, location, arrangement, employment, technology, employer, closing soon, decisions). Show 'Confirmed open' and 'Status can't be verified' as two separate sections; keep jobs with `filtered_reason` in a collapsed 'Filtered out' group. Save / Applied / Rule out call the decision endpoints; applied and ruled-out jobs are hidden by default.

- `GET /api/v1/hunt`
- `PUT /api/v1/hunt/decisions`
- `DELETE /api/v1/hunt/decisions/{job_id}`

### Jobs list

Search box (`q`), a Kenya-first / Kenya-only / Outside-Kenya switch (`region`), filters (employer, location, remote, employment type, first-seen range), sort selector, limit/offset pagination, and a 'new since' badge/tab using the new-jobs endpoint. Kenyan jobs (`is_kenya: true`) are listed first; show other jobs as secondary (muted, with an 'Outside Kenya' badge) rather than hiding them.

- `GET /api/v1/jobs`
- `GET /api/v1/jobs/new`
- `GET /api/v1/employers`

### Job detail

Full posting with description, salary, first/last seen and closed dates.

- `GET /api/v1/jobs/{job_id}`

### Employers management

Table of employers with create/edit/deactivate/delete. Show a note that delete also removes the employer's jobs; prefer toggling `is_active`.

- `GET /api/v1/employers`
- `POST /api/v1/employers`
- `GET /api/v1/employers/{employer_id}`
- `PATCH /api/v1/employers/{employer_id}`
- `DELETE /api/v1/employers/{employer_id}`

### Ingestion runs

History table of runs with status and counts, a run-detail drawer with per-employer results/errors, and a 'Run now' button (poll the run until `status` is not `running`).

- `GET /api/v1/ingestion/runs`
- `GET /api/v1/ingestion/runs/{run_id}`
- `POST /api/v1/ingestion/runs`

### Admin / retention (optional)

Confirmation dialog that purges closed jobs older than a chosen date.

- `DELETE /api/v1/admin/jobs/purge`
