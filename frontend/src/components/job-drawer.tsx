import { Link } from "@tanstack/react-router";
import { useQuery } from "@tanstack/react-query";
import { ExternalLink, MapPin } from "lucide-react";
import { api, useSettings, type Job } from "@/lib/api";
import type { HuntJob } from "@/lib/hunt";
import { FitSummary } from "@/components/fit-summary";
import { HowToApply, PreviousApplicationNote } from "@/components/how-to-apply";
import { ApplyPanel } from "@/components/apply-panel";
import { JobAiPanel } from "@/components/job-ai-panel";
import { Badge, Skeleton, buttonVariants } from "@/components/kit";
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
} from "@/components/ui/sheet";
import { fmt, fmtDay } from "@/lib/format";
import { cn } from "@/lib/utils";

/** A side panel with a job's fit and description, so you can skim without leaving the list. */
export function JobDrawer({ jobId, onClose }: { jobId: number | null; onClose: () => void }) {
  const { baseUrl } = useSettings();
  const job = useQuery({
    queryKey: ["job", baseUrl, String(jobId)],
    queryFn: () => api<Job>(`/api/v1/jobs/${jobId}`),
    enabled: jobId !== null,
  });
  const fit = useQuery({
    queryKey: ["hunt-job", baseUrl, String(jobId)],
    queryFn: () => api<HuntJob>(`/api/v1/hunt/jobs/${jobId}`),
    enabled: jobId !== null,
  });
  const j = job.data;
  const f = fit.data;

  return (
    <Sheet open={jobId !== null} onOpenChange={(o) => !o && onClose()}>
      <SheetContent side="right" className="w-full overflow-y-auto sm:max-w-xl">
        <SheetHeader className="text-left">
          <SheetTitle className="pr-6 text-lg leading-snug">{j?.title ?? "Loading…"}</SheetTitle>
          <SheetDescription asChild>
            <div className="text-sm text-muted-foreground">
              {j ? (
                <p className="flex flex-wrap items-center gap-x-2 gap-y-1">
                  <span className="text-foreground/90">{j.employer_name}</span>
                  {j.location && (
                    <span className="inline-flex items-center gap-1">
                      <MapPin className="size-3" />
                      {j.location}
                    </span>
                  )}
                  {j.employment_type && <Badge>{j.employment_type}</Badge>}
                </p>
              ) : (
                <Skeleton className="h-4 w-48" />
              )}
            </div>
          </SheetDescription>
        </SheetHeader>

        {job.isError ? (
          <p className="mt-6 text-sm text-muted-foreground">
            This job is no longer listed (closed or expired).
          </p>
        ) : !j ? (
          <div className="mt-6 space-y-3">
            <Skeleton className="h-24" />
            <Skeleton className="h-64" />
          </div>
        ) : (
          <div className="mt-5 space-y-6">
            <div className="flex flex-wrap gap-2">
              <a
                href={j.url}
                target="_blank"
                rel="noreferrer"
                className={buttonVariants({ variant: "primary", size: "sm" })}
              >
                Apply <ExternalLink />
              </a>
              <Link
                to="/jobs/$jobId"
                params={{ jobId: String(j.id) }}
                className={buttonVariants({ variant: "secondary", size: "sm" })}
              >
                Open full page
              </Link>
            </div>

            {f?.previous_application && <PreviousApplicationNote prior={f.previous_application} />}
            {f?.apply_email && (
              <HowToApply email={f.apply_email} subject={f.apply_subject} title={j.title} />
            )}

            <dl className="grid grid-cols-2 gap-x-4 gap-y-2 text-sm">
              {(
                [
                  ["Salary", j.salary_text],
                  ["Posted", j.posted_at ? fmt(j.posted_at, "MMM d, yyyy") : null],
                  ["Closes", j.expires_at ? fmtDay(j.expires_at) : "No closing date published"],
                  ["First seen", fmt(j.first_seen_at, "MMM d, yyyy")],
                ] as const
              )
                .filter(([, v]) => v)
                .map(([k, v]) => (
                  <div key={k}>
                    <dt className="text-xs uppercase tracking-wider text-muted-foreground">{k}</dt>
                    <dd
                      className={cn(
                        "font-mono text-xs",
                        k === "Closes" && !j.expires_at && "text-warning",
                      )}
                    >
                      {v}
                    </dd>
                  </div>
                ))}
            </dl>

            {f ? (
              <section aria-label="Fit">
                <h3 className="mb-2 text-sm font-semibold">
                  Fit {f.score}/100
                  <span className="ml-2 font-normal text-muted-foreground">
                    {f.category_name ?? "Outside your role groups"}
                  </span>
                </h3>
                <FitSummary fit={f} />
              </section>
            ) : (
              fit.isLoading && <Skeleton className="h-28" />
            )}

            <JobAiPanel jobId={j.id} />
            <ApplyPanel jobId={j.id} />

            <section aria-label="Description">
              <h3 className="mb-2 text-sm font-semibold">Description</h3>
              <div className="whitespace-pre-line text-sm leading-relaxed text-foreground/90">
                {j.description_text || "No description captured."}
              </div>
            </section>
          </div>
        )}
      </SheetContent>
    </Sheet>
  );
}
