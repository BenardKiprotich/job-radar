from collections.abc import Iterator
from typing import Annotated, Any

from fastapi import APIRouter, BackgroundTasks, Depends, Path, Query
from fastapi.responses import PlainTextResponse, StreamingResponse
from sqlalchemy.orm import Session, sessionmaker

from job_radar.config.database import get_db, get_sessionmaker
from job_radar.modules.ai import service
from job_radar.modules.ai.facts import Facts
from job_radar.modules.ai.provider import AiProvider, AiUnavailableError
from job_radar.modules.ai.schemas import (
    AiSettingsOut,
    AiSettingsUpdate,
    AiStatus,
    BulkStatus,
    ChatRequest,
    FactsOut,
    JobAiAnalysis,
)
from job_radar.shared.auth import require_api_key
from job_radar.shared.exceptions import ServiceUnavailableError
from job_radar.shared.schemas import error_responses

router = APIRouter(prefix="/ai", tags=["AI"])

DbSession = Annotated[Session, Depends(get_db)]


def get_provider(db: DbSession) -> AiProvider:
    """Dependency: tests replace it with a fake provider."""
    return service.default_provider(db)


Provider = Annotated[AiProvider, Depends(get_provider)]


def _json_errors(*codes: int) -> dict[int | str, dict[str, Any]]:
    """The error envelope for a route whose success media type is text/plain."""
    ref = {"application/json": {"schema": {"$ref": "#/components/schemas/ErrorResponse"}}}
    return {
        code: {"description": body["description"], "content": ref}
        for code, body in error_responses(*codes).items()
    }


@router.get(
    "/status",
    operation_id="get_ai_status",
    summary="Local AI status",
    description="Whether local AI is on, whether Ollama answers, and whether the two models are "
    "installed (with the command to install a missing one).",
    response_model=AiStatus,
    responses=error_responses(500),
)
def get_status(db: DbSession, provider: Provider) -> AiStatus:
    return service.status(db, provider)


@router.get(
    "/settings",
    operation_id="get_ai_settings",
    summary="Read local AI settings",
    description="On/off, the Ollama address and the two model names.",
    response_model=AiSettingsOut,
    responses=error_responses(500),
)
def get_ai_settings(db: DbSession) -> AiSettingsOut:
    return service.get_settings_out(db)


@router.put(
    "/settings",
    operation_id="update_ai_settings",
    summary="Change local AI settings",
    description="Partial update. Changing a model makes existing analyses stale (they are redone "
    "on demand). Requires X-API-Key when auth is enabled.",
    response_model=AiSettingsOut,
    dependencies=[Depends(require_api_key)],
    responses=error_responses(401, 422, 500),
)
def update_ai_settings(body: AiSettingsUpdate, db: DbSession) -> AiSettingsOut:
    return service.update_settings(db, body)


@router.get(
    "/facts",
    operation_id="get_ai_facts",
    summary="Read My facts",
    description="Your confirmed degree, certifications and jobs (with dates and the technologies "
    "you really used). Eligibility counts experience only from these.",
    response_model=FactsOut,
    responses=error_responses(500),
)
def get_facts(db: DbSession) -> FactsOut:
    return FactsOut(facts=service.get_facts(db))


@router.put(
    "/facts",
    operation_id="save_ai_facts",
    summary="Save My facts",
    description="Replaces My facts. Overlapping jobs are merged when months are counted. "
    "Requires X-API-Key when auth is enabled.",
    response_model=FactsOut,
    dependencies=[Depends(require_api_key)],
    responses=error_responses(401, 422, 500),
)
def save_facts(body: Facts, db: DbSession) -> FactsOut:
    return FactsOut(facts=service.save_facts(db, body))


@router.post(
    "/facts/draft",
    operation_id="draft_ai_facts",
    summary="Draft My facts from the CV",
    description="Asks the local model to read your saved CV and propose My facts. Nothing is "
    "saved: check the draft, correct the technologies and dates, then save it. Can take a minute.",
    response_model=FactsOut,
    responses=error_responses(400, 503, 500),
)
def draft_facts(db: DbSession, provider: Provider) -> FactsOut:
    service.require_enabled(db)
    return FactsOut(facts=service.draft_facts(db, provider))


@router.get(
    "/jobs/{job_id}",
    operation_id="get_job_ai_analysis",
    summary="A job's requirements and eligibility",
    description="What the local model read from the advert (mandatory and desirable requirements) "
    "with eligibility decided from My facts and the closest CV line as evidence. Never calls "
    "the model: state is 'missing' until the job has been analysed.",
    response_model=JobAiAnalysis,
    responses=error_responses(404, 422, 500),
)
def get_job_analysis(
    db: DbSession,
    provider: Provider,
    job_id: Annotated[int, Path(description="Job id.", examples=[101])],
) -> JobAiAnalysis:
    from job_radar.modules.jobs import service as jobs_service

    return service.to_view(db, jobs_service.get_job_entity(db, job_id), provider)


@router.post(
    "/jobs/{job_id}/analyse",
    operation_id="analyse_job_with_ai",
    summary="Analyse (or re-analyse) one job",
    description="Reads the advert with the local model and compares it with your CV. Without "
    "`force` nothing is redone when the advert, the CV and the models are unchanged. Can take "
    "up to a minute on a laptop. A model failure is returned as state 'failed', not an error. "
    "Requires X-API-Key when auth is enabled.",
    response_model=JobAiAnalysis,
    dependencies=[Depends(require_api_key)],
    responses=error_responses(400, 401, 404, 422, 500),
)
def analyse_job(
    db: DbSession,
    provider: Provider,
    job_id: Annotated[int, Path(description="Job id.", examples=[101])],
    force: Annotated[
        bool, Query(description="Redo it even when nothing changed.", examples=[False])
    ] = False,
) -> JobAiAnalysis:
    return service.analyse_and_view(db, provider, job_id, force=force)


@router.post(
    "/analyse-all",
    operation_id="analyse_all_jobs_with_ai",
    summary="Analyse all role-related jobs",
    description="Starts a background analysis of every live job whose title matches your role "
    "keywords and that is missing or out of date (all of them with `force`). Poll "
    "`/ai/analyse-all/status`. Requires X-API-Key when auth is enabled.",
    response_model=BulkStatus,
    dependencies=[Depends(require_api_key)],
    responses=error_responses(400, 401, 422, 500),
)
def analyse_all(
    db: DbSession,
    provider: Provider,
    background: BackgroundTasks,
    session_factory: Annotated["sessionmaker[Session]", Depends(get_sessionmaker)],
    force: Annotated[
        bool, Query(description="Redo jobs that are already up to date.", examples=[False])
    ] = False,
) -> BulkStatus:
    ids = service.start_bulk(db, provider, force=force)
    if ids:
        background.add_task(
            service.run_bulk, ids, session_factory, force=force, factory=lambda _db: provider
        )
    return service.bulk_status()


@router.get(
    "/analyse-all/status",
    operation_id="get_ai_bulk_status",
    summary="Progress of the bulk analysis",
    description="How many jobs of the current batch are done.",
    response_model=BulkStatus,
    responses=error_responses(500),
)
def bulk_status() -> BulkStatus:
    return service.bulk_status()


@router.post(
    "/analyse-all/stop",
    operation_id="stop_ai_bulk_analysis",
    summary="Stop the bulk analysis",
    description="Stops after the job being read right now. Chat questions also pause the batch "
    "between jobs, because the model can only do one thing at a time. Requires X-API-Key when "
    "auth is enabled.",
    response_model=BulkStatus,
    dependencies=[Depends(require_api_key)],
    responses=error_responses(401, 500),
)
def stop_bulk() -> BulkStatus:
    return service.stop_bulk()


@router.post(
    "/chat",
    operation_id="ai_chat",
    summary="Ask the assistant",
    description="Streams the local model's answer as plain text. It is given your CV, My facts, "
    "the best-fitting live jobs and any job whose title matches your question, plus the full "
    "advert and analysis when `job_id` is set. It answers from that data only.",
    response_class=PlainTextResponse,
    dependencies=[Depends(require_api_key)],
    responses={
        200: {"content": {"text/plain": {"schema": {"type": "string"}}}},
        **_json_errors(400, 401, 404, 422, 503, 500),
    },
)
def chat(body: ChatRequest, db: DbSession, provider: Provider) -> StreamingResponse:
    stream = service.chat(db, provider, body.messages, body.job_id)
    try:
        first = next(stream, "")  # fail with a proper status before any text is sent
    except AiUnavailableError as error:
        raise ServiceUnavailableError(str(error)) from error

    def pieces() -> Iterator[str]:
        yield first
        try:
            yield from stream
        except AiUnavailableError as error:
            yield f"\n\n[The local model stopped: {error}]"

    return StreamingResponse(pieces(), media_type="text/plain; charset=utf-8")
