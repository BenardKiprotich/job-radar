import { createFileRoute, Link } from "@tanstack/react-router";
import { useQuery } from "@tanstack/react-query";
import { ArrowLeft, ExternalLink } from "lucide-react";
import { api, useSettings, type Job, type JobHistory } from "@/lib/api";
import type { HuntJob } from "@/lib/hunt";
import { FitSummary } from "@/components/fit-summary";
import { ApplyPanel } from "@/components/apply-panel";
import { JobAiPanel } from "@/components/job-ai-panel";
import {
  Badge,
  Card,
  CardHeader,
  ErrorBox,
  NoDeadlineBadge,
  RegionBadge,
  Skeleton,
  buttonVariants,
} from "@/components/kit";
import { fmt, fmtDay } from "@/lib/format";

export const Route = createFileRoute("/jobs/$jobId")({
  head: () => ({
    meta: [
      { title: "Job details — Job Radar" },
      {
        name: "description",
        content: "Full posting details, timeline and source link for a tracked job.",
      },
      { property: "og:title", content: "Job details — Job Radar" },
      {
        property: "og:description",
        content: "Full posting details, timeline and source link for a tracked job.",
      },
    ],
  }),
  component: JobDetail,
});

function JobDetail() {
  const { jobId } = Route.useParams();
  const { baseUrl } = useSettings();
  const q = useQuery({
    queryKey: ["job", baseUrl, jobId],
    queryFn: () => api<Job>(`/api/v1/jobs/${jobId}`),
  });
  const j = q.data;
  const history = useQuery({
    queryKey: ["job-history", baseUrl, jobId],
    queryFn: () => api<JobHistory>(`/api/v1/jobs/${jobId}/history`),
    enabled: !!j,
  });
  const changes = history.data?.changes ?? [];
  const fit = useQuery({
    queryKey: ["hunt-job", baseUrl, jobId],
    queryFn: () => api<HuntJob>(`/api/v1/hunt/jobs/${jobId}`),
    enabled: !!j,
  });
  const f = fit.data;

  return (
    <>
      <Link
        to="/jobs"
        className="mb-6 inline-flex items-center gap-1.5 text-sm text-muted-foreground hover:text-foreground"
      >
        <ArrowLeft className="size-4" />
        All jobs
      </Link>
      {q.isLoading ? (
        <div className="space-y-4">
          <Skeleton className="h-10 w-2/3" />
          <Skeleton className="h-64" />
        </div>
      ) : q.isError ? (
        <Card>
          <ErrorBox error={q.error} onRetry={() => q.refetch()} />
        </Card>
      ) : (
        j && (
          <>
            <div className="mb-8 flex flex-wrap items-start justify-between gap-4">
              <div>
                <div className="mb-3 flex flex-wrap gap-2">
                  <RegionBadge isKenya={j.is_kenya} />
                  {j.role_match && <Badge tone="success">your role</Badge>}
                  {j.is_remote && <Badge tone="primary">remote</Badge>}
                  {j.employment_type && <Badge>{j.employment_type}</Badge>}
                </div>
                <h1 className="text-2xl font-semibold tracking-tight md:text-3xl">{j.title}</h1>
                <p className="mt-2 text-muted-foreground">
                  {j.employer_name}
                  {j.location && ` · ${j.location}`}
                  {j.department && ` · ${j.department}`}
                </p>
              </div>
              <a
                href={j.url}
                target="_blank"
                rel="noreferrer"
                className={buttonVariants({ variant: "primary" })}
              >
                View posting <ExternalLink />
              </a>
            </div>
            <div className="grid gap-6 lg:grid-cols-3">
              <Card className="lg:col-span-2">
                <CardHeader title="Description" />
                <div className="whitespace-pre-line p-5 text-sm leading-relaxed text-foreground/90">
                  {j.description_text || "No description captured."}
                </div>
              </Card>
              <div className="grid h-fit gap-6">
                {f && (
                  <Card>
                    <CardHeader
                      title={`Fit: ${f.score}/100`}
                      sub={f.category_name ?? "Outside your role groups"}
                    />
                    <div className="p-5">
                      <FitSummary fit={f} />
                    </div>
                  </Card>
                )}
                <Card>
                  <div className="p-5">
                    <JobAiPanel jobId={j.id} />
                    <ApplyPanel jobId={j.id} />
                  </div>
                </Card>
                <Card className="h-fit">
                  <CardHeader title="Details" />
                  <dl className="divide-y divide-border text-sm">
                    {[
                      ["Salary", j.salary_text],
                      ["Posted", j.posted_at ? fmt(j.posted_at) : null],
                      ["Expires", j.expires_at ? fmtDay(j.expires_at) : "NONE"],
                      ["First seen", fmt(j.first_seen_at)],
                      ["Last seen", fmt(j.last_seen_at)],
                      ["External ID", j.external_id],
                    ]
                      .filter(([, v]) => v)
                      .map(([k, v]) => (
                        <div key={k} className="flex justify-between gap-4 px-5 py-3">
                          <dt className="text-muted-foreground">{k}</dt>
                          <dd className="text-right font-mono text-xs">
                            {v === "NONE" ? <NoDeadlineBadge /> : v}
                          </dd>
                        </div>
                      ))}
                  </dl>
                </Card>
              </div>
            </div>
            {changes.length > 0 && (
              <Card className="mt-6">
                <CardHeader
                  title="Changes since first seen"
                  sub={`The employer edited this posting ${changes.length} time${changes.length === 1 ? "" : "s"}`}
                />
                <div className="divide-y divide-border">
                  {changes.map((c) => (
                    <div key={c.changed_at} className="space-y-3 p-5 text-sm">
                      <p className="font-mono text-xs text-muted-foreground">{fmt(c.changed_at)}</p>
                      {c.fields.map((f) => (
                        <p key={f.field}>
                          <span className="text-muted-foreground">
                            {f.field.replace("_", " ")}:{" "}
                          </span>
                          <span className="text-destructive line-through">{f.before ?? "—"}</span>
                          {" → "}
                          <span className="text-success">{f.after ?? "—"}</span>
                        </p>
                      ))}
                      {c.description_diff.length > 0 && (
                        <pre className="max-h-64 overflow-auto rounded-md bg-surface p-3 font-mono text-xs leading-relaxed">
                          {c.description_diff.map((d, i) => (
                            <span
                              key={i}
                              className={
                                d.op === "+"
                                  ? "block bg-success/10 text-success"
                                  : d.op === "-"
                                    ? "block bg-destructive/10 text-destructive"
                                    : "block text-muted-foreground"
                              }
                            >
                              {d.op} {d.text}
                            </span>
                          ))}
                        </pre>
                      )}
                    </div>
                  ))}
                </div>
              </Card>
            )}
          </>
        )
      )}
    </>
  );
}
