import { useQuery } from "@tanstack/react-query";
import { api, ApiError, getSettings, useSettings } from "@/lib/api";

export interface PrivacyFlag {
  kind: string;
  label: string;
  severity: "high" | "medium";
  source: "advert" | "employer";
  snippet: string;
}
export interface JobPrivacy {
  job_id: number;
  flags: PrivacyFlag[];
}

export interface QuestionEvidence {
  cv_line: string;
  similarity: number;
  label: "direct" | "transferable" | "missing";
}
export interface InterviewQuestion {
  question: string;
  checks: string;
  evidence: QuestionEvidence | null;
}
export interface InterviewGap {
  requirement: string;
  kind: "mandatory" | "desirable";
  status: string;
}
export interface InterviewPrep {
  job_id: number;
  state: "missing" | "ready" | "stale" | "failed";
  created_at: string | null;
  chat_model: string | null;
  error: string | null;
  questions: InterviewQuestion[];
  gaps: InterviewGap[];
  analysed: boolean;
}

export interface FunnelStage {
  stage: "applied" | "interview" | "offer";
  count: number;
  rate_from_previous: number | null;
}
export interface EmployerOutcome {
  employer_id: number;
  employer_name: string;
  applications: number;
  interviews: number;
  offers: number;
  rejections: number;
  waiting: number;
  median_days_to_response: number | null;
}
export interface Funnel {
  applications: number;
  stages: FunnelStage[];
  rejected: number;
  waiting: number;
  median_days_to_response: number | null;
  saved: number;
  ruled_out: number;
  by_employer: EmployerOutcome[];
  weekly: { week_start: string; applications: number }[];
}

export function useJobPrivacy(jobId: number) {
  const { baseUrl } = useSettings();
  return useQuery({
    queryKey: ["job-privacy", baseUrl, jobId],
    queryFn: () => api<JobPrivacy>(`/api/v1/jobs/${jobId}/privacy`),
    staleTime: 60_000,
  });
}

export function useInterviewPrep(jobId: number) {
  const { baseUrl } = useSettings();
  return useQuery({
    queryKey: ["interview-prep", baseUrl, jobId],
    queryFn: () => api<InterviewPrep>(`/api/v1/apply/jobs/${jobId}/interview-prep`),
  });
}

export function useFunnel() {
  const { baseUrl } = useSettings();
  return useQuery({
    queryKey: ["funnel", baseUrl],
    queryFn: () => api<Funnel>("/api/v1/stats/funnel"),
  });
}

export interface Downloaded {
  filename: string;
  /** For a cover letter: "model" or "template"; for a CV: "embeddings" or "keywords". */
  how: string | null;
  notes: string | null;
}

/** Fetches a PDF from the API and saves it through the browser's download. */
export async function downloadPdf(
  path: string,
  method: "GET" | "POST",
  query: Record<string, string | boolean> = {},
): Promise<Downloaded> {
  const { baseUrl, apiKey } = getSettings();
  const url = new URL(baseUrl + path);
  Object.entries(query).forEach(([k, v]) => {
    if (v !== "") url.searchParams.set(k, String(v));
  });
  const headers: Record<string, string> = {};
  if (apiKey) headers["X-API-Key"] = apiKey;
  let res: Response;
  try {
    res = await fetch(url, { method, headers });
  } catch {
    throw new ApiError(0, "NETWORK", "Can't reach the API.");
  }
  if (!res.ok) {
    const data = await res.json().catch(() => null);
    const e = data?.error;
    throw new ApiError(res.status, e?.code ?? "HTTP_" + res.status, e?.message ?? res.statusText);
  }
  const disposition = res.headers.get("Content-Disposition") ?? "";
  const filename = /filename="?([^";]+)"?/.exec(disposition)?.[1] ?? "document.pdf";
  const blob = await res.blob();
  const link = document.createElement("a");
  link.href = URL.createObjectURL(blob);
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(link.href), 10_000);
  return {
    filename,
    how: res.headers.get("X-Letter-Source") ?? res.headers.get("X-Ordering"),
    notes: res.headers.get("X-Letter-Notes") || null,
  };
}

export interface Discovery {
  url: string;
  detected: boolean;
  ats_type: string | null;
  ats_identifier: string | null;
  suggested_name: string;
  verified: boolean;
  jobs_found: number | null;
  sample_titles: string[];
  already_tracked_as: string | null;
  notes: string[];
}
export interface EmployerSuggestion {
  id: number;
  careers_url: string;
  name: string | null;
  note: string | null;
  source: "manual" | "advert";
  status: "new" | "accepted" | "dismissed";
  discovery: Discovery | null;
  employer_id: number | null;
  created_at: string;
}

export function useSuggestions() {
  const { baseUrl } = useSettings();
  return useQuery({
    queryKey: ["employer-suggestions", baseUrl],
    queryFn: () =>
      api<{ items: EmployerSuggestion[] }>("/api/v1/employers/suggestions", {
        query: { status: "new" },
      }),
  });
}
