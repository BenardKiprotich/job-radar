from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from job_radar.modules.ai.facts import Facts
from job_radar.shared.schemas import ApiModel

RequirementKind = Literal["mandatory", "desirable"]
RequirementCategory = Literal["experience", "education", "certification", "skill", "other"]
EligibilityStatus = Literal["met", "partly_met", "not_met", "unverified"]


class Evidence(ApiModel):
    label: Literal["direct", "transferable", "missing"] = Field(
        description="direct = a CV line says nearly the same; transferable = a related CV line; "
        "missing = nothing close. A guide, not proof: read the line.",
        examples=["direct"],
    )
    similarity: float = Field(
        description="Cosine similarity of the requirement and the closest CV line (0-1).",
        examples=[0.74],
    )
    cv_line: str | None = Field(
        description="The closest line of your CV; null when the CV is empty.",
        examples=["Built payment integrations with M-Pesa Daraja API in Java"],
    )


class RequirementResult(ApiModel):
    text: str = Field(
        description="The requirement as the advert states it.",
        examples=["At least 3 years of Java experience"],
    )
    kind: RequirementKind = Field(
        description="mandatory = the advert requires it; desirable = preferred / an advantage.",
        examples=["mandatory"],
    )
    category: RequirementCategory = Field(
        description="What sort of requirement.", examples=["skill"]
    )
    skill: str | None = Field(
        description="The single technology or tool it is about, when there is one.",
        examples=["Java"],
    )
    years: int | None = Field(description="Years the advert asks for, when stated.", examples=[3])
    status: EligibilityStatus = Field(
        description="Decided by code from My facts, not by the model.", examples=["met"]
    )
    detail: str = Field(
        description="One line explaining the status.",
        examples=["3 years 4 months of Java; asks for 3 years."],
    )
    months: int | None = Field(
        description="Months of matching experience in My facts, when measured.", examples=[40]
    )
    evidence: Evidence | None = Field(
        description="Closest CV line; null when embeddings were not available.",
        examples=[
            {"label": "direct", "similarity": 0.74, "cv_line": "Built M-Pesa integrations in Java"}
        ],
    )


class StatusCounts(ApiModel):
    met: int = Field(description="Requirements met.", examples=[3])
    partly_met: int = Field(description="Requirements partly met.", examples=[1])
    not_met: int = Field(description="Requirements not met.", examples=[1])
    unverified: int = Field(description="Requirements that could not be checked.", examples=[2])


class EligibilitySummary(ApiModel):
    mandatory: StatusCounts = Field(
        description="Counts for mandatory requirements.",
        examples=[{"met": 3, "partly_met": 1, "not_met": 1, "unverified": 2}],
    )
    desirable: StatusCounts = Field(
        description="Counts for desirable requirements.",
        examples=[{"met": 3, "partly_met": 1, "not_met": 1, "unverified": 2}],
    )


class JobAiAnalysis(ApiModel):
    job_id: int = Field(description="Job id.", examples=[101])
    state: Literal["ready", "stale", "missing", "failed"] = Field(
        description="ready = up to date; stale = the advert, CV or a model changed since; "
        "missing = not analysed yet; failed = the last attempt failed.",
        examples=["ready"],
    )
    analysed_at: datetime | None = Field(
        description="When it was read by the model.", examples=["2026-11-05T09:00:00Z"]
    )
    chat_model: str | None = Field(
        description="Model that read the advert.", examples=["gemma3:4b"]
    )
    embed_model: str | None = Field(
        description="Model that compared it with the CV.", examples=["embeddinggemma"]
    )
    error: str | None = Field(
        description="Why the last attempt failed.", examples=["Ollama is not reachable"]
    )
    experience_years: int | None = Field(
        description="Overall years of experience the advert asks for.", examples=[3]
    )
    degree: str | None = Field(
        description="Qualification the advert asks for.", examples=["Bachelor's degree in IT"]
    )
    requirements: list[RequirementResult] = Field(
        description="Requirements, mandatory first, with eligibility and evidence."
    )
    summary: EligibilitySummary = Field(
        description="How many of each kind are met.",
        examples=[
            {
                "mandatory": {"met": 3, "partly_met": 1, "not_met": 1, "unverified": 2},
                "desirable": {"met": 3, "partly_met": 1, "not_met": 1, "unverified": 2},
            }
        ],
    )
    facts_filled: bool = Field(
        description="False while My facts is empty, so experience cannot be checked.",
        examples=[True],
    )


class AiStatus(ApiModel):
    enabled: bool = Field(description="Whether local AI is switched on.", examples=[True])
    reachable: bool = Field(description="Whether Ollama answered.", examples=[True])
    ollama_url: str = Field(description="Address of Ollama.", examples=["http://localhost:11434"])
    chat_model: str = Field(
        description="Model that reads adverts and chats.", examples=["gemma3:4b"]
    )
    embed_model: str = Field(description="Model that compares text.", examples=["embeddinggemma"])
    chat_model_ready: bool = Field(description="The chat model is installed.", examples=[True])
    embed_model_ready: bool = Field(
        description="The embedding model is installed.", examples=[True]
    )
    installed: list[str] = Field(description="Models installed in Ollama.")
    message: str | None = Field(
        description="What to do when something is missing.", examples=[None]
    )
    analysed: int = Field(description="Jobs analysed so far.", examples=[12])


class AiSettingsOut(ApiModel):
    enabled: bool = Field(description="Local AI on or off.", examples=[True])
    ollama_url: str = Field(description="Address of Ollama.", examples=["http://localhost:11434"])
    chat_model: str = Field(description="Reading / chat model.", examples=["gemma3:4b"])
    embed_model: str = Field(description="Embedding model.", examples=["embeddinggemma"])


class AiSettingsUpdate(BaseModel):
    enabled: bool | None = Field(default=None, description="Local AI on or off.", examples=[True])
    ollama_url: str | None = Field(
        default=None, description="Address of Ollama.", examples=["http://localhost:11434"]
    )
    chat_model: str | None = Field(
        default=None, description="Reading / chat model.", examples=["gemma3:4b"]
    )
    embed_model: str | None = Field(
        default=None, description="Embedding model.", examples=["embeddinggemma"]
    )


class FactsOut(ApiModel):
    facts: Facts | None = Field(
        description="What you saved; null until then.",
        examples=[{"degree": "BSc IT", "certifications": [], "jobs": []}],
    )


class BulkStatus(ApiModel):
    running: bool = Field(description="A bulk analysis is in progress.", examples=[True])
    total: int = Field(description="Jobs to analyse in this batch.", examples=[40])
    done: int = Field(description="Jobs finished (including failures).", examples=[12])
    failed: int = Field(description="Jobs that failed.", examples=[0])


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"] = Field(description="Who wrote it.", examples=["user"])
    content: str = Field(
        max_length=6000,
        description="The text.",
        examples=["Which of my saved jobs close this week?"],
    )


class ChatRequest(BaseModel):
    messages: list[ChatMessage] = Field(
        min_length=1,
        max_length=40,
        description="The conversation so far; the last one must be the user's question.",
    )
    job_id: int | None = Field(
        default=None,
        description="Job the question is about (adds its advert and analysis); null = general.",
        examples=[101],
    )
