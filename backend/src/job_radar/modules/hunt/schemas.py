from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field

from job_radar.modules.hunt.models import DecisionType
from job_radar.shared.schemas import ApiModel


class HuntCategory(ApiModel):
    id: int = Field(
        description="Role group number (99 = no profile group, but the title matches your role keywords).",
        examples=[1],
    )
    name: str = Field(description="Role group name.", examples=["Java Backend Development"])


class JobSkill(ApiModel):
    name: str = Field(description="Technology or tool named in the posting.", examples=["Kafka"])
    level: Literal["required", "advantage"] = Field(
        description="'required' = in the title or stated as expected; 'advantage' = only listed "
        "as preferred / nice to have.",
        examples=["required"],
    )
    yours: bool = Field(
        description="True when it is one of your priority technologies (see your hunt profile).",
        examples=[False],
    )


class CvMatch(ApiModel):
    score: int | None = Field(
        description="Share of the posting's skills your CV mentions, 0-100 (required skills "
        "weigh double); null when the posting names no known skill.",
        examples=[75],
    )
    matched: list[str] = Field(description="Skills in both the posting and your CV.")
    missing: list[str] = Field(description="Skills the posting names that your CV does not.")


class PreviousApplication(ApiModel):
    title: str = Field(
        description="Title of the earlier posting you applied for.",
        examples=["Principal Software Engineer"],
    )
    stage: DecisionType = Field(
        description="Where that application got to: applied, interview, offer or rejected.",
        examples=["rejected"],
    )
    applied_on: date | None = Field(
        description="Day you marked it applied, if recorded.", examples=["2026-10-01"]
    )
    updated_on: date | None = Field(
        description="Day of its latest stage change.", examples=["2026-10-10"]
    )


class HuntJob(ApiModel):
    job_id: int = Field(description="Job id (use with /jobs/{id} and decisions).", examples=[101])
    employer_id: int = Field(description="Employer id.", examples=[1])
    employer_name: str = Field(description="Employer name.", examples=["Safaricom"])
    title: str = Field(description="Job title as published.", examples=["Senior Java Developer"])
    location: str | None = Field(description="Location as published.", examples=["Nairobi, Kenya"])
    location_tier: Literal["Nairobi", "Kenya", "outside Kenya"] = Field(
        description="Nairobi ranks above the rest of Kenya.", examples=["Nairobi"]
    )
    arrangement: Literal["on-site", "hybrid", "remote", "not stated"] = Field(
        description="Work arrangement, only when the posting says so.", examples=["hybrid"]
    )
    employment_class: Literal["permanent / full-time", "contract / short-term", "not stated"] = (
        Field(
            description="Employment type, only when the posting says so.",
            examples=["permanent / full-time"],
        )
    )
    salary: str | None = Field(
        description="Salary exactly as disclosed by the posting; null when not stated.",
        examples=["KES 250,000 - 350,000 gross per month"],
    )
    posted_at: datetime | None = Field(
        description="Posted time (UTC), if published.", examples=["2026-10-05T00:00:00Z"]
    )
    expires_at: datetime | None = Field(
        description="Application deadline (UTC), if published.", examples=["2026-10-30T00:00:00Z"]
    )
    days_left: int | None = Field(
        description="Days until the deadline (0 = today); null if unknown.", examples=[18]
    )
    apply_url: str = Field(
        description="Direct link to the employer's posting / application page.",
        examples=["https://careers.example.co.ke/job/123"],
    )
    category_id: int | None = Field(
        description="Matched role group, or null for 'other roles'.", examples=[1]
    )
    category_name: str | None = Field(
        description="Matched role group name.", examples=["Java Backend Development"]
    )
    score: int = Field(description="Fit score 0-100 (explained by `reasons`).", examples=[82])
    reasons: list[str] = Field(description="Why this job is relevant, one short sentence each.")
    stack: list[str] = Field(
        description="Technologies detected in the posting (priority ones first)."
    )
    first_seen_at: datetime = Field(
        description="When Job Radar first saw this posting (UTC).",
        examples=["2026-10-11T06:00:00Z"],
    )
    experience_years: int | None = Field(
        description="Years of experience the posting asks for (largest minimum it states); "
        "null when it states none.",
        examples=[5],
    )
    seniority: Literal["entry", "mid", "senior", "not stated"] = Field(
        description="From the stated years (0-2 entry, 3-5 mid, 6+ senior), else from the "
        "title's seniority words.",
        examples=["mid"],
    )
    cv_match: CvMatch | None = Field(
        description="How well your saved CV covers the posting's skills; null when no CV is saved.",
        examples=[{"score": 75, "matched": ["Java"], "missing": ["Kafka"]}],
    )
    skills: list[JobSkill] = Field(
        description="Every known skill the posting names: yours first, then the other required "
        "ones (the gap), then nice-to-haves."
    )
    flags: list[str] = Field(
        description="Things to check, e.g. 'employment type not stated', 'closing soon'."
    )
    filtered_reason: str | None = Field(
        description="Why it falls outside your criteria (outside Kenya, contract, remote-only, frontend); null if it fits.",
        examples=["Contract / short-term / internship"],
    )
    verification: Literal["confirmed", "unverified"] = Field(
        description="'confirmed' = on the employer's official listing, recently seen, and not past a deadline.",
        examples=["confirmed"],
    )
    verification_reason: str = Field(
        description="One line explaining the verification status.",
        examples=["Listed on the employer's page; deadline in the future"],
    )
    duplicates: int = Field(
        description="Other live postings of the same title and location by this employer that were folded into this one.",
        examples=[2],
    )
    decision: DecisionType | None = Field(
        description="Your decision about this job, if any.", examples=["saved"]
    )
    note: str | None = Field(
        description="Your note on this job, if any.", examples=["Applied via careers portal 12 Oct"]
    )
    previous_application: PreviousApplication | None = Field(
        description="Set when you already applied for a near-identical posting at this employer "
        "(a repost of the same role); null otherwise.",
        examples=[None],
    )
    apply_email: str | None = Field(
        description="E-mail address the posting asks you to send your application to; null when "
        "it names none.",
        examples=["jobs@bank.example"],
    )
    apply_subject: str | None = Field(
        description="Reference the posting asks you to put in the e-mail subject; null when it "
        "names none.",
        examples=["AI-IE/IID/2026"],
    )


class HuntResponse(BaseModel):
    generated_at: datetime = Field(
        description="When the analysis ran (UTC).", examples=["2026-10-12T09:00:00Z"]
    )
    total: int = Field(description="Live jobs analysed.", examples=[82])
    categories: list[HuntCategory] = Field(description="Role groups, for the sidebar.")
    priority_stack: list[str] = Field(description="Technologies you prioritise, in profile order.")
    items: list[HuntJob] = Field(description="Every live job with its analysis, best fit first.")


class Contact(BaseModel):
    name: str = Field(max_length=120, description="Contact's name.", examples=["Jane Wanjiru"])
    role: str | None = Field(
        default=None, max_length=120, description="Their role.", examples=["Talent partner"]
    )
    email: str | None = Field(
        default=None, max_length=200, description="E-mail.", examples=["jane@example.co.ke"]
    )
    phone: str | None = Field(
        default=None, max_length=60, description="Phone.", examples=["+254 700 000000"]
    )


class Interview(BaseModel):
    at: datetime = Field(
        description="When it takes place (UTC).", examples=["2026-10-20T07:00:00Z"]
    )
    kind: str = Field(
        max_length=80, description="Type of interview.", examples=["Technical interview"]
    )
    notes: str | None = Field(
        default=None, max_length=1000, description="Notes.", examples=["Bring laptop for pairing"]
    )


class ChecklistItem(BaseModel):
    text: str = Field(max_length=200, description="What to do.", examples=["Tailor your CV"])
    done: bool = Field(description="Whether it is done.", examples=[False])


class DecisionIn(BaseModel):
    job_id: int = Field(description="Job to decide on.", examples=[101])
    decision: DecisionType = Field(
        description="saved, applied, interview, offer, rejected or ruled_out.",
        examples=["applied"],
    )
    note: str | None = Field(
        default=None, max_length=1000, description="Optional note.", examples=["Applied 12 Oct"]
    )
    follow_up_on: date | None = Field(
        default=None,
        description="Day you want to be reminded to follow up (shown in the digest and calendar). Omit to keep the current one; send null to clear it.",
        examples=["2026-10-20"],
    )
    contacts: list[Contact] | None = Field(
        default=None,
        description="People you deal with for this job (omit to keep).",
        examples=[[{"name": "Jane Wanjiru", "role": "Talent partner"}]],
    )
    interviews: list[Interview] | None = Field(
        default=None,
        description="Interviews scheduled (omit to keep).",
        examples=[[{"at": "2026-10-20T07:00:00Z", "kind": "Technical interview"}]],
    )
    checklist: list[ChecklistItem] | None = Field(
        default=None,
        description="Preparation checklist (omit to keep; new jobs start with a default one).",
        examples=[[{"text": "Tailor your CV", "done": False}]],
    )


class DecisionOut(ApiModel):
    job_id: int = Field(description="Job id.", examples=[101])
    decision: DecisionType = Field(
        description="saved, applied, interview, offer, rejected or ruled_out.", examples=["applied"]
    )
    note: str | None = Field(description="Your note.", examples=["Applied 12 Oct"])
    follow_up_on: date | None = Field(
        description="Follow-up reminder day.", examples=["2026-10-20"]
    )
    contacts: list[Contact] = Field(description="Contacts for this job.")
    interviews: list[Interview] = Field(description="Interviews scheduled.")
    checklist: list[ChecklistItem] = Field(description="Preparation checklist.")


class StageEvent(ApiModel):
    stage: DecisionType = Field(description="Stage entered.", examples=["applied"])
    at: datetime = Field(description="When (UTC).", examples=["2026-10-12T09:00:00Z"])


class TrackedJob(ApiModel):
    job_id: int = Field(description="Job id.", examples=[101])
    employer_id: int = Field(description="Employer id.", examples=[1])
    employer_name: str = Field(description="Employer name.", examples=["Safaricom"])
    title: str = Field(description="Job title.", examples=["Senior Java Developer"])
    location: str | None = Field(description="Location as published.", examples=["Nairobi, Kenya"])
    url: str = Field(description="Posting URL.", examples=["https://careers.example.com/jobs/1"])
    decision: DecisionType = Field(description="Current stage.", examples=["applied"])
    note: str | None = Field(description="Your note.", examples=["Referred by a friend"])
    follow_up_on: date | None = Field(
        description="Follow-up reminder day.", examples=["2026-10-20"]
    )
    is_live: bool = Field(
        description="True while the posting is still open and not past its deadline.",
        examples=[True],
    )
    expires_at: datetime | None = Field(
        description="Deadline (UTC), if published.", examples=[None]
    )
    closed_at: datetime | None = Field(
        description="When the posting was detected as gone (UTC).", examples=[None]
    )
    days_left: int | None = Field(
        description="Days until the deadline; null if unknown.", examples=[9]
    )
    stage_changed_at: datetime = Field(
        description="When the current stage was entered (UTC).", examples=["2026-10-12T09:00:00Z"]
    )
    history: list[StageEvent] = Field(description="Stages entered, oldest first.")
    contacts: list[Contact] = Field(description="Contacts for this job.")
    interviews: list[Interview] = Field(description="Interviews scheduled.")
    checklist: list[ChecklistItem] = Field(description="Preparation checklist.")


class TrackerResponse(BaseModel):
    generated_at: datetime = Field(
        description="When this was built (UTC).", examples=["2026-10-12T09:00:00Z"]
    )
    stages: list[DecisionType] = Field(description="Pipeline stage order for display.")
    items: list[TrackedJob] = Field(description="Every tracked job, most recently changed first.")


class WeekStats(ApiModel):
    saved: int = Field(description="Jobs you saved that week.", examples=[4])
    applied: int = Field(description="Applications you sent.", examples=[3])
    interviews: int = Field(description="Jobs that reached the interview stage.", examples=[1])
    offers: int = Field(description="Offers received.", examples=[0])
    rejected: int = Field(description="Rejections recorded.", examples=[1])
    new_matches: int = Field(
        description="New postings in your role groups, inside your criteria, first seen that week.",
        examples=[6],
    )


class WeeklyReview(BaseModel):
    week_start: datetime = Field(
        description="Monday 00:00 UTC of the current week.", examples=["2026-10-12T00:00:00Z"]
    )
    this_week: WeekStats = Field(
        description="Monday until now.",
        examples=[
            {
                "saved": 4,
                "applied": 3,
                "interviews": 1,
                "offers": 0,
                "rejected": 1,
                "new_matches": 6,
            }
        ],
    )
    last_week: WeekStats = Field(
        description="The previous Monday-Sunday.",
        examples=[
            {
                "saved": 4,
                "applied": 3,
                "interviews": 1,
                "offers": 0,
                "rejected": 1,
                "new_matches": 6,
            }
        ],
    )


class ApplicationsEmailIn(BaseModel):
    to: str | None = Field(
        default=None,
        max_length=254,
        description="Where to send the PDF: one plain e-mail address. Empty = the address set "
        "under Settings > Notifications.",
        examples=["me@example.com"],
    )
    message: str | None = Field(
        default=None,
        max_length=2000,
        description="A few words to put above the attachment in the e-mail.",
        examples=["Here are my applications so far."],
    )
    stage: Literal["applied", "interview", "offer", "rejected"] | None = Field(
        default=None,
        description="Only applications now at this stage. Empty = every job you applied for.",
        examples=["interview"],
    )


class ApplicationsEmailOut(ApiModel):
    sent_to: str = Field(
        description="The address the e-mail was handed to.", examples=["me@example.com"]
    )
    attachment: str = Field(
        description="Name of the attached PDF.", examples=["job-applications-2026-11-10.pdf"]
    )
    applications: int = Field(description="Applications listed in the PDF.", examples=[3])
