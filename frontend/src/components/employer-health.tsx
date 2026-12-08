import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { PauseCircle, PlayCircle } from "lucide-react";
import { toast } from "sonner";
import { api, ApiError, useSettings, type EmployerHealth, type SourceTest } from "@/lib/api";
import {
  Badge,
  Button,
  Card,
  CardHeader,
  ErrorBox,
  Input,
  Skeleton,
  TH,
  TR,
} from "@/components/kit";
import { useConfirm } from "@/components/confirm-dialog";
import { ago, fmt } from "@/lib/format";

const TONE = {
  healthy: "success",
  failing: "danger",
  empty: "warning",
  never_run: "neutral",
} as const;
const LABEL = {
  healthy: "healthy",
  failing: "failing",
  empty: "returned nothing",
  never_run: "never run",
} as const;

/** Tiny bar chart of jobs found per run; failed runs are drawn as red stubs. */
function Trend({ recent }: { recent: EmployerHealth["recent"] }) {
  if (!recent.length) return <span className="text-muted-foreground">—</span>;
  const max = Math.max(1, ...recent.map((r) => r.jobs_found));
  return (
    <div
      className="flex h-6 items-end gap-0.5"
      role="img"
      aria-label={`Jobs found in the last ${recent.length} runs: ${recent.map((r) => r.jobs_found).join(", ")}`}
    >
      {recent.map((r, i) => (
        <span
          key={i}
          title={`${fmt(r.run_started_at)} · ${r.status === "failed" ? "failed" : r.jobs_found + " jobs"}`}
          className={`w-1.5 rounded-sm ${r.status === "failed" ? "bg-destructive" : "bg-primary/70"}`}
          style={{
            height: r.status === "failed" ? "3px" : `${Math.max(12, (r.jobs_found / max) * 100)}%`,
          }}
        />
      ))}
    </div>
  );
}

export function EmployerHealthCard() {
  const { baseUrl } = useSettings();
  const qc = useQueryClient();
  const confirm = useConfirm();
  const [testing, setTesting] = useState<number | null>(null);
  const test = (r: EmployerHealth) => {
    setTesting(r.employer_id);
    const run = api<SourceTest>(`/api/v1/ingestion/employers/${r.employer_id}/test`, {
      method: "POST",
    }).finally(() => setTesting(null));
    toast.promise(run, {
      loading: `Testing ${r.employer_name}… (slow sites can take a minute)`,
      success: (t) =>
        t.ok
          ? `${r.employer_name}: ${t.jobs_found} posting${t.jobs_found === 1 ? "" : "s"} found${
              t.sample_titles.length ? `, e.g. ${t.sample_titles.slice(0, 2).join(", ")}` : ""
            }${t.skipped_old ? ` (${t.skipped_old} old with no closing date skipped)` : ""}${
              t.jobs_found === 0 && t.suggestion ? `. ${t.suggestion}` : ""
            }`
          : `${r.employer_name} failed: ${t.error}. ${t.suggestion ?? ""}`,
      error: (e) => (e instanceof ApiError ? e.message : String(e)),
    });
  };
  const pause = useMutation({
    mutationFn: (r: EmployerHealth) =>
      api(`/api/v1/employers/${r.employer_id}`, { method: "PATCH", body: { is_active: false } }),
    onSuccess: (_d, r) => {
      toast.success(`${r.employer_name} paused. Turn it back on in Employers.`);
      qc.invalidateQueries({ queryKey: ["employer-health"] });
      qc.invalidateQueries({ queryKey: ["employers"] });
    },
    onError: (e) => toast.error(e instanceof ApiError ? e.message : String(e)),
  });
  const askPause = async (r: EmployerHealth) => {
    const ok = await confirm({
      title: `Pause ${r.employer_name}?`,
      description:
        "It will be skipped on every scan and its jobs stay as they are until you turn it back on in Employers.",
      confirmLabel: "Pause",
    });
    if (ok) pause.mutate(r);
  };
  const q = useQuery({
    queryKey: ["employer-health", baseUrl],
    queryFn: () => api<{ items: EmployerHealth[] }>("/api/v1/ingestion/employers/health"),
  });
  const all = q.data?.items ?? [];
  const [find, setFind] = useState("");
  const needle = find.trim().toLowerCase();
  const rows = needle
    ? all.filter((r) =>
        [r.employer_name, r.employer_slug, r.ats_type, LABEL[r.health], r.last_error ?? ""].some(
          (t) => t.toLowerCase().includes(needle),
        ),
      )
    : all;
  const problems = all.filter((r) => r.health === "failing" || r.health === "empty").length;

  return (
    <Card className="mb-4">
      <CardHeader
        title="Employer health"
        sub={
          q.data
            ? problems
              ? `${problems} of ${all.length} sources need attention — failing or returning nothing`
              : `All ${all.length} active sources are fetching normally`
            : "Is each source still being read successfully?"
        }
        action={
          <Input
            className="w-48"
            placeholder="Filter employers…"
            aria-label="Filter employers"
            value={find}
            onChange={(e) => setFind(e.target.value)}
          />
        }
      />
      {q.isLoading ? (
        <div className="space-y-2 p-4">
          {[0, 1, 2].map((i) => (
            <Skeleton key={i} className="h-8" />
          ))}
        </div>
      ) : q.isError ? (
        <ErrorBox error={q.error} onRetry={() => q.refetch()} />
      ) : (
        <div className="max-h-96 overflow-auto">
          <table className="w-full text-sm">
            <thead className="sticky top-0 bg-card">
              <tr className="border-b border-border">
                {[
                  "Employer",
                  "Status",
                  "Last fetched",
                  "Last success",
                  "Open",
                  "Recent runs",
                  "",
                ].map((h) => (
                  <th key={h} className={TH}>
                    {h}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="text-xs">
              {rows.map((r) => (
                <tr key={r.employer_id} className={TR}>
                  <td className="py-2.5 pl-5 pr-4">
                    <p className="font-medium text-foreground">{r.employer_name}</p>
                    <p className="font-mono text-[11px] text-muted-foreground">{r.ats_type}</p>
                    {r.last_error && (
                      <p className="mt-0.5 max-w-xs truncate text-destructive" title={r.last_error}>
                        {r.last_error}
                      </p>
                    )}
                    {r.suggestion && (
                      <p className="mt-0.5 max-w-md text-[12px] text-muted-foreground">
                        {r.suggestion}
                      </p>
                    )}
                  </td>
                  <td className="px-4 py-2.5">
                    <Badge tone={TONE[r.health]}>{LABEL[r.health]}</Badge>
                    {r.consecutive_failures > 1 && (
                      <span className="ml-2 text-destructive">
                        {r.consecutive_failures} in a row
                      </span>
                    )}
                  </td>
                  <td className="px-4 py-2.5 text-muted-foreground">
                    {r.last_run_at ? ago(r.last_run_at) : "—"}
                  </td>
                  <td className="px-4 py-2.5 text-muted-foreground">
                    {r.last_success_at ? ago(r.last_success_at) : "never"}
                  </td>
                  <td className="px-4 py-2.5 font-mono">{r.open_jobs}</td>
                  <td className="px-4 py-2.5">
                    <Trend recent={r.recent} />
                  </td>
                  <td className="whitespace-nowrap px-4 py-2.5 text-right">
                    <div className="flex justify-end gap-1.5">
                      <Button
                        size="sm"
                        disabled={testing !== null}
                        onClick={() => test(r)}
                        title="Fetch this source now and show what comes back (nothing is saved)"
                      >
                        <PlayCircle />
                        {testing === r.employer_id ? "Testing…" : "Test"}
                      </Button>
                      {r.health !== "healthy" && (
                        <Button
                          size="sm"
                          variant="ghost"
                          onClick={() => askPause(r)}
                          title="Stop scanning this employer until you turn it back on"
                        >
                          <PauseCircle />
                          Pause
                        </Button>
                      )}
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Card>
  );
}
