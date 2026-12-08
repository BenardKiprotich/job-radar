"""Command line entry points: `python -m job_radar.cli ingest [--employer SLUG]`."""

import logging
from datetime import date
from typing import Annotated

import typer

from job_radar.config.database import get_sessionmaker
from job_radar.config.logging import configure_logging
from job_radar.config.settings import get_settings
from job_radar.modules.ingestion import service as ingestion_service
from job_radar.modules.ingestion.models import RunStatus
from job_radar.modules.jobs import service as jobs_service
from job_radar.shared.exceptions import BadRequestError

app = typer.Typer(help="Job Radar maintenance commands.", no_args_is_help=True)


@app.callback()
def main() -> None:
    """Job Radar command line tools."""


@app.command()
def ingest(
    employer: Annotated[
        str | None, typer.Option("--employer", help="Only ingest the employer with this slug.")
    ] = None,
) -> None:
    """Fetch jobs from all active employers (or one) and update the database."""
    settings = get_settings()
    configure_logging(settings)
    session_factory = get_sessionmaker()
    with session_factory() as db:
        run_id = ingestion_service.start_run(db).id
    ingestion_service.execute_run(run_id, employer, session_factory, settings)
    with session_factory() as db:
        run = ingestion_service.get_run_summary(db, run_id)
    typer.echo(
        f"run {run.id}: {run.status.value} - employers {run.employers_attempted} "
        f"(failed {run.employers_failed}), jobs found {run.jobs_found}, "
        f"new {run.jobs_new}, closed {run.jobs_closed}"
    )
    logging.shutdown()
    if run.status is RunStatus.failed:
        raise typer.Exit(code=1)


@app.command()
def purge(
    before: Annotated[
        str, typer.Option("--before", help="Delete jobs closed before this date (YYYY-MM-DD).")
    ],
    confirm: Annotated[
        bool, typer.Option("--confirm", help="Required to actually delete.")
    ] = False,
) -> None:
    """Permanently delete closed jobs (and their sightings) closed before a date."""
    try:
        cutoff = date.fromisoformat(before)
    except ValueError as exc:
        raise typer.BadParameter("expected YYYY-MM-DD", param_hint="--before") from exc
    configure_logging(get_settings())
    with get_sessionmaker()() as db:
        try:
            result = jobs_service.purge_closed_jobs(db, cutoff, confirm=confirm)
        except BadRequestError as exc:
            typer.echo(str(exc), err=True)
            raise typer.Exit(code=2) from exc
    typer.echo(
        f"purged {result.jobs_deleted} closed jobs and {result.sightings_deleted} sightings "
        f"(closed before {result.before})"
    )
    logging.shutdown()


@app.command()
def reclassify() -> None:
    """Recompute the Kenya/other region of every stored job (no scraping)."""
    configure_logging(get_settings())
    with get_sessionmaker()() as db:
        examined, changed = jobs_service.reclassify_regions(db)
    typer.echo(f"examined {examined} jobs, changed {changed}")
    logging.shutdown()


@app.command()
def enrich() -> None:
    """Fill missing salary / employment type of stored jobs from their descriptions."""
    configure_logging(get_settings())
    with get_sessionmaker()() as db:
        examined, salaries, employment = jobs_service.enrich_existing(db)
    typer.echo(
        f"examined {examined} jobs: {salaries} salaries, {employment} employment types filled"
    )
    logging.shutdown()


@app.command("ai-benchmark")
def ai_benchmark(
    models: Annotated[
        list[str],
        typer.Option("--model", help="Chat model to try (repeat). Default: the configured one."),
    ] = [],  # noqa: B006
    employer: Annotated[
        list[str],
        typer.Option("--employer", help="Only adverts of this employer slug (repeat)."),
    ] = [],  # noqa: B006
    limit: Annotated[int, typer.Option("--limit", help="Adverts per model.")] = 3,
) -> None:
    """Reads real adverts with each model and prints what it found and how long it took, so you
    can pick the model, then prints the CV similarity of each requirement to help set the cut-offs.
    Nothing is saved."""
    import time

    from job_radar.modules.ai import evidence, extraction
    from job_radar.modules.ai.provider import AiUnavailableError, OllamaProvider
    from job_radar.shared import preferences as prefs

    settings = get_settings()
    with get_sessionmaker()() as db:
        jobs = [
            j
            for j in jobs_service.list_live_jobs(db)
            if len(j.description_text) > 400 and (not employer or j.employer.slug in employer)
        ][:limit]
        cv = prefs.cv_text(db) or ""
        url, embed_model = prefs.ai_url(db), prefs.ai_embed_model(db)
        chosen = models or [prefs.ai_model(db)]
        for model in chosen:
            provider = OllamaProvider(url, model, embed_model, settings.ai_timeout_seconds)
            typer.echo(f"\n=== {model} ===")
            for job in jobs:
                started = time.perf_counter()
                try:
                    data = extraction.extract(provider, job.title, job.description_text)
                    sims = evidence.match_requirements(
                        db, provider, [r["text"] for r in data["requirements"]], cv, 1.0, 1.0
                    )
                except AiUnavailableError as error:
                    typer.echo(f"{job.title}: FAILED ({error})")
                    continue
                seconds = time.perf_counter() - started
                reqs = data["requirements"]
                typer.echo(
                    f"\n{job.employer.name} - {job.title}: {len(reqs)} requirements, "
                    f"experience {data['experience_years']}, degree {data['degree']!r}, {seconds:.0f}s"
                )
                for req, sim in zip(reqs, sims, strict=True):
                    typer.echo(
                        f"  [{req['kind'][:4]}] {req['text'][:70]:70} "
                        f"skill={req['skill']} years={req['years']} sim={sim['similarity']}"
                    )
        db.rollback()


@app.command("ai-eval")
def ai_eval(
    questions: Annotated[
        str, typer.Option("--questions", help="Question set (JSON).")
    ] = "eval/questions.json",
    pairs: Annotated[
        str, typer.Option("--pairs", help="Your labelled requirement / CV-line pairs (JSON).")
    ] = "eval/pairs.json",
    save: Annotated[bool, typer.Option("--save/--no-save", help="Keep the results.")] = True,
    compare: Annotated[
        str | None, typer.Option("--compare", help="An earlier results file to compare with.")
    ] = None,
    make_sheet: Annotated[
        bool,
        typer.Option(
            "--make-sheet", help="Write a pairs file to label from your analysed jobs, then stop."
        ),
    ] = False,
) -> None:
    """Runs the assistant over a fixed question set with objective checks, then scores the
    embedding model against your labelled pairs. Uses the local model; nothing in the database
    changes except cached embeddings."""
    import json
    from datetime import datetime
    from pathlib import Path

    from job_radar.modules.ai import evalset
    from job_radar.modules.ai import service as ai_service
    from job_radar.shared import preferences as prefs

    settings = get_settings()
    with get_sessionmaker()() as db:
        if not prefs.ai_enabled(db):
            typer.echo("Local AI is switched off (Settings > AI).")
            raise typer.Exit(1)
        if make_sheet:
            target = Path(pairs)
            if target.exists():
                typer.echo(f"{target} already exists; move it away first (labels are yours).")
                raise typer.Exit(1)
            sheet = evalset.make_sheet(db)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(
                json.dumps({"pairs": sheet}, indent=1, ensure_ascii=False), encoding="utf-8"
            )
            typer.echo(f"wrote {len(sheet)} pairs to {target}: fill in each label.")
            return
        provider = ai_service.default_provider(db)
        qfile = Path(questions)
        if qfile.exists():
            spec = evalset.load_json(qfile)["questions"]
            results = evalset.run_questions(db, provider, spec)
            typer.echo(f"\n=== assistant ({provider.chat_model}) ===")
            for r in results:
                typer.echo(f"{'PASS' if r.passed else 'FAIL'}  {r.seconds:>6.1f}s  {r.id}")
                for failure in r.failures:
                    typer.echo(f"        - {failure}")
            passed = sum(r.passed for r in results)
            typer.echo(f"{passed}/{len(results)} passed")
            if save:
                out = Path("eval/results") / f"{datetime.now():%Y%m%d-%H%M%S}.json"
                out.parent.mkdir(parents=True, exist_ok=True)
                out.write_text(evalset.to_json(results), encoding="utf-8")
                typer.echo(f"saved {out}")
            if compare:
                before = {r["id"]: r for r in json.loads(Path(compare).read_text(encoding="utf-8"))}
                for r in results:
                    old = before.get(r.id)
                    if old and old["passed"] != r.passed:
                        typer.echo(f"changed: {r.id} {'now passes' if r.passed else 'now FAILS'}")
        else:
            typer.echo(f"No question set at {qfile}.")
        pfile = Path(pairs)
        if pfile.exists():
            score = evalset.score_pairs(
                db,
                provider,
                evalset.load_json(pfile)["pairs"],
                settings.ai_direct_similarity,
                settings.ai_transferable_similarity,
            )
            typer.echo(f"\n=== embeddings ({provider.embed_model}) vs your labels ===")
            typer.echo(
                f"agreement {score.agreement}/{score.total} at "
                f"{settings.ai_direct_similarity}/{settings.ai_transferable_similarity}; "
                f"false direct {score.false_direct}"
            )
            for label, row in score.matrix.items():
                typer.echo(f"  labelled {label:<13} -> {row}")
            if score.best:
                typer.echo(
                    f"best cut-offs on these pairs: {score.best[0]}/{score.best[1]} "
                    f"(false direct {score.best[2]}, agreement {score.best[3]}); fitted on the "
                    "same pairs, so treat as a hint"
                )
            for line in score.mistakes[:15]:
                typer.echo(f"  {line}")
        else:
            typer.echo(f"No labelled pairs at {pfile} (see eval/README.md).")


if __name__ == "__main__":
    app()
