from datetime import date

from job_radar.modules.ai.eligibility import degree_level, evaluate, same_thing
from job_radar.modules.ai.facts import FactJob, Facts, merged_months

TODAY = date(2026, 11, 4)


def job(start: str, end: str | None, *tech: str) -> FactJob:
    return FactJob(employer="X", title="Dev", start=start, end=end, technologies=list(tech))


def test_overlapping_jobs_are_not_counted_twice() -> None:
    spans = [("2020-01", "2020-12"), ("2020-07", "2021-06")]
    assert merged_months(list(spans), TODAY) == 18


def test_open_ended_job_runs_to_today() -> None:
    assert merged_months([("2026-01", None)], TODAY) == 11


def test_experience_counts_only_jobs_tagged_with_the_skill() -> None:
    facts = Facts(jobs=[job("2020-01", "2021-12", "Java"), job("2022-01", "2024-12", "Python")])
    status, detail, months = evaluate("skill", "Java", 3, "3 years Java", facts, TODAY)
    assert (status, months) == ("partly_met", 24)
    assert "2 years" in detail


def test_enough_months_is_met() -> None:
    facts = Facts(jobs=[job("2019-01", "2022-12", "Java")])
    assert evaluate("skill", "Java", 3, "t", facts, TODAY)[0] == "met"


def test_untagged_skill_is_not_met_and_empty_facts_are_unverified() -> None:
    facts = Facts(jobs=[job("2019-01", "2022-12", "Java")])
    assert evaluate("skill", "COBOL", None, "t", facts, TODAY)[0] == "not_met"
    assert evaluate("skill", "Java", 3, "t", None, TODAY)[0] == "unverified"
    assert evaluate("skill", "Java", 3, "t", Facts(), TODAY)[0] == "unverified"


def test_general_experience_uses_total_merged_time() -> None:
    facts = Facts(jobs=[job("2020-01", "2022-12"), job("2021-01", "2021-12")])
    status, _, months = evaluate("experience", None, 3, "3 years", facts, TODAY)
    assert (status, months) == ("met", 36)


def test_degree_levels_compare() -> None:
    assert degree_level("BSc Computer Science") == 3 > degree_level("Diploma in IT") == 2
    facts = Facts(degree="Diploma in IT")
    assert evaluate("education", None, None, "Bachelor's degree", facts, TODAY)[0] == "not_met"
    facts = Facts(degree="Master of Science")
    assert evaluate("education", None, None, "Bachelor's degree", facts, TODAY)[0] == "met"


def test_certification_match() -> None:
    facts = Facts(certifications=["AWS Cloud Practitioner"])
    assert evaluate("certification", "AWS", None, "AWS cert", facts, TODAY)[0] == "met"
    assert evaluate("certification", "ITIL", None, "ITIL", facts, TODAY)[0] == "not_met"


def test_same_thing_is_not_fooled_by_prefixes() -> None:
    assert same_thing("Postgres", "PostgreSQL")
    assert same_thing("REST API", "REST")
    assert not same_thing("Java", "JavaScript")


def test_experience_summary_is_worked_out_from_cv_dates_not_by_a_model() -> None:
    from datetime import date

    from job_radar.modules.ai.facts import experience_summary

    cv = (
        "Automation Engineer | Example Bank Ltd\nDec 2024 \N{EN DASH} Present\n- did things\n\n"
        "Software Developer | E & M Technology House Ltd\nJan 2024 \N{EN DASH} Nov 2024\n\n"
        "Relationship Officer | Example Bank Ltd\nJan 2022 \N{EN DASH} Dec 2023\n"
    )
    text = experience_summary(cv, date(2026, 11, 7))
    assert text is not None
    assert "Automation Engineer | Example Bank Ltd: 2024-12 to present = 2 years 0 months" in text
    assert "Software Developer | E & M Technology House Ltd: 2024-01 to 2024-11 = 11 months" in text
    assert "Total working time, overlaps counted once: 4 years 11 months" in text
    assert (
        "software, automation or IT-titled roles together (not time with any one tool): 2 years 11 months"
        in text
    )
    assert experience_summary("no dates here", date(2026, 11, 7)) is None


def test_general_experience_ignores_jobs_with_no_tools_when_others_have_them() -> None:
    facts = Facts(
        jobs=[
            FactJob(employer="Bank", title="Relationship Officer", start="2022-01", end="2023-12"),
            job("2024-01", "2024-11", "Java"),
            job("2024-12", None, "Python"),
        ]
    )
    status, detail, months = evaluate("experience", None, 3, "3 years in software", facts, TODAY)
    # 11 + 23 months of tooled jobs: the 24 branch months do not pad a software requirement.
    assert (status, months) == ("partly_met", 35)
    assert "jobs where you confirmed tools" in detail
    _, fallback, all_months = evaluate(
        "experience", None, 1, "1 year", Facts(jobs=[job("2024-01", "2024-12", "Java")]), TODAY
    )
    assert all_months == 12 and "confirmed tools" in fallback
    untagged = Facts(
        jobs=[FactJob(employer="Bank", title="Officer", start="2022-01", end="2022-12")]
    )
    assert evaluate("experience", None, 1, "1 year", untagged, TODAY)[1].startswith("1 year of all")
