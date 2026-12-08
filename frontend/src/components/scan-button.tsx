import { useEffect, useRef, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { RefreshCw } from "lucide-react";
import { api, ApiError, useSettings, type IngestionRun, type Page } from "@/lib/api";
import { cn } from "@/lib/utils";

const mmss = (ms: number) => {
  const s = Math.floor(ms / 1000);
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
};

/** Starts a full scan from anywhere, shows progress, and says what changed when it ends. */
export function ScanButton({ className }: { className?: string }) {
  const { baseUrl } = useSettings();
  const qc = useQueryClient();
  const [runId, setRunId] = useState<number | null>(null);
  const [starting, setStarting] = useState(false);
  const startedAt = useRef<number>(Date.now());
  const [, tick] = useState(0);

  // A scan started elsewhere (Ingestion page, CLI, catch-up) is picked up too.
  useEffect(() => {
    let live = true;
    api<Page<IngestionRun>>("/api/v1/ingestion/runs", { query: { limit: 1 } })
      .then((p) => {
        const latest = p.items[0];
        if (live && latest && !latest.finished_at) {
          startedAt.current = new Date(latest.started_at).getTime();
          setRunId(latest.id);
        }
      })
      .catch(() => undefined);
    return () => {
      live = false;
    };
  }, [baseUrl]);

  const run = useQuery({
    queryKey: ["scan-run", baseUrl, runId],
    queryFn: () => api<IngestionRun>(`/api/v1/ingestion/runs/${runId}`),
    enabled: runId !== null,
    refetchInterval: 2000,
  });

  useEffect(() => {
    if (runId === null) return;
    const id = setInterval(() => tick((n) => n + 1), 1000);
    return () => clearInterval(id);
  }, [runId]);

  useEffect(() => {
    const r = run.data;
    if (!r || !r.finished_at) return;
    setRunId(null);
    const summary = `${r.jobs_new} new, ${r.jobs_closed} closed · ${r.employers_attempted} employers${
      r.employers_failed ? `, ${r.employers_failed} failed` : ""
    }`;
    if (r.status === "success") toast.success(`Scan finished: ${summary}`);
    else if (r.status === "partial") toast.warning(`Scan finished with problems: ${summary}`);
    else toast.error(`Scan failed: ${summary}`);
    qc.invalidateQueries();
  }, [run.data, qc]);

  const start = async () => {
    setStarting(true);
    try {
      const r = await api<IngestionRun>("/api/v1/ingestion/runs", { method: "POST" });
      startedAt.current = Date.now();
      setRunId(r.id);
      toast.message("Scan started");
    } catch (e) {
      if (e instanceof ApiError && e.status === 409) {
        toast.message("A scan is already running");
        const p = await api<Page<IngestionRun>>("/api/v1/ingestion/runs", { query: { limit: 1 } });
        if (p.items[0]) setRunId(p.items[0].id);
      } else toast.error(e instanceof ApiError ? `${e.code}: ${e.message}` : String(e));
    } finally {
      setStarting(false);
    }
  };

  const running = runId !== null;
  return (
    <button
      type="button"
      onClick={start}
      disabled={running || starting}
      aria-live="polite"
      className={cn(
        "inline-flex h-9 w-full items-center justify-center gap-2 rounded-md border border-primary/40 bg-primary/10 px-3 text-sm font-medium text-primary transition-colors hover:bg-primary/20 disabled:cursor-wait disabled:opacity-80 [&_svg]:size-4",
        className,
      )}
    >
      <RefreshCw className={running || starting ? "animate-spin" : ""} />
      {running ? `Scanning… ${mmss(Date.now() - startedAt.current)}` : "Scan now"}
    </button>
  );
}
