"""Common Pydantic models: base class, page envelope, error envelope."""

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

# "kenya": jobs located in Kenya (primary market); "other": everything else (secondary).
Region = Literal["kenya", "other"]


class ApiModel(BaseModel):
    """Base for response models. `from_attributes` lets us build them from ORM objects."""

    model_config = ConfigDict(from_attributes=True)


class Page[T](BaseModel):
    """Envelope for every list endpoint."""

    items: list[T] = Field(description="Items on this page.")
    total: int = Field(description="Total number of items matching the filters.", examples=[135])
    limit: int = Field(description="Page size that was applied.", examples=[20])
    offset: int = Field(description="Number of items skipped.", examples=[0])


class ErrorDetail(BaseModel):
    loc: str = Field(
        description="Where the problem is (e.g. 'query.limit').", examples=["query.limit"]
    )
    message: str = Field(
        description="What is wrong.", examples=["Input should be less than or equal to 100"]
    )
    type: str = Field(
        description="Machine-readable validation error type.", examples=["less_than_equal"]
    )


class ErrorBody(BaseModel):
    code: str = Field(
        description="Stable machine-readable error code.",
        examples=[
            "NOT_FOUND",
            "VALIDATION_ERROR",
            "UNAUTHORIZED",
            "CONFLICT",
            "INTERNAL_ERROR",
            "BAD_REQUEST",
            "SERVICE_UNAVAILABLE",
        ],
    )
    message: str = Field(description="Human-readable explanation.", examples=["Job 42 not found"])
    request_id: str | None = Field(
        default=None,
        description="Value of the X-Request-ID header; quote it when reporting a problem.",
        examples=["3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f"],
    )
    details: list[ErrorDetail] | None = Field(
        default=None,
        description="Per-field problems (only for VALIDATION_ERROR).",
        examples=[
            [
                {
                    "loc": "query.limit",
                    "message": "Input should be less than or equal to 100",
                    "type": "less_than_equal",
                }
            ]
        ],
    )


class ErrorResponse(BaseModel):
    error: ErrorBody = Field(
        description="Error details.",
        examples=[
            {
                "code": "NOT_FOUND",
                "message": "Job 42 not found",
                "request_id": "3f2b9c1e8a7d4c5b9e1f0a2b3c4d5e6f",
            }
        ],
    )


_DESCRIPTIONS = {
    400: "Bad request",
    401: "Missing or invalid API key",
    404: "Resource not found",
    409: "Conflict with existing data",
    422: "Validation error",
    500: "Unexpected server error",
    503: "Service unavailable",
}


def error_responses(*status_codes: int) -> dict[int | str, dict[str, Any]]:
    """Builds the `responses=` mapping so Swagger documents our error envelope."""
    return {
        code: {"model": ErrorResponse, "description": _DESCRIPTIONS[code]} for code in status_codes
    }
