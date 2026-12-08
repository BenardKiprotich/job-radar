from datetime import date

from job_radar.modules.hunt.howto import apply_email, apply_subject
from job_radar.modules.hunt.models import DecisionType
from job_radar.modules.hunt.previous import build_prior, find_prior, similar_titles

COOP = (
    "How to Apply\n\nIf you fit the profile, then apply today! Please forward your application "
    "enclosing a detailed Curriculum Vitae to\nj\nobs@co-opbank.co.ke\n, indicating the job "
    "reference number\nAI Application \N{EN DASH} E/IID/2026\nas the subject of your email, by\n"
    "9 November 2026.\n\nWe are an equal opportunity employer."
)


def test_apply_email_and_subject_from_a_split_up_posting() -> None:
    assert apply_email(COOP) == "jobs@co-opbank.co.ke"
    assert apply_subject(COOP) == "AI Application \N{EN DASH} E/IID/2026"


def test_other_ways_postings_name_the_subject() -> None:
    assert apply_subject(
        'Send your CV to hr@acme.co.ke with the subject: "Data Analyst - DA/07"'
    ) == ("Data Analyst - DA/07")
    assert (
        apply_subject("Applicants should quote the reference number HR/2026/014.") == "HR/2026/014"
    )
    assert apply_subject("Send your CV to us.") is None
    assert apply_email("No address here.") is None


def test_subject_given_with_indicating_but_no_as_the_subject() -> None:
    text = (
        "Forward your application letter enclosing a detailed CV to\njobs@co-opbank.co.ke\n, "
        "indicating the job reference number\nDS/IID/2026\n, by\n9 November 2026\n."
    )
    assert apply_subject(text) == "DS/IID/2026"


def test_family_bank_style_apply_line() -> None:
    text = (
        "ALL applicants MUST apply online to email: recruitment@familybank.co.ke; closing date "
        "is 30th October 2026. Canvassing will automatically disqualify the candidate."
    )
    assert apply_email(text) == "recruitment@familybank.co.ke"
    assert apply_subject(text) is None  # the advert names no subject


def test_a_reporting_hotline_is_not_an_apply_address() -> None:
    text = (
        "How to apply: use the portal. Official e-mails come from our domain. Please report any "
        "suspicious communication here (globalhotline@acme.org), but do not reply."
    )
    assert apply_email(text) is None
    assert apply_email("Questions? press@acme.co.ke") is None  # no apply cue at all


def test_apply_email_prefers_the_apply_section() -> None:
    text = "Questions? press@acme.co.ke\n\nHow to apply: send your CV to careers@acme.co.ke"
    assert apply_email(text) == "careers@acme.co.ke"


def test_similar_titles_ignore_requisition_numbers_but_not_seniority() -> None:
    assert similar_titles("Principal Software Engineer", "Principal Software Engineer R-292030")
    assert similar_titles("Data Engineer", "data engineer")
    assert not similar_titles("Software Engineer", "Senior Software Engineer")
    assert not similar_titles("Data Engineer", "Teller")


def test_find_prior_picks_the_latest_at_the_same_employer_only() -> None:
    old = build_prior(
        1,
        "r1",
        "Principal Software Engineer",
        DecisionType.rejected,
        [
            {"stage": "applied", "at": "2026-10-01T08:00:00+00:00"},
            {"stage": "rejected", "at": "2026-10-10T09:00:00+00:00"},
        ],
    )
    assert old.applied_on == date(2026, 10, 1) and old.updated_on == date(2026, 10, 10)

    hit = find_prior([old], 1, "r2", "Principal Software Engineer")
    assert hit is old
    assert find_prior([old], 2, "r2", "Principal Software Engineer") is None  # other employer
    assert find_prior([old], 1, "r1", "Principal Software Engineer") is None  # the same posting
