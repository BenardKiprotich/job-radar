import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { toast } from "sonner";
import { Check } from "lucide-react";
import { api, ApiError, useSettings, type Digest, type DigestJob } from "@/lib/api";
import { fmt } from "@/lib/format";
import { Badge, Button, Card, CardHeader } from "@/components/kit";
import { ago, daysUntil, fmtDay } from "@/lib/format";

const MAX_SHOWN = 6;

function Row({ job, note }: { job: DigestJob; note?: string }) {
  return (
    <li className="flex items-center justify-between gap-3 py-2 text-sm">
      <a
        href={job.url}
        target="_blank"
        rel="noreferrer"
        className="min-w-0 truncate hover:text-primary"
        title={job.title}
      >
        <span className="font-medium">{job.title}</span>
        <span className="text-muted-foreground"> · {job.employer_name}</span>
      </a>
      <span className="flex shrink-0 items-center gap-2 text-xs text-muted-foreground">
        {job.role_match && <Badge tone="success">your role</Badge>}
        {note}
      </span>
    </li>
  );
}

function Section({
  title,
  jobs,
  tone,
  note,
  total,
}: {
  title: string;
  jobs: DigestJob[];
  tone: "primary" | "warning" | "danger";
  note: (j: DigestJob) => string;
  total?: number;
}) {
  if (jobs.length === 0) return null;
  const count = total ?? jobs.length;
  return (
    <section aria-label={title}>
      <h3 className="mb-1 flex items-center gap-2 text-xs font-medium uppercase tracking-wider text-muted-foreground">
        {title}
        <Badge tone={tone}>{count}</Badge>
      </h3>
      <ul className="divide-y divide-border">
        {jobs.slice(0, MAX_SHOWN).map((j) => (
          <Row key={j.job_id} job={j} note={note(j)} />
        ))}
      </ul>
      {count > MAX_SHOWN && (
        <p className="pt-1 text-xs text-muted-foreground">…and {count - MAX_SHOWN} more</p>
      )}
    </section>
  );
}

/** What changed since you last marked the digest as seen. Hidden when nothing did. */
export function DigestPanel() {
  const { baseUrl } = useSettings();
  const qc = useQueryClient();
  const q = useQuery({
    queryKey: ["digest", baseUrl],
    queryFn: () => api<Digest>("/api/v1/digest"),
  });
  const seen = useMutation({
    mutationFn: () => api("/api/v1/digest/seen", { method: "POST" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["digest"] }),
    onError: (e) => toast.error(e instanceof ApiError ? e.message : String(e)),
  });

  const d = q.data;
  if (!d) return null;
  const empty =
    d.new_total === 0 &&
    d.closing_soon.length === 0 &&
    d.follow_ups.length === 0 &&
    d.stale_applications.length === 0 &&
    d.upcoming_interviews.length === 0 &&
    d.gone.length === 0;
  if (empty) return null;

  const since = d.previous_visit_at
    ? `since you last looked ${ago(d.previous_visit_at)}`
    : "in the last 24 hours";
  return (
    <Card className="mb-6">
      <CardHeader
        title="What changed"
        sub={`${d.new_total} new job${d.new_total === 1 ? "" : "s"} ${since}`}
        action={
          <Button size="sm" disabled={seen.isPending} onClick={() => seen.mutate()}>
            <Check />
            Mark as seen
          </Button>
        }
      />
      <div className="grid gap-6 p-5 lg:grid-cols-2">
        {d.upcoming_interviews.length > 0 && (
          <section aria-label="Interviews this week">
            <h3 className="mb-1 flex items-center gap-2 text-xs font-medium uppercase tracking-wider text-muted-foreground">
              Interviews this week
              <Badge tone="primary">{d.upcoming_interviews.length}</Badge>
            </h3>
            <ul className="divide-y divide-border">
              {d.upcoming_interviews.map((i) => (
                <li
                  key={`${i.job_id}-${i.at}`}
                  className="flex items-center justify-between gap-3 py-2 text-sm"
                >
                  <a
                    href={i.url}
                    target="_blank"
                    rel="noreferrer"
                    className="min-w-0 truncate hover:text-primary"
                  >
                    <span className="font-medium">{i.title}</span>
                    <span className="text-muted-foreground"> · {i.employer_name}</span>
                  </a>
                  <span className="shrink-0 text-xs text-muted-foreground">
                    {fmt(i.at, "EEE MMM d, HH:mm")} · {i.kind}
                  </span>
                </li>
              ))}
            </ul>
          </section>
        )}
        <Section
          title="No update yet"
          tone="warning"
          jobs={d.stale_applications}
          note={(j) => `${j.stage ?? ""} · ${j.days_in_stage ?? 0} days`}
        />
        <Section
          title="Follow-ups due"
          tone="warning"
          jobs={d.follow_ups}
          note={(j) => (j.stage ? `${j.stage} · ${fmtDay(j.follow_up_on, "MMM d")}` : "")}
        />
        <Section
          title="Saved jobs closing soon"
          tone="warning"
          jobs={d.closing_soon}
          note={(j) =>
            j.expires_at
              ? `${fmtDay(j.expires_at, "MMM d")} (${Math.max(0, daysUntil(j.expires_at) ?? 0)}d)`
              : ""
          }
        />
        <Section
          title="New since then"
          tone="primary"
          jobs={d.new_jobs}
          total={d.new_total}
          note={(j) => (j.first_seen_at ? ago(j.first_seen_at) : "")}
        />
        <Section
          title="No longer listed"
          tone="danger"
          jobs={d.gone}
          note={(j) => (j.stage ? j.stage : "")}
        />
      </div>
      {d.new_total > 0 && (
        <p className="border-t border-border px-5 py-3 text-xs text-muted-foreground">
          Review them on{" "}
          <Link to="/hunt" className="text-primary hover:underline">
            My hunt
          </Link>{" "}
          or in your{" "}
          <Link to="/tracker" className="text-primary hover:underline">
            tracker
          </Link>
          .
        </p>
      )}
    </Card>
  );
}
