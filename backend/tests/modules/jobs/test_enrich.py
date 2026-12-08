import pytest
from sqlalchemy.orm import Session

from job_radar.modules.jobs import service as jobs
from job_radar.modules.jobs.enrich import (
    canonical_employment_type,
    extract_salary,
    infer_employment_type,
)
from job_radar.modules.jobs.repository import by_external_id
from job_radar.modules.sources.base import RawJob
from job_radar.shared.utils import utcnow
from tests.factories import make_employer, make_job


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Salary: KES 250,000 - 350,000 gross per month.", "KES 250,000 - 350,000 gross per month"),
        ("We pay Ksh 120,000 monthly", "Ksh 120,000 monthly"),
        ("USD 3,000 to USD 4,500 per month", "USD 3,000 to USD 4,500 per month"),
        ("KES 1,200,000 per annum", "KES 1,200,000 per annum"),
        ("Competitive salary and benefits", None),
        ("raised USD 8 billion in funding", None),
        ("a 5 year plan with KES 20 budget", None),
        ("Experience of 5 years, 100% remote", None),
    ],
)
def test_extract_salary(text: str, expected: str | None) -> None:
    assert extract_salary(text) == expected


@pytest.mark.parametrize(
    ("title", "description", "expected"),
    [
        ("Accounts Assistant (4 months Fixed Term Contract)", "", "Fixed-term contract"),
        ("ICT Intern", "", "Internship"),
        ("Graduate Trainee", "Industrial attachment opportunity for students", "Internship"),
        ("Underwriter", "This is a permanent and pensionable position.", "Permanent"),
        ("Teller", "Full-time role at our Nairobi branch", "Full-time"),
        ("Analyst", "Part time, 20 hours a week", "Part-time"),
        ("Engineer", "We build things.", None),
        (
            "Manager",
            "Responsible for contractual obligations",
            None,
        ),  # 'contract' alone is not stated
    ],
)
def test_infer_employment_type(title: str, description: str, expected: str | None) -> None:
    assert infer_employment_type(title, description) == expected


def test_sync_fills_gaps_but_never_overrides_the_source(db: Session) -> None:
    emp = make_employer(db)
    raws = [
        RawJob("1", "Dev", "u1", description_text="Pay: KES 300,000 gross. Permanent position."),
        RawJob(
            "2",
            "Dev",
            "u2",
            description_text="KES 111,111",
            salary_text="KES 999 stated",
            employment_type="Contract",
        ),
    ]
    jobs.sync_employer_jobs(db, emp.id, raws, utcnow())
    db.commit()
    stored = by_external_id(db, emp.id)
    assert (stored["1"].salary_text, stored["1"].employment_type) == (
        "KES 300,000 gross",
        "Permanent",
    )
    assert (stored["2"].salary_text, stored["2"].employment_type) == ("KES 999 stated", "Contract")


def test_backfill_only_fills_empty_fields(db: Session) -> None:
    emp = make_employer(db)
    empty = make_job(db, emp, "1", "ICT Intern", description_text="Stipend KES 20,000 per month")
    filled = make_job(
        db,
        emp,
        "2",
        "Manager",
        description_text="KES 5,000",
        salary_text="kept",
        employment_type="kept",
    )
    examined, salaries, employment = jobs.enrich_existing(db)
    db.refresh(empty)
    db.refresh(filled)
    assert (examined, salaries, employment) == (2, 1, 1)
    assert (empty.salary_text, empty.employment_type) == ("KES 20,000 per month", "Internship")
    assert (filled.salary_text, filled.employment_type) == ("kept", "kept")


@pytest.mark.parametrize(
    ("label", "expected"),
    [
        ("FullTime", "Full-time"),
        ("Full Time", "Full-time"),
        ("full-time", "Full-time"),
        ("Part time", "Part-time"),
        ("Permanent", "Permanent"),
        ("Contractor", "Contract"),
        (
            "Full-Time Employee (FTE)- Hybrid",
            "Full-Time Employee (FTE)- Hybrid",
        ),  # kept: carries more
        ("  ", None),
        (None, None),
    ],
)
def test_canonical_employment_type(label: str | None, expected: str | None) -> None:
    assert canonical_employment_type(label) == expected


# --- city of a Kenyan posting ---------------------------------------------------------------


def test_city_from_the_location_field() -> None:
    from job_radar.modules.jobs.enrich import infer_city

    assert infer_city("Mombasa, Kenya", "") == "Mombasa"
    assert infer_city("Bishops Gate, Kenya", "") == "Nairobi"  # a known Nairobi address
    assert infer_city("Kenya", "") is None


def test_city_from_a_labelled_statement_only() -> None:
    from job_radar.modules.jobs.enrich import infer_city

    assert infer_city("Kenya", "Job Title: Dev\nLocation: Kisumu\nReports to: CTO") == "Kisumu"
    assert infer_city("Kenya", "The successful candidate will be based in Nairobi.") == "Nairobi"
    # a bare mention is not a location
    assert infer_city("Kenya", "We are listed on the Nairobi Securities Exchange.") is None


def test_several_cities_are_ambiguous() -> None:
    from job_radar.modules.jobs.enrich import infer_city

    assert infer_city("Kenya", "Location: Nairobi and Mombasa") is None
    assert infer_city("Nairobi / Mombasa, Kenya", "") is None


def test_a_city_in_the_title_wins_over_the_head_office_address() -> None:
    from job_radar.modules.jobs.enrich import infer_city

    assert infer_city("Gitanga Road, Kenya", "", "Underwriter - Eldoret Branch") == "Eldoret"
    assert infer_city("Kenya", "", "Regional Manager Nairobi and Mombasa") is None
