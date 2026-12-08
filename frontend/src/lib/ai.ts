import { useQuery } from "@tanstack/react-query";
import { api, ApiError, getSettings, useSettings } from "@/lib/api";

export type Eligibility = "met" | "partly_met" | "not_met" | "unverified";

export interface Evidence {
  label: "direct" | "transferable" | "missing";
  similarity: number;
  cv_line: string | null;
}
export interface RequirementResult {
  text: string;
  kind: "mandatory" | "desirable";
  category: "experience" | "education" | "certification" | "skill" | "other";
  skill: string | null;
  years: number | null;
  status: Eligibility;
  detail: string;
  months: number | null;
  evidence: Evidence | null;
}
export interface StatusCounts {
  met: number;
  partly_met: number;
  not_met: number;
  unverified: number;
}
export interface JobAiAnalysis {
  job_id: number;
  state: "ready" | "stale" | "missing" | "failed";
  analysed_at: string | null;
  chat_model: string | null;
  embed_model: string | null;
  error: string | null;
  experience_years: number | null;
  degree: string | null;
  requirements: RequirementResult[];
  summary: { mandatory: StatusCounts; desirable: StatusCounts };
  facts_filled: boolean;
}
export interface AiStatus {
  enabled: boolean;
  reachable: boolean;
  ollama_url: string;
  chat_model: string;
  embed_model: string;
  chat_model_ready: boolean;
  embed_model_ready: boolean;
  installed: string[];
  message: string | null;
  analysed: number;
}
export interface AiSettings {
  enabled: boolean;
  ollama_url: string;
  chat_model: string;
  embed_model: string;
}
export interface FactJob {
  employer: string;
  title: string;
  start: string;
  end: string | null;
  technologies: string[];
  domains: string[];
}
export interface Facts {
  degree: string | null;
  certifications: string[];
  jobs: FactJob[];
}
export interface BulkStatus {
  running: boolean;
  total: number;
  done: number;
  failed: number;
}
export interface ChatMessage {
  role: "user" | "assistant";
  content: string;
}

export function useAiStatus(enabled = true) {
  const { baseUrl } = useSettings();
  return useQuery({
    queryKey: ["ai-status", baseUrl],
    queryFn: () => api<AiStatus>("/api/v1/ai/status"),
    enabled,
    staleTime: 15_000,
    retry: 0,
  });
}

export function useJobAi(jobId: number | null) {
  const { baseUrl } = useSettings();
  return useQuery({
    queryKey: ["job-ai", baseUrl, jobId],
    queryFn: () => api<JobAiAnalysis>(`/api/v1/ai/jobs/${jobId}`),
    enabled: jobId !== null,
  });
}

/** Streams the assistant's answer as it is written. `onText` gets the whole answer so far. */
export async function streamChat(
  messages: ChatMessage[],
  jobId: number | null,
  onText: (answer: string) => void,
  signal?: AbortSignal,
): Promise<void> {
  const { baseUrl, apiKey } = getSettings();
  const headers: Record<string, string> = { "Content-Type": "application/json" };
  if (apiKey) headers["X-API-Key"] = apiKey;
  let res: Response;
  try {
    res = await fetch(baseUrl + "/api/v1/ai/chat", {
      method: "POST",
      headers,
      body: JSON.stringify({ messages, job_id: jobId }),
      signal: signal ?? null,
    });
  } catch (e) {
    if (e instanceof DOMException && e.name === "AbortError") return;
    throw new ApiError(0, "NETWORK", "Can't reach the API.");
  }
  if (!res.ok || !res.body) {
    const data = await res.json().catch(() => null);
    throw new ApiError(
      res.status,
      data?.error?.code ?? "HTTP_" + res.status,
      data?.error?.message ?? res.statusText,
    );
  }
  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let answer = "";
  try {
    for (;;) {
      const { done, value } = await reader.read();
      if (done) break;
      answer += decoder.decode(value, { stream: true });
      onText(answer);
    }
  } catch (e) {
    if (!(e instanceof DOMException && e.name === "AbortError")) throw e;
  }
}

export const STATUS_LABEL: Record<Eligibility, string> = {
  met: "Met",
  partly_met: "Partly met",
  not_met: "Not met",
  unverified: "Can't check",
};
export const STATUS_TONE: Record<Eligibility, "success" | "warning" | "danger" | "neutral"> = {
  met: "success",
  partly_met: "warning",
  not_met: "danger",
  unverified: "neutral",
};
