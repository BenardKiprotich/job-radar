import { createFileRoute, Link } from "@tanstack/react-router";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { toast } from "sonner";
import { CalendarDays, Download, ExternalLink, Trash2 } from "lucide-react";
import {
  api,
  ApiError,
  getSettings,
  useSettings,
  type Stage,
  type TrackedJob,
  type TrackerResponse,
} from "@/lib/api";
import {
  Badge,
  Button,
  Card,
  Empty,
  ErrorBox,
  Input,
  CardHeader,
  PageHeader,
  Select,
  Skeleton,
  StatCard,
  buttonVariants,
} from "@/components/kit";
import { ApplicationsExport } from "@/components/applications-export";
import { TrackerDetails } from "@/components/tracker-details";
import { useConfirm } from "@/components/confirm-dialog";
import { cn } from "@/lib/utils";
import { ago, daysUntil, fmtDay } from "@/lib/format";

export const Route = createFileRoute("/tracker")({
  head: () => ({
    meta: [
      { title: "Tracker — Job Radar" },
      {
        name: "description",
        content: "Follow every application from saved to offer.",
      },
      { property: "og:title", content: "Tracker — Job Radar" },
      {
        property: "og:description",
        content: "Follow every application from saved to offer.",
      },
    ],
  }),
  component: TrackerPage,
});

const LABEL: Record<Stage, string> = {
  saved: "Saved",
  applied: "Applied",
  interview: "Interview",
  offer: "Offer",
  rejected: "Rejected",
  ruled_out: "Ruled out",
};
const TONE: Record<Stage, "neutral" | "primary" | "success" | "warning" | "danger"> = {
  saved: "neutral",
  applied: "primary",
  interview: "warning",
  offer: "success",
  rejected: "danger",
  ruled_out: "danger",
};
const COLUMN_BAR: Record<Stage, string> = {
  saved: "border-t-info",
  applied: "border-t-primary",
  interview: "border-t-warning",
  offer: "border-t-success",
  rejected: "border-t-destructive",
  ruled_out: "border-t-border",
};
const errMsg = (e: unknown) => (e instanceof ApiError ? `${e.code}: ${e.message}` : String(e));

function TrackerPage() {
  const confirm = useConfirm();
  const { baseUrl } = useSettings();
  const qc = useQueryClient();
  const q = useQuery({
    queryKey: ["tracker", baseUrl],
    queryFn: () => api<TrackerResponse>("/api/v1/hunt/tracker"),
  });

  const update = useMutation({
    mutationFn: (v: {
      job: TrackedJob;
      patch: Partial<
        Pick<
          TrackedJob,
          "decision" | "note" | "follow_up_on" | "contacts" | "interviews" | "checklist"
        >
      >;
    }) =>
      api("/api/v1/hunt/decisions", {
        method: "PUT",
        body: {
          job_id: v.job.job_id,
          decision: v.patch.decision ?? v.job.decision,
          note: "note" in v.patch ? v.patch.note : v.job.note,
          follow_up_on: "follow_up_on" in v.patch ? v.patch.follow_up_on : v.job.follow_up_on,
          // details are only sent when changed: leaving them out keeps what is stored
          ...(v.patch.contacts && { contacts: v.patch.contacts }),
          ...(v.patch.interviews && { interviews: v.patch.interviews }),
          ...(v.patch.checklist && { checklist: v.patch.checklist }),
        },
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["tracker"] });
      qc.invalidateQueries({ queryKey: ["hunt"] });
      qc.invalidateQueries({ queryKey: ["digest"] });
    },
    onError: (e) => toast.error(errMsg(e)),
  });
  const remove = useMutation({
    mutationFn: (job: TrackedJob) =>
      api(`/api/v1/hunt/decisions/${job.job_id}`, { method: "DELETE" }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["tracker"] });
      qc.invalidateQueries({ queryKey: ["hunt"] });
    },
    onError: (e) => toast.error(errMsg(e)),
  });

  const stages = (q.data?.stages ?? []) as Stage[];
  const items = q.data?.items ?? [];
  const calendarUrl = `${getSettings().baseUrl}/api/v1/hunt/calendar.ics`;

  return (
    <>
      <PageHeader
        title="Tracker"
        sub={
          q.data
            ? `${items.length} job${items.length === 1 ? "" : "s"} in your pipeline`
            : "Every job you saved or applied to"
        }
        action={
          <div className="flex flex-wrap items-center justify-end gap-2">
            <ApplicationsExport />
            <a
              href={calendarUrl}
              className={buttonVariants({ variant: "secondary" })}
              title="Downloads a file you can import into Google Calendar, Outlook or Apple Calendar"
            >
              <Download />
              Calendar (.ics)
            </a>
          </div>
        }
      />
      {q.data && <PipelineStats items={items} />}
      {q.data && <Agenda items={items} />}
      {q.isLoading ? (
        <div className="grid gap-4 lg:grid-cols-5">
          {[0, 1, 2, 3, 4].map((i) => (
            <Skeleton key={i} className="h-48" />
          ))}
        </div>
      ) : q.isError ? (
        <Card>
          <ErrorBox error={q.error} onRetry={() => q.refetch()} />
        </Card>
      ) : items.length === 0 ? (
        <Card>
          <Empty title="Nothing tracked yet">
            Save or mark a job as applied on “My hunt” and it shows up here.
          </Empty>
        </Card>
      ) : (
        <div className="grid items-start gap-4 md:grid-cols-2 xl:grid-cols-3 2xl:grid-cols-5">
          {stages.map((stage) => {
            const col = items.filter((j) => j.decision === stage);
            return (
              <section
                key={stage}
                aria-label={LABEL[stage]}
                className={cn(
                  "min-w-0 rounded-xl border border-t-4 border-border bg-muted/30 p-3",
                  COLUMN_BAR[stage],
                )}
              >
                <h2 className="mb-3 flex items-center justify-between px-1">
                  <span className="eyebrow">{LABEL[stage]}</span>
                  <span className="rounded-full bg-muted px-2 text-[11px] tabular-nums text-muted-foreground">
                    {col.length}
                  </span>
                </h2>
                <div className="space-y-3">
                  {col.length === 0 && (
                    <p className="rounded-lg border border-dashed border-border px-3 py-8 text-center text-[13px] text-muted-foreground">
                      Nothing here yet
                    </p>
                  )}
                  {col.map((j) => (
                    <TrackedCard
                      key={j.job_id}
                      job={j}
                      stages={stages}
                      onPatch={(patch) => update.mutate({ job: j, patch })}
                      onRemove={async () => {
                        const ok = await confirm({
                          title: "Remove from your tracker?",
                          description: `“${j.title}” leaves the pipeline, and its notes, contacts and interviews are lost.`,
                          confirmLabel: "Remove",
                          tone: "danger",
                        });
                        if (ok) remove.mutate(j);
                      }}
                    />
                  ))}
                </div>
              </section>
            );
          })}
        </div>
      )}
    </>
  );
}

type AgendaEntry = {
  key: string;
  date: string;
  kind: "deadline" | "follow-up" | "interview";
  job: TrackedJob;
  days: number;
};

const when = (days: number) =>
  days < 0
    ? `${-days} day${days === -1 ? "" : "s"} overdue`
    : days === 0
      ? "today"
      : days === 1
        ? "tomorrow"
        : `in ${days} days`;

/** Deadlines of jobs you may still apply to, and your follow-up days, soonest first. */
function Agenda({ items }: { items: TrackedJob[] }) {
  const entries: AgendaEntry[] = [];
  for (const j of items) {
    const active = j.decision === "saved" || j.decision === "applied" || j.decision === "interview";
    if (!active) continue;
    if (j.decision === "saved" && j.is_live && j.expires_at) {
      const days = daysUntil(j.expires_at);
      if (days !== null && days >= 0)
        entries.push({ key: `d${j.job_id}`, date: j.expires_at, kind: "deadline", job: j, days });
    }
    for (const iv of j.interviews) {
      const days = daysUntil(iv.at);
      if (days !== null && days >= 0)
        entries.push({
          key: `i${j.job_id}-${iv.at}`,
          date: iv.at,
          kind: "interview",
          job: j,
          days,
        });
    }
    if (j.follow_up_on) {
      const days = daysUntil(j.follow_up_on);
      if (days !== null)
        entries.push({
          key: `f${j.job_id}`,
          date: j.follow_up_on,
          kind: "follow-up",
          job: j,
          days,
        });
    }
  }
  entries.sort((a, b) => a.days - b.days);
  if (entries.length === 0) return null;
  return (
    <Card className="mb-6">
      <CardHeader
        title={
          <span className="flex items-center gap-2">
            <CalendarDays className="size-4 text-primary" strokeWidth={1.75} />
            Upcoming dates
          </span>
        }
        sub="Deadlines of saved jobs, follow-ups and interviews, soonest first"
      />
      <ul className="divide-y divide-border">
        {entries.slice(0, 10).map((e) => (
          <li key={e.key} className="flex items-center gap-3 px-6 py-3 text-sm">
            <span className="w-16 shrink-0 font-mono text-xs text-muted-foreground">
              {fmtDay(e.date, "MMM d")}
            </span>
            <Badge
              tone={
                e.kind === "deadline" ? "warning" : e.kind === "interview" ? "success" : "primary"
              }
            >
              {e.kind}
            </Badge>
            <a
              href={e.job.url}
              target="_blank"
              rel="noreferrer"
              className="min-w-0 flex-1 truncate hover:text-primary"
              title={e.job.title}
            >
              {e.job.title}
              <span className="text-muted-foreground"> · {e.job.employer_name}</span>
            </a>
            <span
              className={cn(
                "shrink-0 text-xs",
                e.days < 0 || e.days <= 2 ? "text-warning" : "text-muted-foreground",
              )}
            >
              {when(e.days)}
            </span>
          </li>
        ))}
      </ul>
    </Card>
  );
}

function TrackedCard({
  job: j,
  stages,
  onPatch,
  onRemove,
}: {
  job: TrackedJob;
  stages: Stage[];
  onPatch: (
    p: Partial<
      Pick<
        TrackedJob,
        "decision" | "note" | "follow_up_on" | "contacts" | "interviews" | "checklist"
      >
    >,
  ) => void;
  onRemove: () => void;
}) {
  const [note, setNote] = useState(j.note ?? "");
  const left = j.expires_at ? daysUntil(j.expires_at) : null;
  const followDue = j.follow_up_on !== null && (daysUntil(j.follow_up_on) ?? 1) <= 0;
  return (
    <Card className="p-4">
      <a
        href={j.url}
        target="_blank"
        rel="noreferrer"
        className="flex items-start gap-1.5 text-[15px] font-semibold leading-snug hover:text-primary"
      >
        <span className="min-w-0">{j.title}</span>
        <ExternalLink className="mt-0.5 size-3.5 shrink-0 text-muted-foreground" />
      </a>
      <p className="mt-1 text-[13px] text-muted-foreground">
        {j.employer_name}
        {j.location ? ` · ${j.location}` : ""}
      </p>
      <Link
        to="/jobs/$jobId"
        params={{ jobId: String(j.job_id) }}
        className="mt-1 inline-block text-xs text-primary hover:underline"
      >
        View description
      </Link>
      <div className="mt-2 flex flex-wrap items-center gap-1.5 text-xs">
        {!j.is_live && (
          <Badge tone="danger" dot>
            closed
          </Badge>
        )}
        {(j.decision === "applied" || j.decision === "interview") &&
          Date.now() - new Date(j.stage_changed_at).getTime() >= 14 * 864e5 && (
            <Badge tone="warning" dot>
              no update in 14+ days
            </Badge>
          )}
        {j.is_live && j.expires_at && (
          <span className={cn(left !== null && left <= 3 && "text-warning")}>
            Closes {fmtDay(j.expires_at, "MMM d")}
            {left !== null && left >= 0 ? ` (${left}d)` : ""}
          </span>
        )}
        {j.is_live && !j.expires_at && (
          <span className="text-muted-foreground">No closing date</span>
        )}
        <span className="text-muted-foreground">· {ago(j.stage_changed_at)}</span>
      </div>

      <label className="mt-3 block">
        <span className="eyebrow mb-1 block">Follow up on</span>
        <Input
          type="date"
          value={j.follow_up_on ?? ""}
          className={cn("h-8", followDue && "border-warning")}
          onChange={(e) => onPatch({ follow_up_on: e.target.value || null })}
        />
      </label>
      <label className="mt-2 block">
        <span className="eyebrow mb-1 block">Note</span>
        <textarea
          rows={2}
          value={note}
          maxLength={1000}
          onChange={(e) => setNote(e.target.value)}
          onBlur={() => note !== (j.note ?? "") && onPatch({ note: note || null })}
          className="w-full rounded-md border border-input bg-surface px-2 py-1.5 text-xs focus:outline-none focus:ring-2 focus:ring-ring/60"
          placeholder="Contact, referral, next step…"
        />
      </label>

      <div className="mt-3 flex items-center gap-2">
        <Select
          aria-label="Stage"
          className="h-8 flex-1 text-xs"
          value={j.decision}
          onChange={(e) => onPatch({ decision: e.target.value as Stage })}
        >
          {stages.map((s) => (
            <option key={s} value={s}>
              {LABEL[s]}
            </option>
          ))}
          <option value="ruled_out">Ruled out</option>
        </Select>
        <Button size="icon" variant="ghost" aria-label="Remove from tracker" onClick={onRemove}>
          <Trash2 />
        </Button>
      </div>
      <TrackerDetails job={j} onPatch={onPatch} />
      {j.history.length > 1 && (
        <p className="mt-2 text-[11px] text-muted-foreground">
          {j.history.map((h) => LABEL[h.stage]).join(" → ")}
        </p>
      )}
      <div className="sr-only">
        <Badge tone={TONE[j.decision]}>{LABEL[j.decision]}</Badge>
      </div>
    </Card>
  );
}

/** What needs you today: counts that the columns below cannot show at a glance. */
function PipelineStats({ items }: { items: TrackedJob[] }) {
  const active = items.filter((j) => ["saved", "applied", "interview"].includes(j.decision));
  const followUps = active.filter(
    (j) => j.follow_up_on !== null && (daysUntil(j.follow_up_on) ?? 1) <= 0,
  ).length;
  const waiting = items.filter(
    (j) =>
      (j.decision === "applied" || j.decision === "interview") &&
      Date.now() - new Date(j.stage_changed_at).getTime() >= 14 * 864e5,
  ).length;
  const interviews = items.reduce(
    (n, j) => n + j.interviews.filter((iv) => (daysUntil(iv.at) ?? -1) >= 0).length,
    0,
  );
  const offers = items.filter((j) => j.decision === "offer").length;
  return (
    <div className="mb-6 grid grid-cols-2 gap-3 lg:grid-cols-5">
      <StatCard
        label="In your pipeline"
        value={active.length}
        hint="saved, applied or interviewing"
        tone="primary"
      />
      <StatCard
        label="Follow-ups due"
        value={followUps}
        hint="today or overdue"
        tone={followUps > 0 ? "warning" : "neutral"}
      />
      <StatCard
        label="Waiting 14+ days"
        value={waiting}
        hint="applied, no news since"
        tone={waiting > 0 ? "warning" : "neutral"}
      />
      <StatCard label="Interviews ahead" value={interviews} hint="on your calendar" tone="info" />
      <StatCard label="Offers" value={offers} hint="received" tone="success" />
    </div>
  );
}
