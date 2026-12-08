import { useQuery } from "@tanstack/react-query";
import {
  api,
  useSettings,
  type Digest,
  type EmployerHealth,
  type SystemHealth,
  type WeeklyReview,
} from "@/lib/api";

export interface NavCounts {
  /** New matching jobs this week. */
  hunt: number;
  /** Follow-ups due + applications waiting + interviews this week. */
  tracker: number;
  /** Sources that are failing right now. */
  ingestion: number;
  /** Health checks that are warning or failing. */
  system: number;
}

const OPTS = { staleTime: 60_000, refetchInterval: 5 * 60_000, retry: 0 } as const;

/** Small numbers shown next to sidebar entries: things that want attention. */
export function useNavCounts(): NavCounts {
  const { baseUrl } = useSettings();
  const digest = useQuery({
    queryKey: ["digest", baseUrl],
    queryFn: () => api<Digest>("/api/v1/digest"),
    ...OPTS,
  });
  const week = useQuery({
    queryKey: ["weekly-review", baseUrl],
    queryFn: () => api<WeeklyReview>("/api/v1/hunt/weekly-review"),
    ...OPTS,
  });
  const health = useQuery({
    queryKey: ["employer-health", baseUrl],
    queryFn: () => api<{ items: EmployerHealth[] }>("/api/v1/ingestion/employers/health"),
    ...OPTS,
  });
  const system = useQuery({
    queryKey: ["system-health", baseUrl],
    queryFn: () => api<SystemHealth>("/api/v1/system/health"),
    ...OPTS,
  });
  const d = digest.data;
  return {
    hunt: week.data?.this_week.new_matches ?? 0,
    tracker: d
      ? d.follow_ups.length + d.stale_applications.length + d.upcoming_interviews.length
      : 0,
    ingestion: health.data?.items.filter((e) => e.health === "failing").length ?? 0,
    system:
      system.data?.checks.filter((k) => k.status === "warn" || k.status === "error").length ?? 0,
  };
}
