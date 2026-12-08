import { createFileRoute } from "@tanstack/react-router";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, CheckCircle2, MinusCircle, RefreshCw, XCircle } from "lucide-react";
import { toast } from "sonner";
import {
  api,
  ApiError,
  useSettings,
  type CheckStatus,
  type HealthCheck,
  type SystemHealth,
} from "@/lib/api";
import { Badge, Button, Card, ErrorBox, PageHeader, Skeleton, StatCard } from "@/components/kit";
import { ago } from "@/lib/format";
import { cn } from "@/lib/utils";

export const Route = createFileRoute("/system")({
  head: () => ({
    meta: [
      { title: "System health — Job Radar" },
      {
        name: "description",
        content: "Is the database, scanning, e-mail and every source working?",
      },
    ],
  }),
  component: SystemPage,
});

const STATUS: Record<
  CheckStatus,
  {
    label: string;
    tone: "success" | "warning" | "danger" | "neutral";
    icon: typeof CheckCircle2;
    color: string;
  }
> = {
  ok: { label: "Working", tone: "success", icon: CheckCircle2, color: "text-success" },
  warn: { label: "Needs attention", tone: "warning", icon: AlertTriangle, color: "text-warning" },
  error: { label: "Failing", tone: "danger", icon: XCircle, color: "text-destructive" },
  off: { label: "Off", tone: "neutral", icon: MinusCircle, color: "text-muted-foreground" },
};

const uptime = (s: number) =>
  s >= 86400
    ? `${Math.floor(s / 86400)}d ${Math.floor((s % 86400) / 3600)}h`
    : `${Math.floor(s / 3600)}h ${Math.floor((s % 3600) / 60)}m`;

function SystemPage() {
  const { baseUrl } = useSettings();
  const qc = useQueryClient();
  const key = ["system-health", baseUrl];
  const q = useQuery({
    queryKey: key,
    queryFn: () => api<SystemHealth>("/api/v1/system/health"),
    // While the e-mail probe is still running in the background, look again soon.
    refetchInterval: (query) =>
      query.state.data?.checks.some((c) => c.summary.startsWith("Checking")) ? 4000 : 60_000,
  });
  // "Re-check now" also forces a fresh e-mail login instead of the one-minute cache.
  const recheck = useMutation({
    mutationFn: () => api<SystemHealth>("/api/v1/system/health", { query: { refresh: true } }),
    onSuccess: (d) => qc.setQueryData(key, d),
    onError: (e) => toast.error(e instanceof ApiError ? e.message : String(e)),
  });
  const test = useMutation({
    mutationFn: () =>
      api<{ results: { channel: string; ok: boolean; detail: string }[] }>(
        "/api/v1/notifications/test",
        { method: "POST" },
      ),
    onSuccess: (r) => {
      qc.invalidateQueries({ queryKey: ["notifications"] });
      r.results
        .filter((x) => x.channel !== "app")
        .forEach((x) =>
          x.ok
            ? toast.success(`${x.channel}: ${x.detail}`)
            : toast.error(`${x.channel}: ${x.detail}`),
        );
      if (r.results.every((x) => x.channel === "app")) toast.message("Test added to the bell");
    },
    onError: (e) => toast.error(e instanceof ApiError ? e.message : String(e)),
  });

  const d = q.data;
  const problems = d?.checks.filter((c) => c.status === "warn" || c.status === "error").length ?? 0;
  const count = (st: CheckStatus) => d?.checks.filter((c) => c.status === st).length ?? 0;

  return (
    <>
      <PageHeader
        title="System health"
        sub={
          d ? `Checked ${ago(d.generated_at)} · refreshes every minute` : "Is everything working?"
        }
        action={
          <Button onClick={() => recheck.mutate()} disabled={recheck.isPending}>
            <RefreshCw className={recheck.isPending ? "animate-spin" : ""} />
            {recheck.isPending ? "Checking…" : "Re-check now"}
          </Button>
        }
      />

      {q.isError ? (
        <Card>
          <ErrorBox error={q.error} onRetry={() => q.refetch()} />
        </Card>
      ) : q.isLoading || !d ? (
        <div className="grid gap-4 md:grid-cols-2">
          {[0, 1, 2, 3].map((i) => (
            <Skeleton key={i} className="h-36" />
          ))}
        </div>
      ) : (
        <>
          <div
            role={d.overall === "ok" ? undefined : "alert"}
            className={cn(
              "mb-6 flex flex-wrap items-center gap-4 rounded-xl border p-4 text-sm",
              d.overall === "ok" && "border-success/25 bg-success-tint",
              d.overall === "down" && "border-destructive/25 bg-danger-tint",
              d.overall === "degraded" && "border-warning/25 bg-warning-tint",
            )}
          >
            {d.overall === "ok" ? (
              <CheckCircle2 className="size-[18px] shrink-0 text-success" strokeWidth={1.75} />
            ) : d.overall === "down" ? (
              <XCircle className="size-[18px] shrink-0 text-destructive" strokeWidth={1.75} />
            ) : (
              <AlertTriangle className="size-[18px] shrink-0 text-warning" strokeWidth={1.75} />
            )}
            <div className="min-w-0 flex-1">
              <p className="text-base font-semibold">
                {d.overall === "ok"
                  ? "Everything is working"
                  : d.overall === "down"
                    ? "The database is not reachable"
                    : `${problems} thing${problems === 1 ? "" : "s"} need${problems === 1 ? "s" : ""} attention`}
              </p>
              <p className="text-muted-foreground">
                Job Radar {d.version} · API up for {uptime(d.uptime_seconds)}
              </p>
            </div>
          </div>

          <div className="mb-6 grid grid-cols-2 gap-3 lg:grid-cols-4">
            <StatCard
              label="Working"
              value={count("ok")}
              hint={`of ${d.checks.length} checks`}
              tone="success"
            />
            <StatCard
              label="Needs attention"
              value={count("warn")}
              hint="worth a look, not broken"
              tone={count("warn") > 0 ? "warning" : "neutral"}
            />
            <StatCard
              label="Failing"
              value={count("error")}
              hint="not working right now"
              tone={count("error") > 0 ? "danger" : "neutral"}
            />
            <StatCard label="Off" value={count("off")} hint="switched off by you" tone="neutral" />
          </div>

          <div className="grid items-start gap-4 md:grid-cols-2">
            {d.checks.map((c) => (
              <CheckCard
                key={c.id}
                check={c}
                action={
                  c.id === "smtp" && c.status !== "off" ? (
                    <Button size="sm" onClick={() => test.mutate()} disabled={test.isPending}>
                      Send a test notification
                    </Button>
                  ) : undefined
                }
              />
            ))}
          </div>
        </>
      )}
    </>
  );
}

function CheckCard({ check: c, action }: { check: HealthCheck; action?: React.ReactNode }) {
  const s = STATUS[c.status];
  const Icon = s.icon;
  return (
    <Card className="p-5">
      <div className="flex items-start gap-3">
        <Icon className={cn("mt-0.5 size-5 shrink-0", s.color)} aria-hidden />
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="font-semibold">{c.name}</h2>
            <Badge tone={s.tone} dot>
              {s.label}
            </Badge>
          </div>
          <p className="mt-1 text-sm">{c.summary}</p>
          {c.detail && (
            <p
              className={cn(
                "mt-1.5 text-xs",
                c.status === "error" ? "text-destructive" : "text-muted-foreground",
              )}
            >
              {c.detail}
            </p>
          )}
        </div>
      </div>
      {Object.keys(c.facts).length > 0 && (
        <dl className="mt-4 border-t border-border pt-1 text-[13px]">
          {Object.entries(c.facts).map(([k, v]) => (
            <div
              key={k}
              className="grid grid-cols-[8rem_minmax(0,1fr)] items-baseline gap-x-3 border-b border-border/60 py-1.5 last:border-b-0"
            >
              <dt className="text-[12px] text-muted-foreground">{k}</dt>
              <dd className="min-w-0 text-right font-mono text-xs [overflow-wrap:anywhere]">{v}</dd>
            </div>
          ))}
        </dl>
      )}
      {action && <div className="mt-4">{action}</div>}
    </Card>
  );
}
