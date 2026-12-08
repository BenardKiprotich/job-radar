from datetime import datetime
from typing import Literal

from pydantic import Field

from job_radar.shared.schemas import ApiModel


class QuestionEvidence(ApiModel):
    cv_line: str = Field(
        description="The line of your CV closest in meaning to the question, copied verbatim.",
        examples=[
            "Built a reconciliation engine that matches core-banking records with payment data."
        ],
    )
    similarity: float = Field(
        description="Closeness of that line to the question (0-1).", examples=[0.52]
    )
    label: Literal["direct", "transferable", "missing"] = Field(
        description="How close: this ranks CV lines, it does not prove a skill.",
        examples=["transferable"],
    )


class InterviewQuestion(ApiModel):
    question: str = Field(
        description="A question the advert suggests you will be asked.",
        examples=["How have you made a production automation retry-safe?"],
    )
    checks: str = Field(
        description="What the interviewer is probably checking.",
        examples=["Practical knowledge of idempotency and failure handling."],
    )
    evidence: QuestionEvidence | None = Field(
        description="Your closest CV line, or null when nothing in your CV comes close: prepare "
        "an honest answer instead of stretching.",
        examples=[None],
    )


class Gap(ApiModel):
    requirement: str = Field(
        description="A requirement of the advert that My facts and your CV do not back.",
        examples=["Experience in Kubernetes/Linux and VMware."],
    )
    kind: Literal["mandatory", "desirable"] = Field(
        description="How the advert marks it.", examples=["mandatory"]
    )
    status: str = Field(
        description="Eligibility from My facts (not_met or unverified).", examples=["not_met"]
    )


class InterviewPrepOut(ApiModel):
    job_id: int = Field(description="Job id.", examples=[3437])
    state: Literal["missing", "ready", "stale", "failed"] = Field(
        description="missing = never made; stale = the job, your CV or the model changed since; "
        "failed = the last attempt failed (see error).",
        examples=["ready"],
    )
    created_at: datetime | None = Field(
        description="When it was made (UTC).", examples=["2026-11-07T18:00:00Z"]
    )
    chat_model: str | None = Field(
        description="Model that wrote the questions.", examples=["gemma3:4b"]
    )
    error: str | None = Field(description="Why the last attempt failed.", examples=[None])
    questions: list[InterviewQuestion] = Field(
        description="Questions written by the local model from the advert. Only the questions "
        "come from the model: the evidence beside each is copied from your CV by code."
    )
    gaps: list[Gap] = Field(
        description="Requirements neither your facts nor your CV back, worked out by code. "
        "Empty when the job has not been analysed."
    )
    analysed: bool = Field(
        description="True when the job has been analysed (gaps need that).", examples=[True]
    )
