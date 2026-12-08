"""Application help for one job: a CV ordered for it, a cover letter, interview questions."""

from datetime import date
from typing import Any

from sqlalchemy.orm import Session

from job_radar.config.settings import get_settings
from job_radar.modules.ai import evidence
from job_radar.modules.ai import facts as facts_module
from job_radar.modules.ai import service as ai_service
from job_radar.modules.ai.models import JobAnalysis
from job_radar.modules.ai.provider import AiProvider, AiUnavailableError
from job_radar.modules.apply import letter, pdf, tailor
from job_radar.modules.apply.cvdoc import CvDoc, CvFormatError, parse
from job_radar.modules.apply.models import InterviewPrep
from job_radar.modules.apply.schemas import (
    Gap,
    InterviewPrepOut,
    InterviewQuestion,
)
from job_radar.modules.jobs import service as jobs_service
from job_radar.modules.jobs.models import Job
from job_radar.shared import preferences as prefs
from job_radar.shared.exceptions import BadRequestError
from job_radar.shared.utils import sha256_hex, utcnow

MAX_QUESTIONS = 8


def _doc(db: Session) -> tuple[CvDoc, str]:
    cv = prefs.cv_text(db)
    if not cv:
        raise BadRequestError("Save your CV in Settings first.")
    try:
        return parse(cv), cv
    except CvFormatError as error:
        raise BadRequestError(str(error)) from error


def _requirements(db: Session, job: Job) -> list[str]:
    """The mandatory requirements of the job when it has been analysed, else nothing."""
    row = db.get(JobAnalysis, job.id)
    items = (row.extracted or {}).get("requirements", []) if row and row.status == "ok" else []
    return [str(r["text"]) for r in items if r.get("kind") == "mandatory"]


def _file_stem(name: str, employer: str) -> str:
    keep = "".join(c if c.isalnum() else "_" for c in f"{name}_{employer}")
    return "_".join(part for part in keep.split("_") if part)[:80]


def _model_or_none(db: Session, provider: AiProvider) -> AiProvider | None:
    return provider if prefs.ai_enabled(db) else None


def cv_pdf(
    db: Session, provider: AiProvider, job_id: int, headline: str | None
) -> tuple[bytes, str, str]:
    """(PDF bytes, file name, how relevance was judged). Your CV, reordered for this job."""
    job = jobs_service.get_job_entity(db, job_id)
    doc, _ = _doc(db)
    query = tailor.job_query(job.title, _requirements(db, job), job.description_text)
    tailored, method, _ = tailor.tailor(db, _model_or_none(db, provider), doc, query)
    name = f"{_file_stem(doc.name, job.employer_name)}_CV.pdf"
    return pdf.render_cv(tailored, headline.strip() if headline else None), name, method


def letter_pdf(
    db: Session, provider: AiProvider, job_id: int, *, use_model: bool
) -> tuple[bytes, str, str, list[str]]:
    """(PDF bytes, file name, 'model' or 'template', reasons a model draft was not used)."""
    job = jobs_service.get_job_entity(db, job_id)
    doc, cv_text = _doc(db)
    reqs = _requirements(db, job)
    query = tailor.job_query(job.title, reqs, job.description_text)
    model = _model_or_none(db, provider)
    _, _, top = tailor.tailor(db, model, doc, query)
    source, notes = "template", []
    paragraphs: list[str] | None = None
    if use_model and model is not None:
        summary = facts_module.experience_summary(cv_text, date.today())
        draft = letter.draft(model, doc, job.employer_name, job.title, reqs, top, summary)
        if draft is None:
            notes.append("the model returned nothing usable")
        else:
            problems = letter.violations(
                " ".join(draft), cv_text, job.title, job.employer_name, doc.name
            )
            if problems:
                notes.append(
                    "the draft contained things your CV does not: " + ", ".join(problems[:6])
                )
            else:
                paragraphs, source = draft, "model"
    elif use_model:
        notes.append("local AI is switched off")
    if paragraphs is None:
        paragraphs = letter.template(doc, job.employer_name, job.title, top)
    data = pdf.render_letter(doc, f"{utcnow():%d %B %Y}", job.employer_name, job.title, paragraphs)
    return data, f"{_file_stem(doc.name, job.employer_name)}_cover_letter.pdf", source, notes


# ---- interview preparation ------------------------------------------------------------------

PREP_SYSTEM = (
    "You prepare a job candidate for an interview. From the job advert only, write the questions "
    "an interviewer is likely to ask. Write 6 to 8 questions: mostly about the advert's mandatory "
    "requirements, one or two behavioural, and one about the hardest requirement. For each give the question and, in one "
    "short line, what the interviewer is checking. Do not answer the questions. Do not invent "
    "requirements that are not in the advert."
)
PREP_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "questions": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"question": {"type": "string"}, "checks": {"type": "string"}},
                "required": ["question", "checks"],
            },
        }
    },
    "required": ["questions"],
}


def _prep_view(job_id: int, state: str, row: InterviewPrep | None) -> InterviewPrepOut:
    payload = (row.payload if row and row.payload else {}) or {}
    return InterviewPrepOut(
        job_id=job_id,
        state=state,
        created_at=row.created_at if row else None,
        chat_model=row.chat_model if row else None,
        error=row.error if row else None,
        questions=[InterviewQuestion.model_validate(q) for q in payload.get("questions", [])],
        gaps=[Gap.model_validate(g) for g in payload.get("gaps", [])],
        analysed=bool(payload.get("analysed")),
    )


def _is_current(row: InterviewPrep, job: Job, provider: AiProvider, cv_hash: str | None) -> bool:
    return (
        row.content_hash == job.content_hash
        and row.cv_hash == cv_hash
        and row.chat_model == provider.chat_model
    )


def get_interview_prep(db: Session, provider: AiProvider, job_id: int) -> InterviewPrepOut:
    job = jobs_service.get_job_entity(db, job_id)
    row = db.get(InterviewPrep, job_id)
    if row is None:
        return _prep_view(job_id, "missing", None)
    cv = prefs.cv_text(db)
    if row.status == "failed":
        return _prep_view(job_id, "failed", row)
    current = _is_current(row, job, provider, sha256_hex(cv) if cv else None)
    return _prep_view(job_id, "ready" if current else "stale", row)


def _clean_questions(data: dict[str, Any]) -> list[dict[str, Any]]:
    seen: set[str] = set()
    out: list[dict[str, Any]] = []
    for item in data.get("questions", []):
        question = str(item.get("question", "")).strip()
        if len(question) < 15 or question.lower() in seen:
            continue
        seen.add(question.lower())
        out.append({"question": question, "checks": str(item.get("checks", "")).strip()})
    return out[:MAX_QUESTIONS]


def interview_prep(
    db: Session, provider: AiProvider, job_id: int, *, force: bool
) -> InterviewPrepOut:
    """Questions from the local model; the evidence beside each is your closest CV line, found by
    code. Gaps (requirements nothing backs) are worked out by code too."""
    ai_service.require_enabled(db)
    job = jobs_service.get_job_entity(db, job_id)
    cv = prefs.cv_text(db)
    if not cv:
        raise BadRequestError("Save your CV in Settings first.")
    cv_hash = sha256_hex(cv)
    row = db.get(InterviewPrep, job_id)
    if row and not force and row.status == "ok" and _is_current(row, job, provider, cv_hash):
        return _prep_view(job_id, "ready", row)
    if row is None:
        row = InterviewPrep(
            job_id=job_id,
            content_hash=job.content_hash,
            chat_model=provider.chat_model,
            status="failed",
        )
        db.add(row)
    view = ai_service.to_view(db, job, provider)
    mandatory = [r.text for r in view.requirements if r.kind == "mandatory"]
    prompt = (
        f"JOB: {job.title} at {job.employer_name}\n"
        + (
            "MANDATORY REQUIREMENTS:\n" + "\n".join(f"- {t}" for t in mandatory) + "\n\n"
            if mandatory
            else ""
        )
        + f"ADVERT:\n{job.description_text[:3000]}"
    )
    try:
        questions = _clean_questions(provider.generate_json(PREP_SYSTEM, prompt, PREP_SCHEMA))
        if not questions:
            raise AiUnavailableError("The model returned no usable questions.")
        settings = get_settings()
        matches = evidence.match_requirements(
            db, provider, [q["question"] for q in questions], cv,
            settings.ai_direct_similarity, settings.ai_transferable_similarity,
        )  # fmt: skip
        for question, match in zip(questions, matches, strict=True):
            close = match["label"] != "missing"
            question["evidence"] = (
                {
                    "cv_line": match["cv_line"],
                    "similarity": match["similarity"],
                    "label": match["label"],
                }
                if close and match["cv_line"]
                else None
            )
        gaps = [
            {"requirement": r.text, "kind": r.kind, "status": r.status}
            for r in view.requirements
            if r.status in {"not_met", "unverified"}
            and (r.evidence is None or r.evidence.label == "missing")
        ]
        row.payload = {
            "questions": questions,
            "gaps": gaps,
            "analysed": view.state in {"ready", "stale"},
        }
        row.status, row.error = "ok", None
    except AiUnavailableError as error:
        row.status, row.error = "failed", str(error)
    row.content_hash, row.cv_hash, row.chat_model = job.content_hash, cv_hash, provider.chat_model
    row.created_at = utcnow()
    db.commit()
    return _prep_view(job_id, "ready" if row.status == "ok" else "failed", row)
