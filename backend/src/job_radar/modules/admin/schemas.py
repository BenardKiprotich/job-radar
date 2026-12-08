from typing import Literal

from pydantic import BaseModel, Field


class DeleteJobsResult(BaseModel):
    dry_run: bool = Field(
        description="True when nothing was deleted (preview only).", examples=[True]
    )
    jobs_matched: int = Field(description="Jobs that match the filters.", examples=[134])
    jobs_deleted: int = Field(description="Jobs actually deleted (0 on a dry run).", examples=[0])
    sightings_deleted: int = Field(
        description="Per-run sightings removed with the jobs (cascade); would-be count on a dry run.",
        examples=[512],
    )
    decisions_deleted: int = Field(
        description="Saved / applied / ruled-out marks removed with the jobs; would-be count on a dry run.",
        examples=[0],
    )


WipeScope = Literal["jobs", "history", "all"]


class WipeResult(BaseModel):
    dry_run: bool = Field(
        description="True when nothing was deleted (preview only).", examples=[True]
    )
    scope: WipeScope = Field(description="What was (or would be) deleted.", examples=["history"])
    jobs: int = Field(description="Jobs removed.", examples=[134])
    sightings: int = Field(description="Job sightings removed.", examples=[512])
    ingestion_runs: int = Field(description="Ingestion runs removed.", examples=[30])
    ingestion_run_employers: int = Field(
        description="Per-employer rows of those runs removed.", examples=[210]
    )
    decisions: int = Field(description="Saved / applied / ruled-out marks removed.", examples=[3])
    employers: int = Field(description="Employers removed.", examples=[0])
