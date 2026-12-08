"""Sensitive-data flags: what the advert asks for, plus notes recorded on the employer."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from job_radar.modules.jobs.privacy import find_flags
from tests.factories import make_employer, make_job


@pytest.mark.parametrize(
    ("text", "kinds"),
    [
        ("Attach a copy of your National ID and your latest payslip.", ["national_id", "payslip"]),
        ("Please state your gender and marital status.", ["gender", "personal_details"]),
        ("Gender: Male\nDate of Birth: 1990-01-01", ["gender", "personal_details"]),
        ("Indicate your current salary and expected salary.", ["salary_history"]),
        ("Submit a recent passport size photograph.", ["photo"]),
        ("Attach a copy of your passport.", ["passport"]),
        ("Provide your KRA PIN and NSSF number.", ["statutory_numbers"]),
        # sentences that mention the words without asking for the data
        ("We hire regardless of gender, age, religion or tribe.", []),
        ("Must hold a valid passport and be willing to travel.", []),
        ("Build Spring Boot services for payments.", []),
        # duties that mention the documents, and boilerplate telling candidates NOT to send them
        ("Prepare bank reconciliations from bank statements and process payslips.", []),
        ("Please do not send copies of your passport, national ID or bank statements.", []),
        (
            "Do not include identity documents. Attach a copy of your national ID later.",
            ["national_id"],
        ),
        ("Kindly attach your payslip and bank statements.", ["payslip"]),
        (
            "Recruitment scams: be wary if you are asked for copy documents (e.g. identity documents, "
            "passports or passport numbers, bank statements). Do not provide or send any of these.",
            [],
        ),
    ],
)
def test_rules_flag_requests_not_mentions(text: str, kinds: list[str]) -> None:
    assert [f.kind for f in find_flags(text)] == kinds


def test_each_kind_is_reported_once_with_its_surrounding_text() -> None:
    flags = find_flags("Send a copy of your National ID. Also provide your id number.")
    assert [f.kind for f in flags] == ["national_id"]
    assert "National ID" in flags[0].snippet and flags[0].source == "advert"


def test_endpoint_combines_advert_flags_and_the_employers_own_notes(
    client: TestClient, db: Session, no_age_limit: None
) -> None:
    employer = make_employer(
        db,
        "aaa",
        selector_config={"sensitive_application": ["Form asks for ID number and payslip"]},
    )
    risky = make_job(db, employer, "1", "Clerk", description_text="Attach your payslip to apply.")
    plain = make_job(db, make_employer(db, "ok"), "2", "Dev", description_text="Write Java.")
    db.commit()

    body = client.get(f"/api/v1/jobs/{risky.id}/privacy").json()
    assert [(f["kind"], f["source"]) for f in body["flags"]] == [
        ("payslip", "advert"),
        ("employer_note", "employer"),
    ]
    assert client.get(f"/api/v1/jobs/{plain.id}/privacy").json()["flags"] == []
    assert client.get("/api/v1/jobs/999999/privacy").status_code == 404
