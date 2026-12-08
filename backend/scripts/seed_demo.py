"""Loads made-up sample data so you can explore every page before running a real scan.

    uv run python scripts/seed_demo.py           # add the sample employers, jobs, runs and tracker
    uv run python scripts/seed_demo.py --clear   # remove them again (only the demo-* employers)

Everything here is fictional: the employers do not exist and the job links point nowhere. The
demo employers are created INACTIVE so a scan never tries to fetch them. Your own employers and
decisions are never touched.
"""

import sys
from datetime import date, datetime, timedelta
from typing import Any

from sqlalchemy import delete, select

from job_radar.config.database import get_sessionmaker
from job_radar.modules.employers.models import AtsType, Employer
from job_radar.modules.hunt import service as hunt_service
from job_radar.modules.hunt.schemas import DecisionIn
from job_radar.modules.ingestion.models import (
    EmployerRunStatus,
    IngestionRun,
    IngestionRunEmployer,
    RunStatus,
)
from job_radar.modules.jobs.models import Job, JobStatus
from job_radar.shared.utils import normalize_text, sha256_hex, utcnow

EMPLOYERS: list[tuple[str, str, str]] = [
    ("demo-acme-bank", "Acme Bank Kenya", "Kenya"),
    ("demo-savanna-telecom", "Savanna Telecom", "Kenya"),
    ("demo-baobab-insurance", "Baobab Insurance", "Kenya"),
    ("demo-kili-software", "Kilimanjaro Software", "Kenya"),
    ("demo-lakeside-logistics", "Lakeside Logistics", "Kenya"),
    ("demo-mara-payments", "Mara Payments", "Kenya"),
    ("demo-nile-analytics", "Nile Analytics", "Remote"),
    ("demo-northwind-cloud", "Northwind Cloud", "United States"),
]

# slug, title, location, days since first seen, days until closing (None = no date), description
JOBS: list[tuple[str, str, str, int, int | None, str]] = [
    (
        "demo-acme-bank",
        "Senior Java Backend Engineer",
        "Nairobi, Kenya",
        2,
        12,
        "Build and run payment services in Java 17 and Spring Boot. You will design REST APIs, "
        "work with PostgreSQL and Kafka, ship with Docker and write JUnit tests. 5+ years of "
        "backend experience required. Bachelor's degree in Computer Science. Permanent.",
    ),
    (
        "demo-acme-bank",
        "Integration Engineer",
        "Nairobi, Kenya",
        9,
        6,
        "Connect core banking with mobile money and card switches using REST, webhooks and "
        "Apache Kafka. Experience with Java or Python and Linux required. 3+ years. Permanent.",
    ),
    (
        "demo-acme-bank",
        "Branch Operations Officer",
        "Mombasa, Kenya",
        20,
        3,
        "Teller operations, account opening and customer service in a branch. Diploma required.",
    ),
    (
        "demo-savanna-telecom",
        "Platform Automation Engineer",
        "Nairobi, Kenya",
        1,
        20,
        "Automate network operations with Python, Ansible and Linux. Build Grafana dashboards and "
        "Prometheus alerts. Docker and Kubernetes are an added advantage. 3+ years. Permanent.",
    ),
    (
        "demo-savanna-telecom",
        "Mobile App Developer (Flutter)",
        "Nairobi, Kenya",
        5,
        15,
        "Build our customer app in Flutter. Native Android or iOS experience is an advantage. "
        "3+ years of mobile development.",
    ),
    (
        "demo-savanna-telecom",
        "Data Engineer",
        "Nairobi, Kenya",
        12,
        None,
        "Design batch and streaming pipelines with Python, SQL, Kafka and PostgreSQL. "
        "Experience with Docker and cloud platforms. 4+ years.",
    ),
    (
        "demo-baobab-insurance",
        "Software Developer, Claims",
        "Nairobi, Kenya",
        3,
        9,
        "Develop the claims system in Java and Spring Boot with PostgreSQL and React. "
        "Work with business analysts in an Agile team. 2+ years. Permanent.",
    ),
    (
        "demo-baobab-insurance",
        "DevOps Engineer",
        "Nairobi, Kenya",
        7,
        18,
        "Own CI/CD with GitHub Actions, Docker, Linux and Kubernetes. Monitor with Prometheus "
        "and Grafana. 3+ years. Cloud certification is an added advantage.",
    ),
    (
        "demo-baobab-insurance",
        "Business Analyst",
        "Nairobi, Kenya",
        15,
        2,
        "Gather requirements and write specifications for insurance products. Degree required.",
    ),
    (
        "demo-kili-software",
        "Full Stack Engineer (React and Java)",
        "Nairobi, Kenya",
        0,
        25,
        "Own features end to end: React with TypeScript on the front, Java and Spring Boot on the "
        "back, PostgreSQL underneath. Docker and Git. 3+ years. Permanent.",
    ),
    (
        "demo-kili-software",
        "QA Automation Engineer",
        "Nairobi, Kenya",
        4,
        14,
        "Write automated tests with Selenium, Python and JUnit. REST API testing. 2+ years.",
    ),
    (
        "demo-kili-software",
        "Principal Software Architect",
        "Nairobi, Kenya",
        11,
        10,
        "Lead architecture for our platform. 10+ years of experience, 5+ years leading teams, "
        "Java, Spring Boot, microservices, PostgreSQL, Kafka and cloud design.",
    ),
    (
        "demo-lakeside-logistics",
        "Python Backend Developer",
        "Kisumu, Kenya",
        6,
        11,
        "Build fleet-tracking APIs with Python, FastAPI and PostgreSQL. Docker and Linux. 2+ years. "
        "Permanent.",
    ),
    (
        "demo-lakeside-logistics",
        "Warehouse Systems Analyst",
        "Kisumu, Kenya",
        18,
        4,
        "Support warehouse management software, SQL reporting and user training. 2+ years.",
    ),
    (
        "demo-mara-payments",
        "Backend Engineer, Payments",
        "Nairobi, Kenya",
        1,
        16,
        "Java, Spring Boot and PostgreSQL. Design idempotent payment APIs, retries and webhooks. "
        "Redis and Kafka experience helps. 3+ years. Permanent.",
    ),
    (
        "demo-mara-payments",
        "Site Reliability Engineer",
        "Nairobi, Kenya",
        8,
        13,
        "Define SLIs and SLOs, build observability with Prometheus and Grafana, automate with "
        "Python and Bash, run Kubernetes on Linux. 4+ years.",
    ),
    (
        "demo-mara-payments",
        "Contract Frontend Developer",
        "Nairobi, Kenya",
        10,
        8,
        "Six-month contract. React and TypeScript, CSS. Frontend only.",
    ),
    (
        "demo-nile-analytics",
        "Data Analyst (Remote)",
        "Remote",
        4,
        21,
        "SQL, Python and dashboards. Fully remote, contract. 2+ years.",
    ),
    (
        "demo-nile-analytics",
        "Backend Engineer (Remote, Africa)",
        "Remote",
        13,
        17,
        "Python and PostgreSQL services for analytics customers. Fully remote. 3+ years.",
    ),
    (
        "demo-northwind-cloud",
        "Senior Software Engineer",
        "Seattle, United States",
        2,
        30,
        "Distributed systems in Java and Go on a large cloud platform. On-site in Seattle. "
        "5+ years.",
    ),
    (
        "demo-northwind-cloud",
        "Developer Advocate",
        "London, United Kingdom",
        16,
        None,
        "Talk to developers, write samples in Python and JavaScript. Based in London.",
    ),
]

# title substring -> (decision, note, follow-up in days, details)
DECISIONS: list[tuple[str, str, str | None, int | None, dict[str, Any]]] = [
    ("Senior Java Backend Engineer", "applied", "Applied through the careers page", 5, {}),
    ("Platform Automation Engineer", "applied", "Referral from a former colleague", 3, {}),
    (
        "Backend Engineer, Payments",
        "interview",
        "Technical round with two engineers",
        None,
        {
            "interviews": [{"at": "{soon}", "kind": "Technical interview"}],
            "contacts": [{"name": "Wanjiru Kamau", "role": "Talent partner"}],
        },
    ),
    ("Site Reliability Engineer", "saved", "Check the SLO question set first", None, {}),
    ("Full Stack Engineer (React and Java)", "saved", None, None, {}),
    ("Integration Engineer", "rejected", "Not enough Kafka experience", None, {}),
    ("Branch Operations Officer", "ruled_out", "Not a software role", None, {}),
    ("Principal Software Architect", "ruled_out", "Needs 10+ years", None, {}),
]


def clear() -> None:
    with get_sessionmaker()() as db:
        ids = list(db.scalars(select(Employer.id).where(Employer.slug.like("demo-%"))))
        db.execute(delete(Employer).where(Employer.id.in_(ids)))
        db.commit()
    print(f"removed {len(ids)} demo employers and their jobs")


def load() -> None:
    now = utcnow()
    with get_sessionmaker()() as db:
        if db.scalar(select(Employer.id).where(Employer.slug == "demo-acme-bank")):
            print("demo data is already there (use --clear first to reload it)")
            return
        employers: dict[str, Employer] = {}
        for slug, name, country in EMPLOYERS:
            employer = Employer(
                name=name, slug=slug, country=country, is_active=False,
                careers_url=f"https://{slug[5:]}.example.com/careers",
                ats_type=AtsType.generic_html, ats_identifier=None,
                selector_config={"item_selector": ".job", "title_selector": ".title"},
            )  # fmt: skip
            db.add(employer)
            employers[slug] = employer
        db.commit()

        jobs: dict[str, Job] = {}
        for n, (slug, title, location, seen_days, closes_days, text) in enumerate(JOBS, 1):
            seen = now - timedelta(days=seen_days, hours=n % 7)
            job = Job(
                employer_id=employers[slug].id, external_id=f"demo-{n}", title=title,
                normalized_title=normalize_text(title), location=location,
                is_remote=location == "Remote", description_text=text,
                url=f"https://{slug[5:]}.example.com/jobs/{n}", status=JobStatus.open,
                posted_at=seen, first_seen_at=seen, last_seen_at=now,
                expires_at=(now + timedelta(days=closes_days)) if closes_days else None,
                content_hash=sha256_hex(title + text),
                is_kenya=location.endswith("Kenya"),
            )  # fmt: skip
            db.add(job)
            jobs[title] = job
        db.commit()

        # a few postings that already closed, so Trends and time-to-close have something to show
        for n, (slug, title, days_open) in enumerate(
            [
                ("demo-acme-bank", "Java Developer", 21),
                ("demo-savanna-telecom", "DevOps Lead", 33),
                ("demo-baobab-insurance", "Backend Developer", 14),
                ("demo-mara-payments", "SRE", 28),
                ("demo-kili-software", "Python Developer", 19),
            ],
            100,
        ):
            seen = now - timedelta(days=days_open + 5)
            db.add(Job(
                employer_id=employers[slug].id, external_id=f"demo-{n}", title=title,
                normalized_title=normalize_text(title), location="Nairobi, Kenya",
                description_text="Closed sample posting.", url="https://example.com/closed",
                status=JobStatus.closed, posted_at=seen, first_seen_at=seen,
                last_seen_at=seen + timedelta(days=days_open), closed_at=seen + timedelta(days=days_open),
                content_hash=sha256_hex(title), is_kenya=True,
            ))  # fmt: skip
        db.commit()

        # scan history: one run a few days apart, the last one with one failing employer
        for k in range(6):
            started: datetime = now - timedelta(days=(5 - k) * 3, hours=2)
            failing = k == 5
            run = IngestionRun(
                started_at=started, finished_at=started + timedelta(minutes=2, seconds=k * 7),
                status=RunStatus.partial if failing else RunStatus.success,
                employers_attempted=8, employers_failed=1 if failing else 0,
                jobs_found=18 + k, jobs_new=3 + (k % 3), jobs_closed=k % 2,
            )  # fmt: skip
            db.add(run)
            db.flush()
            for slug, _, _ in EMPLOYERS:
                bad = failing and slug == "demo-lakeside-logistics"
                db.add(IngestionRunEmployer(
                    run_id=run.id, employer_id=employers[slug].id,
                    status=EmployerRunStatus.failed if bad else EmployerRunStatus.success,
                    jobs_found=0 if bad else 2 + (k % 3),
                    error_message="HTTP 503 from the careers page (sample error)" if bad else None,
                    duration_ms=800 + k * 120,
                ))  # fmt: skip
        db.commit()

        today = date.today()
        soon = (now + timedelta(days=2)).replace(hour=7, minute=0, second=0, microsecond=0)
        for title, decision, note, follow_days, extra in DECISIONS:
            details = {
                k: [
                    {**item, **({"at": soon.isoformat()} if item.get("at") == "{soon}" else {})}
                    for item in v
                ]
                for k, v in extra.items()
            }
            payload: dict[str, Any] = {
                "job_id": jobs[title].id,
                "decision": decision,
                "note": note,
                **details,
            }
            if follow_days:
                payload["follow_up_on"] = today + timedelta(days=follow_days)
            hunt_service.set_decision(db, DecisionIn.model_validate(payload))
    print(f"loaded {len(EMPLOYERS)} demo employers, {len(JOBS)} open jobs, 6 scans and a tracker")


if __name__ == "__main__":
    clear() if "--clear" in sys.argv[1:] else load()
