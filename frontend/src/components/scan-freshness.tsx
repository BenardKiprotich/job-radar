import { useEffect, useRef } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { AlertTriangle, Loader2, RefreshCw } from "lucide-react";
import { api, ApiError, useSettings, type IngestionRun, type Page, type Summary } from "@/lib/api";
import { Button } from "@/components/kit";
import { ago } from "@/lib/format";

interface PreferencesLite {
  scan_stale_after_hours: number;
}

/** Warns when data may be old and offers a one-click scan. No scheduler involved. */
export function ScanFreshnessBanner() {
  const { baseUrl } = useSettings();
  const qc = useQueryClient();

  const summary = useQuery({
    queryKey: ["summary", baseUrl],
    queryFn: () => api<Summary>("/api/v1/stats/summary"),
    retry: 0,
  });
  const prefs = useQuery({
    queryKey: ["preferences", baseUrl],
    queryFn: () => api<PreferencesLite>("/api/v1/preferences"),
    retry: 0,
  });
  const latest = useQuery({
    queryKey: ["runs-latest", baseUrl],
    queryFn: () => api<Page<IngestionRun>>("/api/v1/ingestion/runs", { query: { limit: 1 } }),
    retry: 0,
    refetchInterval: (q) => (q.state.data?.items[0]?.status === "running" ? 4000 : 60_000),
  });

  const running = latest.data?.items[0]?.status === "running";
  const wasRunning = useRef(false);
  useEffect(() => {
    // a scan just finished: every list and count may have changed
    if (wasRunning.current && !running) qc.invalidateQueries();
    wasRunning.current = running;
  }, [running, qc]);

  const start = useMutation({
    mutationFn: () => api<IngestionRun>("/api/v1/ingestion/runs", { method: "POST" }),
    onSuccess: () => {
      toast.success("Scan started");
      qc.invalidateQueries({ queryKey: ["runs-latest"] });
    },
    onError: (e) => toast.error(e instanceof ApiError ? `${e.code}: ${e.message}` : String(e)),
  });

  if (!summary.data) return null; // loading, or the API is down (the sidebar already says so)

  if (running) {
    return (
      <div
        role="status"
        className="mb-6 flex items-center gap-2 rounded-lg border border-primary/40 bg-primary/10 px-4 py-2.5 text-sm"
      >
        <Loader2 className="size-4 animate-spin" />
        Scan in progress… lists refresh when it finishes.
      </div>
    );
  }

  const last = summary.data.last_successful_run_at;
  const limit = prefs.data?.scan_stale_after_hours ?? 24;
  const ageHours = last ? (Date.now() - new Date(last).getTime()) / 36e5 : Infinity;
  if (ageHours <= limit) return null;

  return (
    <div
      role="alert"
      className="mb-6 flex flex-wrap items-center justify-between gap-3 rounded-lg border border-warning/50 bg-warning/10 px-4 py-2.5 text-sm"
    >
      <span className="flex items-center gap-2">
        <AlertTriangle className="size-4 shrink-0 text-warning" />
        {last
          ? `Last successful scan was ${ago(last)}. Jobs shown may be out of date.`
          : "No scan has completed yet, so there is no data."}
      </span>
      <Button size="sm" variant="primary" disabled={start.isPending} onClick={() => start.mutate()}>
        <RefreshCw className={start.isPending ? "animate-spin" : ""} />
        Run scan now
      </Button>
    </div>
  );
}
