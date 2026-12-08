import { useSyncExternalStore } from "react";

export type AtsType =
  | "greenhouse"
  | "lever"
  | "ashby"
  | "workable"
  | "smartrecruiters"
  | "generic_html"
  | "oracle_cloud"
  | "wordpress"
  | "workday"
  | "taleo"
  | "bamboohr"
  | "successfactors"
  | "cornerstone"
  | "postbank"
  | "snapstar"
  | "wp_rest"
  | "peopleshr";
export const ATS_TYPES: AtsType[] = [
  "greenhouse",
  "lever",
  "ashby",
  "workable",
  "smartrecruiters",
  "generic_html",
  "oracle_cloud",
  "wordpress",
  "workday",
  "taleo",
  "bamboohr",
  "successfactors",
  "cornerstone",
  "postbank",
  "snapstar",
  "wp_rest",
  "peopleshr",
];

/** Kenyan jobs are the primary market; everything else is shown as secondary. */
export type Region = "kenya" | "other";

export interface Page<T> {
  items: T[];
  total: number;
  limit: number;
  offset: number;
}
export interface StatsList<T> {
  from: string;
  to: string;
  items: T[];
}

export interface Employer {
  id: number;
  name: string;
  slug: string;
  careers_url: string;
  ats_type: AtsType;
  ats_identifier: string | null;
  selector_config: Record<string, unknown> | null;
  country: string | null;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}
export type EmployerInput = Omit<Employer, "id" | "created_at" | "updated_at">;

export interface Job {
  id: number;
  employer_id: number;
  employer_name: string;
  external_id: string;
  title: string;
  location: string | null;
  is_remote: boolean | null;
  department: string | null;
  employment_type: string | null;
  description_text: string | null;
  url: string;
  posted_at: string | null;
  expires_at: string | null;
  salary_text: string | null;
  status: "open" | "closed";
  first_seen_at: string;
  last_seen_at: string;
  closed_at: string | null;
  is_kenya: boolean;
  role_match: boolean;
  duplicates: number;
}

export interface Summary {
  open_jobs: number;
  new_today: number;
  kenya_open_jobs: number;
  kenya_new_today: number;
  closed_today: number;
  employers_count: number;
  last_successful_run_at: string | null;
}

export interface IngestionRun {
  id: number;
  started_at: string;
  finished_at: string | null;
  status: "running" | "success" | "partial" | "failed";
  employers_attempted: number;
  employers_failed: number;
  jobs_found: number;
  jobs_new: number;
  jobs_closed: number;
}
export interface RunEmployer {
  employer_id: number;
  employer_name: string;
  employer_slug: string;
  status: "success" | "failed";
  jobs_found: number;
  error_message: string | null;
  duration_ms: number;
}
export interface IngestionRunDetail extends IngestionRun {
  employers: RunEmployer[];
}

/* ---------- connection settings (browser only) ---------- */
const KEY = "jobradar:settings";
export interface Settings {
  baseUrl: string;
  apiKey: string;
}
/**
 * Where the API is, unless VITE_API_BASE_URL or Settings say otherwise: the same machine that
 * served this page, on port 8000. So a phone that opened http://<laptop-ip>:3000 talks to
 * http://<laptop-ip>:8000 without any configuration (a fixed "localhost" would mean the phone).
 */
function defaultBaseUrl(): string {
  const fixed = import.meta.env["VITE_API_BASE_URL"] as string | undefined;
  if (fixed) return fixed;
  if (typeof window !== "undefined" && window.location.hostname) {
    return `${window.location.protocol}//${window.location.hostname}:8000`;
  }
  return "http://localhost:8000";
}
const DEFAULT: Settings = { baseUrl: "http://localhost:8000", apiKey: "" };
let cache: Settings | null = null;
const listeners = new Set<() => void>();

export function getSettings(): Settings {
  if (typeof window === "undefined") return DEFAULT;
  if (!cache) {
    try {
      cache = {
        ...DEFAULT,
        baseUrl: defaultBaseUrl(),
        ...JSON.parse(localStorage.getItem(KEY) ?? "{}"),
      };
    } catch {
      cache = { ...DEFAULT, baseUrl: defaultBaseUrl() };
    }
  }
  return cache!;
}
export function saveSettings(s: Settings) {
  cache = { baseUrl: s.baseUrl.replace(/\/+$/, ""), apiKey: s.apiKey.trim() };
  localStorage.setItem(KEY, JSON.stringify(cache));
  listeners.forEach((l) => l());
}
export function useSettings() {
  return useSyncExternalStore(
    (l) => {
      listeners.add(l);
      return () => listeners.delete(l);
    },
    getSettings,
    () => DEFAULT,
  );
}

/* ---------- fetch wrapper ---------- */
export class ApiError extends Error {
  constructor(
    public status: number,
    public code: string,
    message: string,
    public requestId?: string,
    public details?: { loc: string; message: string }[],
  ) {
    super(message);
  }
}

type Query = Record<string, string | number | boolean | null | undefined>;

export async function api<T>(
  path: string,
  opts: { method?: string; query?: Query; body?: unknown } = {},
): Promise<T> {
  const { baseUrl, apiKey } = getSettings();
  const url = new URL(baseUrl + path);
  Object.entries(opts.query ?? {}).forEach(([k, v]) => {
    if (v !== undefined && v !== null && v !== "") url.searchParams.set(k, String(v));
  });
  const headers: Record<string, string> = { Accept: "application/json" };
  if (opts.body !== undefined) headers["Content-Type"] = "application/json";
  if (apiKey) headers["X-API-Key"] = apiKey;
  let res: Response;
  try {
    res = await fetch(url, {
      method: opts.method ?? "GET",
      headers,
      body: opts.body !== undefined ? JSON.stringify(opts.body) : null,
    });
  } catch {
    throw new ApiError(
      0,
      "NETWORK",
      "Can't reach the API. Check the base URL and that this site's origin is allowed in JOBRADAR_CORS_ORIGINS.",
    );
  }
  if (res.status === 204) return undefined as T;
  const data = await res.json().catch(() => null);
  if (!res.ok) {
    const e = data?.error;
    throw new ApiError(
      res.status,
      e?.code ?? "HTTP_" + res.status,
      e?.message ?? res.statusText,
      e?.request_id,
      e?.details,
    );
  }
  return data as T;
}

export const qk = {
  summary: ["summary"] as const,
};

export type Stage = "saved" | "applied" | "interview" | "offer" | "rejected" | "ruled_out";

export interface TrackedJob {
  job_id: number;
  employer_id: number;
  employer_name: string;
  title: string;
  location: string | null;
  url: string;
  decision: Stage;
  note: string | null;
  follow_up_on: string | null;
  is_live: boolean;
  expires_at: string | null;
  closed_at: string | null;
  days_left: number | null;
  stage_changed_at: string;
  history: { stage: Stage; at: string }[];
  contacts: Contact[];
  interviews: Interview[];
  checklist: ChecklistItem[];
}
export interface Contact {
  name: string;
  role: string | null;
  email: string | null;
  phone: string | null;
}
export interface Interview {
  at: string;
  kind: string;
  notes: string | null;
}
export interface ChecklistItem {
  text: string;
  done: boolean;
}
export interface TrackerResponse {
  generated_at: string;
  stages: Stage[];
  items: TrackedJob[];
}

export interface DigestJob {
  job_id: number;
  employer_name: string;
  title: string;
  location: string | null;
  url: string;
  is_kenya: boolean;
  role_match: boolean;
  expires_at: string | null;
  days_left: number | null;
  stage: Stage | null;
  follow_up_on: string | null;
  first_seen_at: string | null;
  days_in_stage: number | null;
}
export interface DigestInterview {
  job_id: number;
  title: string;
  employer_name: string;
  url: string;
  at: string;
  kind: string;
}
export interface Digest {
  generated_at: string;
  since: string;
  previous_visit_at: string | null;
  new_total: number;
  new_jobs: DigestJob[];
  closing_soon: DigestJob[];
  follow_ups: DigestJob[];
  stale_applications: DigestJob[];
  upcoming_interviews: DigestInterview[];
  gone: DigestJob[];
}

export interface JobHistory {
  job_id: number;
  changes: {
    changed_at: string;
    fields: { field: string; before: string | null; after: string | null }[];
    description_diff: { op: "+" | "-" | " "; text: string }[];
  }[];
}

export interface Trends {
  weeks: string[];
  new_per_week: number[];
  closed_per_week: number[];
  employers: {
    employer_id: number;
    employer_name: string;
    total: number;
    new_per_week: number[];
  }[];
}
export interface TimeToClose {
  employer_id: number;
  employer_name: string;
  closed_jobs: number;
  median_days: number;
}

export interface SavedSearch {
  id: number;
  page: "jobs" | "hunt";
  name: string;
  params: Record<string, unknown>;
  created_at: string;
}

export interface Discovery {
  url: string;
  detected: boolean;
  ats_type: AtsType | null;
  ats_identifier: string | null;
  matched_url: string | null;
  selector_config: Record<string, unknown> | null;
  suggested_name: string;
  suggested_slug: string;
  verified: boolean;
  jobs_found: number | null;
  sample_titles: string[];
  already_tracked_as: string | null;
  notes: string[];
}

export interface EmployerHealth {
  employer_id: number;
  employer_name: string;
  employer_slug: string;
  ats_type: AtsType;
  health: "healthy" | "failing" | "empty" | "never_run";
  consecutive_failures: number;
  last_run_at: string | null;
  last_success_at: string | null;
  last_error: string | null;
  open_jobs: number;
  recent: { status: "success" | "failed"; jobs_found: number; run_started_at: string }[];
  suggestion: string | null;
}

export interface SourceTest {
  ok: boolean;
  jobs_found: number;
  skipped_old: number;
  sample_titles: string[];
  error: string | null;
  suggestion: string | null;
  duration_ms: number;
}

export interface SkillCount {
  skill: string;
  count: number;
  required_count: number;
  advantage_count: number;
  share: number;
}
export interface SkillsSummary {
  from: string;
  to: string;
  scope: "all" | "roles";
  jobs_considered: number;
  jobs_without_description: number;
  items: SkillCount[];
}

export interface WeekStats {
  saved: number;
  applied: number;
  interviews: number;
  offers: number;
  rejected: number;
  new_matches: number;
}
export interface WeeklyReview {
  week_start: string;
  this_week: WeekStats;
  last_week: WeekStats;
}

export interface AppNotification {
  id: number;
  kind: "matches" | "source" | "test" | "info";
  title: string;
  body: string;
  link: string | null;
  created_at: string;
  read: boolean;
}
export interface NotificationList {
  unread: number;
  items: AppNotification[];
}

export type CheckStatus = "ok" | "warn" | "error" | "off";
export interface HealthCheck {
  id: string;
  name: string;
  status: CheckStatus;
  summary: string;
  detail: string | null;
  latency_ms: number | null;
  facts: Record<string, string>;
}
export interface SystemHealth {
  generated_at: string;
  overall: "ok" | "degraded" | "down";
  version: string;
  uptime_seconds: number;
  checks: HealthCheck[];
}
