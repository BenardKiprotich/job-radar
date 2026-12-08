import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { RefreshCw, Sparkles } from "lucide-react";
import { toast } from "sonner";
import { api, ApiError, useSettings } from "@/lib/api";
import {
  STATUS_LABEL,
  STATUS_TONE,
  useAiStatus,
  useJobAi,
  type JobAiAnalysis,
  type RequirementResult,
  type StatusCounts,
} from "@/lib/ai";
import { Badge, Button, Skeleton } from "@/components/kit";
import { fmt } from "@/lib/format";

const EVIDENCE_LABEL = {
  direct: "Direct evidence",
  transferable: "Transferable",
  missing: "Nothing close in CV",
} as const;

function counts(c: StatusCounts) {
  const parts = [
    c.met && `${c.met} met`,
    c.partly_met && `${c.partly_met} partly`,
    c.not_met && `${c.not_met} not met`,
    c.unverified && `${c.unverified} can't check`,
  ].filter(Boolean);
  return parts.length ? parts.join(" · ") : "none";
}

function Row({ r }: { r: RequirementResult }) {
  return (
    <li className="rounded-lg border border-border bg-surface p-3 text-sm">
      <Badge tone={STATUS_TONE[r.status]} dot>
        {STATUS_LABEL[r.status]}
      </Badge>
      <p className="mt-1.5 font-medium leading-snug">{r.text}</p>
      <p className="mt-1 text-xs text-muted-foreground">{r.detail}</p>
      {r.evidence && (
        <p className="mt-1.5 text-xs">
          <span
            className={
              r.evidence.label === "direct"
                ? "font-medium text-success"
                : r.evidence.label === "transferable"
                  ? "font-medium text-warning"
                  : "font-medium text-muted-foreground"
            }
          >
            {EVIDENCE_LABEL[r.evidence.label]}
          </span>
          <span className="text-muted-foreground">
            {" "}
            ({Math.round(r.evidence.similarity * 100)}% similar)
          </span>
          {r.evidence.cv_line && r.evidence.label !== "missing" && (
            <span className="text-muted-foreground"> — “{r.evidence.cv_line}”</span>
          )}
        </p>
      )}
    </li>
  );
}

function Group({ title, items }: { title: string; items: RequirementResult[] }) {
  if (!items.length) return null;
  return (
    <div>
      <h4 className="mb-1.5 eyebrow">{title}</h4>
      <ul className="grid gap-2">
        {items.map((r, i) => (
          <Row key={i} r={r} />
        ))}
      </ul>
    </div>
  );
}

/** What the advert asks for, and whether you meet it. The model reads; plain code decides. */
export function JobAiPanel({ jobId }: { jobId: number }) {
  const { baseUrl } = useSettings();
  const qc = useQueryClient();
  const status = useAiStatus();
  const q = useJobAi(jobId);
  const run = useMutation({
    mutationFn: (force: boolean) =>
      api<JobAiAnalysis>(`/api/v1/ai/jobs/${jobId}/analyse`, {
        method: "POST",
        query: { force },
      }),
    onSuccess: (d) => {
      qc.setQueryData(["job-ai", baseUrl, jobId], d);
      if (d.state === "failed") toast.error(d.error ?? "The analysis failed");
    },
    onError: (e) => toast.error(e instanceof ApiError ? e.message : String(e)),
  });

  if (status.data && !status.data.enabled) {
    return (
      <section aria-label="Requirements and eligibility">
        <h3 className="mb-2 text-sm font-semibold">Requirements and eligibility</h3>
        <p className="text-sm text-muted-foreground">
          Local AI is off.{" "}
          <Link to="/settings" search={{ tab: "ai" }} className="text-primary underline">
            Turn it on in Settings
          </Link>{" "}
          to have the advert read and compared with your CV. Everything stays on this machine.
        </p>
      </section>
    );
  }

  const d = q.data;
  const busy = run.isPending;
  return (
    <section aria-label="Requirements and eligibility" className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="text-sm font-semibold">Requirements and eligibility</h3>
        <Button
          size="sm"
          variant="secondary"
          disabled={busy}
          onClick={() => run.mutate(d?.state === "ready")}
        >
          {d?.state === "ready" ? <RefreshCw /> : <Sparkles />}
          {busy
            ? "Reading advert… (1–3 min)"
            : d?.state === "ready"
              ? "Re-analyse"
              : "Analyse this job"}
        </Button>
      </div>
      {q.isLoading ? (
        <Skeleton className="h-24" />
      ) : !d || d.state === "missing" ? (
        !busy && (
          <p className="text-sm text-muted-foreground">
            Not analysed yet. The local model reads the advert and lists what it requires; it can
            take a few minutes on this laptop, so you can keep browsing.
          </p>
        )
      ) : (
        <>
          {d.state === "stale" && (
            <p className="rounded-md bg-warning-tint px-3 py-2 text-xs text-warning">
              The advert, your CV or a model changed since this was read. Re-analyse to refresh.
            </p>
          )}
          {d.state === "failed" && (
            <p className="rounded-md bg-danger-tint px-3 py-2 text-xs text-destructive">
              The last attempt failed: {d.error}
            </p>
          )}
          {d.requirements.length > 0 && (
            <>
              {!d.facts_filled && (
                <p className="rounded-md bg-info-tint px-3 py-2 text-xs">
                  Experience can't be checked until you fill in{" "}
                  <Link to="/settings" search={{ tab: "ai" }} className="text-primary underline">
                    My facts
                  </Link>
                  .
                </p>
              )}
              <p className="text-xs text-muted-foreground">
                Mandatory: {counts(d.summary.mandatory)}. Desirable: {counts(d.summary.desirable)}.
                A requirement you don't meet is a risk to weigh, not a reason to skip the job.
              </p>
              <Group
                title="Mandatory"
                items={d.requirements.filter((r) => r.kind === "mandatory")}
              />
              <Group
                title="Desirable"
                items={d.requirements.filter((r) => r.kind === "desirable")}
              />
              <p className="text-xs text-muted-foreground">
                Read by {d.chat_model}
                {d.embed_model ? `, compared with ${d.embed_model}` : ""}
                {d.analysed_at ? ` on ${fmt(d.analysed_at, "MMM d, HH:mm")}` : ""}. Similarity is a
                guide, not proof: check the line it quotes.
              </p>
            </>
          )}
          {d.state === "ready" && d.requirements.length === 0 && (
            <p className="text-sm text-muted-foreground">
              The model found no explicit requirements.
            </p>
          )}
        </>
      )}
    </section>
  );
}
