/** Job-hunt types and the pure filtering / grouping logic behind the Hunt page. */

export type Verification = "confirmed" | "unverified";
export type LocationTier = "Nairobi" | "Kenya" | "outside Kenya";
export type Arrangement = "on-site" | "hybrid" | "remote" | "not stated";
export type EmploymentClass = "permanent / full-time" | "contract / short-term" | "not stated";
export type Seniority = "entry" | "mid" | "senior" | "not stated";
export const SENIORITY_LABEL: Record<Seniority, string> = {
  entry: "Entry (0–2 yrs)",
  mid: "Mid (3–5 yrs)",
  senior: "Senior (6+ yrs)",
  "not stated": "Not stated",
};

export interface CvMatch {
  score: number | null;
  matched: string[];
  missing: string[];
}

export type Decision = "saved" | "applied" | "interview" | "offer" | "rejected" | "ruled_out";
/** Stages after you decided to apply: hidden from the hunt list like "applied". */
export const IN_PROGRESS: Decision[] = ["applied", "interview", "offer", "rejected"];
export const isInProgress = (d: Decision | null) => d !== null && IN_PROGRESS.includes(d);

export interface JobSkill {
  name: string;
  level: "required" | "advantage";
  yours: boolean;
}

export interface PreviousApplication {
  title: string;
  stage: "applied" | "interview" | "offer" | "rejected";
  applied_on: string | null;
  updated_on: string | null;
}

export interface HuntJob {
  job_id: number;
  employer_id: number;
  employer_name: string;
  title: string;
  location: string | null;
  location_tier: LocationTier;
  arrangement: Arrangement;
  employment_class: EmploymentClass;
  salary: string | null;
  posted_at: string | null;
  expires_at: string | null;
  days_left: number | null;
  apply_url: string;
  category_id: number | null;
  category_name: string | null;
  score: number;
  reasons: string[];
  stack: string[];
  skills: JobSkill[];
  first_seen_at: string;
  experience_years: number | null;
  seniority: Seniority;
  cv_match: CvMatch | null;
  flags: string[];
  filtered_reason: string | null;
  verification: Verification;
  verification_reason: string;
  duplicates: number;
  decision: Decision | null;
  note: string | null;
  previous_application: PreviousApplication | null;
  apply_email: string | null;
  apply_subject: string | null;
}

export interface HuntResponse {
  generated_at: string;
  total: number;
  categories: { id: number; name: string }[];
  priority_stack: string[];
  items: HuntJob[];
}

export interface HuntFilters {
  verification: Verification[];
  groups: number[]; // empty = every role group
  includeOtherRoles: boolean;
  locations: LocationTier[];
  arrangements: Arrangement[];
  employment: EmploymentClass[];
  seniority: Seniority[]; // empty = any level
  stack: string[]; // a job must mention ALL of these
  employerId: number | null;
  closingSoon: boolean;
  noDeadline: boolean; // only jobs whose employer published no closing date
  savedOnly: boolean; // narrow the list to jobs you saved
  showApplied: boolean;
  showRuledOut: boolean;
  showFilteredOut: boolean;
  q: string;
  sort: "best" | "newest"; // best = score order from the API; newest = most recently fetched first
}

export const DEFAULT_FILTERS: HuntFilters = {
  verification: ["confirmed", "unverified"],
  groups: [],
  includeOtherRoles: false,
  locations: [],
  arrangements: [],
  employment: [],
  seniority: [],
  stack: [],
  employerId: null,
  closingSoon: false,
  noDeadline: false,
  savedOnly: false,
  showApplied: false,
  showRuledOut: false,
  showFilteredOut: false,
  q: "",
  sort: "best",
};

const includes = <T>(selected: T[], value: T) => selected.length === 0 || selected.includes(value);

/** Jobs you decided about are hidden unless asked for; "other roles" only when switched on. */
export function passesBase(job: HuntJob, f: HuntFilters): boolean {
  if (isInProgress(job.decision) && !f.showApplied) return false;
  if (job.decision === "ruled_out" && !f.showRuledOut) return false;
  if (job.decision !== "saved" && f.savedOnly) return false;
  if (job.category_id === null && !f.includeOtherRoles) return false;
  return true;
}

export function matchesSidebar(job: HuntJob, f: HuntFilters): boolean {
  if (!f.verification.includes(job.verification)) return false;
  if (job.category_id !== null && !includes(f.groups, job.category_id)) return false;
  if (!includes(f.locations, job.location_tier)) return false;
  if (!includes(f.arrangements, job.arrangement)) return false;
  if (!includes(f.employment, job.employment_class)) return false;
  if (!includes(f.seniority, job.seniority)) return false;
  if (f.employerId !== null && job.employer_id !== f.employerId) return false;
  if (f.closingSoon && !(job.days_left !== null && job.days_left <= 7)) return false;
  if (f.noDeadline && job.expires_at !== null) return false;
  if (!f.stack.every((t) => job.stack.includes(t))) return false;
  const q = f.q.trim().toLowerCase();
  if (q) {
    const haystack = [job.title, job.employer_name, job.location ?? "", ...job.stack]
      .join(" ")
      .toLowerCase();
    if (!q.split(/\s+/).every((word) => haystack.includes(word))) return false;
  }
  return true;
}

export interface HuntView {
  confirmed: HuntJob[];
  unverified: HuntJob[];
  filteredOut: HuntJob[];
  /** Confirmed and unverified interleaved by fetch time (used by the newest-first sort). */
  newest: HuntJob[];
}

/** Splits the visible jobs into confirmed-open, unverifiable, and outside-your-criteria. */
export function buildView(items: HuntJob[], f: HuntFilters): HuntView {
  const view: HuntView = { confirmed: [], unverified: [], filteredOut: [], newest: [] };
  for (const job of items) {
    if (!passesBase(job, f) || !matchesSidebar(job, f)) continue;
    if (job.filtered_reason) {
      if (f.showFilteredOut) view.filteredOut.push(job);
    } else if (job.verification === "confirmed") view.confirmed.push(job);
    else view.unverified.push(job);
  }
  if (f.sort === "newest") {
    const byNewest = (a: HuntJob, b: HuntJob) =>
      b.first_seen_at.localeCompare(a.first_seen_at) || b.score - a.score;
    view.confirmed.sort(byNewest);
    view.unverified.sort(byNewest);
    view.filteredOut.sort(byNewest);
    view.newest = [...view.confirmed, ...view.unverified].sort(byNewest);
  }
  return view;
}

export type Counts<K extends string | number> = Map<K, number>;

function tally<K extends string | number>(jobs: HuntJob[], keys: (j: HuntJob) => K[]): Counts<K> {
  const out: Counts<K> = new Map();
  for (const job of jobs) for (const k of keys(job)) out.set(k, (out.get(k) ?? 0) + 1);
  return out;
}

export interface Facets {
  groups: Counts<number>;
  otherRoles: number;
  verification: Counts<Verification>;
  locations: Counts<LocationTier>;
  arrangements: Counts<Arrangement>;
  employment: Counts<EmploymentClass>;
  seniority: Counts<Seniority>;
  stack: Counts<string>;
  employers: Counts<number>;
  closingSoon: number;
  noDeadline: number;
  decisions: { saved: number; applied: number; ruled_out: number };
  filteredOut: number;
}

/** Sidebar counts over every job inside your criteria (independent of the current selection). */
export function buildFacets(items: HuntJob[]): Facets {
  const inCriteria = items.filter((j) => !j.filtered_reason);
  const roles = inCriteria.filter((j) => j.category_id !== null);
  return {
    groups: tally(roles, (j) => [j.category_id as number]),
    otherRoles: inCriteria.length - roles.length,
    verification: tally(inCriteria, (j) => [j.verification]),
    locations: tally(inCriteria, (j) => [j.location_tier]),
    arrangements: tally(inCriteria, (j) => [j.arrangement]),
    employment: tally(inCriteria, (j) => [j.employment_class]),
    seniority: tally(inCriteria, (j) => [j.seniority]),
    stack: tally(inCriteria, (j) => j.stack),
    employers: tally(inCriteria, (j) => [j.employer_id]),
    closingSoon: inCriteria.filter((j) => j.days_left !== null && j.days_left <= 7).length,
    noDeadline: inCriteria.filter((j) => j.expires_at === null).length,
    decisions: {
      saved: items.filter((j) => j.decision === "saved").length,
      applied: items.filter((j) => isInProgress(j.decision)).length,
      ruled_out: items.filter((j) => j.decision === "ruled_out").length,
    },
    filteredOut: items.length - inCriteria.length,
  };
}

export function toggle<T>(list: T[], value: T): T[] {
  return list.includes(value) ? list.filter((v) => v !== value) : [...list, value];
}

export function countdown(daysLeft: number | null): string {
  if (daysLeft === null) return "Deadline not stated";
  if (daysLeft < 0) return "Closed";
  if (daysLeft === 0) return "Closes today";
  if (daysLeft === 1) return "Closes tomorrow";
  return `Closes in ${daysLeft} days`;
}

const WHY_PREFIXES = ["Title matches", "Requirements mention", "Mentions"];

/** One short line explaining the match; location / deadline are shown elsewhere on the card. */
export function whyLine(job: HuntJob): string {
  return job.reasons.filter((r) => WHY_PREFIXES.some((p) => r.startsWith(p))).join(" · ");
}

/** Facts the posting does not state, in plain words ("work arrangement", "employment type"). */
export function notStated(job: HuntJob): string[] {
  return job.flags
    .filter((f) => f.endsWith("not stated"))
    .map((f) => f.replace(/ not stated$/, ""));
}

/** Flags worth a badge of their own (everything except the "not stated" facts). */
export function badgeFlags(job: HuntJob): string[] {
  return job.flags.filter((f) => !f.endsWith("not stated") && f !== "closing soon");
}

export interface ActiveFilter {
  key: string;
  label: string;
}

/** What differs from the defaults, as removable chips above the list. */
export function activeFilters(
  f: HuntFilters,
  categories: { id: number; name: string }[],
  employerName: (id: number) => string,
): ActiveFilter[] {
  const out: ActiveFilter[] = [];
  f.groups.forEach((g) =>
    out.push({
      key: `group:${g}`,
      label: categories.find((c) => c.id === g)?.name ?? `Group ${g}`,
    }),
  );
  if (f.includeOtherRoles) out.push({ key: "other", label: "Other roles" });
  if (f.verification.length === 1)
    out.push({
      key: `verification:${f.verification[0]}`,
      label: f.verification[0] === "confirmed" ? "Confirmed only" : "Unverified only",
    });
  f.locations.forEach((l) =>
    out.push({ key: `location:${l}`, label: l === "Kenya" ? "Rest of Kenya" : l }),
  );
  f.arrangements.forEach((a) => out.push({ key: `arrangement:${a}`, label: a }));
  f.employment.forEach((e) => out.push({ key: `employment:${e}`, label: e }));
  f.seniority.forEach((s) => out.push({ key: `seniority:${s}`, label: SENIORITY_LABEL[s] }));
  f.stack.forEach((t) => out.push({ key: `stack:${t}`, label: t }));
  if (f.employerId !== null) out.push({ key: "employer", label: employerName(f.employerId) });
  if (f.closingSoon) out.push({ key: "closingSoon", label: "Closing within 7 days" });
  if (f.noDeadline) out.push({ key: "noDeadline", label: "No closing date" });
  if (f.savedOnly) out.push({ key: "savedOnly", label: "Saved only" });
  if (f.showApplied) out.push({ key: "showApplied", label: "Incl. applied" });
  if (f.showRuledOut) out.push({ key: "showRuledOut", label: "Incl. ruled out" });
  if (f.showFilteredOut) out.push({ key: "showFilteredOut", label: "Incl. filtered-out" });
  return out;
}

/** Removes one chip from the filters. */
export function clearFilter(f: HuntFilters, key: string): HuntFilters {
  const [kind, value] = key.split(":");
  switch (kind) {
    case "group":
      return { ...f, groups: f.groups.filter((g) => String(g) !== value) };
    case "other":
      return { ...f, includeOtherRoles: false };
    case "verification":
      return { ...f, verification: DEFAULT_FILTERS.verification };
    case "location":
      return { ...f, locations: f.locations.filter((l) => l !== value) };
    case "arrangement":
      return { ...f, arrangements: f.arrangements.filter((a) => a !== value) };
    case "employment":
      return { ...f, employment: f.employment.filter((e) => e !== value) };
    case "seniority":
      return { ...f, seniority: f.seniority.filter((s) => s !== value) };
    case "stack":
      return { ...f, stack: f.stack.filter((t) => t !== value) };
    case "employer":
      return { ...f, employerId: null };
    case "closingSoon":
      return { ...f, closingSoon: false };
    case "noDeadline":
      return { ...f, noDeadline: false };
    case "savedOnly":
      return { ...f, savedOnly: false };
    case "showApplied":
      return { ...f, showApplied: false };
    case "showRuledOut":
      return { ...f, showRuledOut: false };
    case "showFilteredOut":
      return { ...f, showFilteredOut: false };
    default:
      return f;
  }
}

const csvCell = (v: string | number | null): string => {
  const t = v === null ? "" : String(v);
  return /[",\n]/.test(t) ? `"${t.replace(/"/g, '""')}"` : t;
};

/** The jobs on screen as CSV text (one row per job; reasons joined with "; "). */
export function huntToCsv(items: HuntJob[]): string {
  const header = [
    "title",
    "employer",
    "location",
    "score",
    "role_group",
    "arrangement",
    "employment",
    "salary",
    "posted",
    "fetched",
    "closes",
    "days_left",
    "stack",
    "stage",
    "url",
  ];
  const rows = items.map((j) =>
    [
      j.title,
      j.employer_name,
      j.location?.replace(/;\s*/g, ", ") ?? null,
      j.score,
      j.category_name,
      j.arrangement,
      j.employment_class,
      j.salary,
      j.posted_at?.slice(0, 10) ?? null,
      j.first_seen_at.slice(0, 10),
      j.expires_at?.slice(0, 10) ?? null,
      j.days_left,
      j.stack.join(", "), // no semicolons: spreadsheets that split on ";" would shift every column
      j.decision,
      j.apply_url,
    ]
      .map(csvCell)
      .join(","),
  );
  return [header.join(","), ...rows].join("\r\n") + "\r\n";
}

/** Best matches closing within a week that you have not decided on: what to apply for first. */
export function applyThisWeek(items: HuntJob[], limit = 5): HuntJob[] {
  return items
    .filter(
      (j) =>
        !j.filtered_reason &&
        j.decision === null &&
        j.verification === "confirmed" &&
        j.days_left !== null &&
        j.days_left >= 0 &&
        j.days_left <= 7 &&
        j.category_id !== null,
    )
    .sort((a, b) => b.score - a.score || (a.days_left ?? 99) - (b.days_left ?? 99))
    .slice(0, limit);
}
