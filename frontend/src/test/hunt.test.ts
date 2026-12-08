import { describe, expect, it } from "vitest";

import {
  DEFAULT_FILTERS,
  activeFilters,
  applyThisWeek,
  badgeFlags,
  buildFacets,
  buildView,
  clearFilter,
  countdown,
  huntToCsv,
  notStated,
  passesBase,
  toggle,
  whyLine,
  type HuntFilters,
  type HuntJob,
} from "@/lib/hunt";

let nextId = 1;
const job = (over: Partial<HuntJob> = {}): HuntJob => ({
  job_id: nextId++,
  employer_id: 1,
  employer_name: "Safaricom",
  title: "Senior Java Developer",
  location: "Nairobi",
  location_tier: "Nairobi",
  arrangement: "hybrid",
  employment_class: "permanent / full-time",
  salary: null,
  posted_at: null,
  expires_at: null,
  days_left: 10,
  apply_url: "https://example.com/apply",
  category_id: 1,
  category_name: "Java Backend Development",
  score: 80,
  reasons: [],
  stack: ["Java", "Spring Boot"],
  skills: [],
  first_seen_at: "2026-10-10T00:00:00Z",
  experience_years: null,
  seniority: "not stated",
  cv_match: null,
  flags: [],
  filtered_reason: null,
  verification: "confirmed",
  verification_reason: "",
  duplicates: 0,
  decision: null,
  note: null,
  previous_application: null,
  apply_email: null,
  apply_subject: null,
  ...over,
});

const filters = (over: Partial<HuntFilters> = {}): HuntFilters => ({ ...DEFAULT_FILTERS, ...over });

describe("buildView", () => {
  it("separates confirmed, unverified and filtered-out jobs", () => {
    const items = [
      job({ title: "A" }),
      job({ title: "B", verification: "unverified" }),
      job({ title: "C", filtered_reason: "Outside Kenya" }),
    ];
    const hidden = buildView(items, filters());
    expect(hidden.confirmed.map((j) => j.title)).toEqual(["A"]);
    expect(hidden.unverified.map((j) => j.title)).toEqual(["B"]);
    expect(hidden.filteredOut).toEqual([]);

    const shown = buildView(items, filters({ showFilteredOut: true }));
    expect(shown.filteredOut.map((j) => j.title)).toEqual(["C"]);
  });

  it("hides other roles, applied and ruled-out jobs by default", () => {
    const items = [
      job({ title: "Other", category_id: null, category_name: null }),
      job({ title: "Applied", decision: "applied" }),
      job({ title: "Ruled", decision: "ruled_out" }),
      job({ title: "Saved", decision: "saved" }),
    ];
    expect(buildView(items, filters()).confirmed.map((j) => j.title)).toEqual(["Saved"]);
    const all = buildView(
      items,
      filters({ includeOtherRoles: true, showApplied: true, showRuledOut: true }),
    );
    expect(all.confirmed).toHaveLength(4);
    expect(buildView(items, filters({ savedOnly: true })).confirmed.map((j) => j.title)).toEqual([
      "Saved",
    ]);
  });

  it("filters by group, location, arrangement and requires every selected technology", () => {
    const items = [
      job({ title: "Java", category_id: 1 }),
      job({ title: "RPA", category_id: 2, stack: ["RPA", "UiPath"], location_tier: "Kenya" }),
      job({ title: "Both", category_id: 1, stack: ["Java", "PostgreSQL"], arrangement: "on-site" }),
    ];
    const titles = (f: Partial<HuntFilters>) =>
      buildView(items, filters(f)).confirmed.map((j) => j.title);
    expect(titles({ groups: [2] })).toEqual(["RPA"]);
    expect(titles({ locations: ["Kenya"] })).toEqual(["RPA"]);
    expect(titles({ arrangements: ["on-site"] })).toEqual(["Both"]);
    expect(titles({ stack: ["Java"] })).toEqual(["Java", "Both"]);
    expect(titles({ stack: ["Java", "PostgreSQL"] })).toEqual(["Both"]);
  });

  it("closing-soon and free-text search", () => {
    const items = [
      job({ title: "Soon", days_left: 3 }),
      job({ title: "Later", days_left: 30 }),
      job({ title: "Unknown", days_left: null, employer_name: "Absa Bank" }),
    ];
    expect(buildView(items, filters({ closingSoon: true })).confirmed.map((j) => j.title)).toEqual([
      "Soon",
    ]);
    expect(buildView(items, filters({ q: "absa" })).confirmed.map((j) => j.title)).toEqual([
      "Unknown",
    ]);
    // every word must appear somewhere in title / employer / location / stack
    expect(buildView(items, filters({ q: "java nairobi" })).confirmed).toHaveLength(3);
    expect(buildView(items, filters({ q: "java mombasa" })).confirmed).toHaveLength(0);
  });
});

describe("buildFacets", () => {
  it("counts only jobs inside your criteria and tracks decisions", () => {
    const items = [
      job({ category_id: 1 }),
      job({ category_id: 1, decision: "saved" }),
      job({ category_id: null, category_name: null, stack: [] }),
      job({ filtered_reason: "Outside Kenya", category_id: 2 }),
    ];
    const facets = buildFacets(items);
    expect(facets.groups.get(1)).toBe(2);
    expect(facets.groups.get(2)).toBeUndefined();
    expect(facets.otherRoles).toBe(1);
    expect(facets.filteredOut).toBe(1);
    expect(facets.decisions.saved).toBe(1);
    expect(facets.stack.get("Java")).toBe(2);
  });
});

describe("helpers", () => {
  it("toggle adds and removes", () => {
    expect(toggle([1], 2)).toEqual([1, 2]);
    expect(toggle([1, 2], 1)).toEqual([2]);
  });

  it("countdown wording", () => {
    expect(countdown(null)).toBe("Deadline not stated");
    expect(countdown(-1)).toBe("Closed");
    expect(countdown(0)).toBe("Closes today");
    expect(countdown(1)).toBe("Closes tomorrow");
    expect(countdown(9)).toBe("Closes in 9 days");
  });
});

describe("compact card helpers", () => {
  const cats = [{ id: 1, name: "Java Backend Development" }];

  it("whyLine keeps only the match reasons, not location or deadline", () => {
    const j = job({
      reasons: [
        "Title matches Java Backend Development (“java”)",
        "Mentions Java, Spring Boot",
        "Nairobi",
        "Closes in 3 days",
      ],
    });
    expect(whyLine(j)).toBe(
      "Title matches Java Backend Development (“java”) · Mentions Java, Spring Boot",
    );
  });

  it("splits flags into 'not stated' facts and badges", () => {
    const j = job({
      flags: [
        "work arrangement not stated",
        "employment type not stated",
        "closing soon",
        "mentions React",
      ],
    });
    expect(notStated(j)).toEqual(["work arrangement", "employment type"]);
    expect(badgeFlags(j)).toEqual(["mentions React"]);
  });

  it("activeFilters lists what differs from the defaults and clearFilter removes one", () => {
    const f = filters({ groups: [1], stack: ["Java"], employerId: 7, closingSoon: true });
    const chips = activeFilters(f, cats, () => "Safaricom");
    expect(chips.map((c) => c.label)).toEqual([
      "Java Backend Development",
      "Java",
      "Safaricom",
      "Closing within 7 days",
    ]);
    expect(activeFilters(DEFAULT_FILTERS, cats, () => "")).toEqual([]);

    const cleared = clearFilter(f, "stack:Java");
    expect(cleared.stack).toEqual([]);
    expect(clearFilter(f, "employer").employerId).toBeNull();
    expect(clearFilter(f, "group:1").groups).toEqual([]);
    expect(clearFilter(f, "closingSoon").closingSoon).toBe(false);
  });
});

describe("no closing date", () => {
  const items = [
    job({ title: "Dated", expires_at: "2026-10-30T00:00:00Z", days_left: 18 }),
    job({ title: "Undated", expires_at: null, days_left: null }),
    job({
      title: "Undated filtered",
      expires_at: null,
      days_left: null,
      filtered_reason: "Outside Kenya",
    }),
  ];

  it("filters to jobs without a published closing date", () => {
    const titles = (f: Partial<HuntFilters>) =>
      buildView(items, filters(f)).confirmed.map((j) => j.title);
    expect(titles({})).toEqual(["Dated", "Undated"]);
    expect(titles({ noDeadline: true })).toEqual(["Undated"]);
  });

  it("counts them in the facets (inside your criteria only) and offers a removable chip", () => {
    expect(buildFacets(items).noDeadline).toBe(1);
    const chips = activeFilters(filters({ noDeadline: true }), [], () => "");
    expect(chips.map((c) => c.label)).toEqual(["No closing date"]);
    expect(clearFilter(filters({ noDeadline: true }), "noDeadline").noDeadline).toBe(false);
  });
});

describe("huntToCsv", () => {
  it("has a fetched column, so a missing posted date is never a blank row", () => {
    const [header, row] = huntToCsv([job({ posted_at: null })])
      .trim()
      .split("\r\n");
    const cols = header!.split(",");
    expect(cols).toContain("fetched");
    expect(row!.split(",")[cols.indexOf("fetched")]).toBe("2026-10-10");
  });

  it("quotes commas and quotes, and writes one row per job", () => {
    const csv = huntToCsv([job({ title: 'Dev, "Senior"', stack: ["Java", "Spring Boot"] })]);
    const lines = csv.trim().split("\r\n");
    expect(lines).toHaveLength(2);
    expect(lines[1]).toContain('"Dev, ""Senior"""');
    expect(lines[1]).toContain('"Java, Spring Boot"');
  });

  it("never writes a semicolon, which spreadsheets may treat as a column separator", () => {
    const csv = huntToCsv([job({ stack: ["Kafka", "RabbitMQ"], location: "Nairobi; Mombasa" })]);
    expect(csv.split("\r\n").slice(1).join("")).not.toContain(";");
  });
});

describe("in-progress stages", () => {
  it("hides interview / offer / rejected like applied unless asked for", () => {
    const interview = job({ decision: "interview" });
    expect(passesBase(interview, DEFAULT_FILTERS)).toBe(false);
    expect(passesBase(interview, { ...DEFAULT_FILTERS, showApplied: true })).toBe(true);
  });
});

describe("seniority filter", () => {
  it("keeps only the chosen levels and counts them", () => {
    const entry = job({ seniority: "entry" });
    const senior = job({ seniority: "senior" });
    const f = { ...DEFAULT_FILTERS, seniority: ["entry" as const], includeOtherRoles: true };
    expect(buildView([entry, senior], f).confirmed).toEqual([entry]);
    expect(buildFacets([entry, senior]).seniority.get("senior")).toBe(1);
  });
});

describe("applyThisWeek", () => {
  it("lists the best undecided role matches closing within a week", () => {
    const soon = job({ days_left: 3, score: 70 });
    const sooner = job({ days_left: 1, score: 50 });
    const later = job({ days_left: 20, score: 99 });
    const decided = job({ days_left: 2, score: 90, decision: "saved" });
    const other = job({ days_left: 2, score: 90, category_id: null });
    const picked = applyThisWeek([later, sooner, soon, decided, other]);
    expect(picked).toEqual([soon, sooner]);
  });
});
