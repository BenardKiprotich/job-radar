import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { Download, FileText, MessageSquareQuote, ShieldAlert } from "lucide-react";
import { toast } from "sonner";
import { ApiError, useSettings } from "@/lib/api";
import {
  downloadPdf,
  useInterviewPrep,
  useJobPrivacy,
  type InterviewPrep,
  type InterviewQuestion,
} from "@/lib/apply";
import { useAiStatus } from "@/lib/ai";
import { fmt } from "@/lib/format";
import { api } from "@/lib/api";
import { Badge, Button, Skeleton } from "@/components/kit";

const errMsg = (e: unknown) => (e instanceof ApiError ? e.message : String(e));

/** Warns when the advert (or a note you recorded on the employer) says it asks for personal data. */
function PrivacyWarning({ jobId }: { jobId: number }) {
  const q = useJobPrivacy(jobId);
  const flags = q.data?.flags ?? [];
  if (!flags.length) return null;
  return (
    <div className="rounded-lg border border-warning/40 bg-warning-tint p-3 text-sm" role="alert">
      <p className="flex items-center gap-1.5 font-medium text-warning">
        <ShieldAlert className="size-4" /> This application asks for personal data
      </p>
      <ul className="mt-1.5 grid gap-1.5">
        {flags.map((f) => (
          <li key={f.kind} className="text-xs">
            <span className="font-medium">{f.label}</span>
            {f.source === "employer" ? " (your note on this employer)" : ""}
            {f.source === "advert" && (
              <span className="block text-muted-foreground">“{f.snippet}”</span>
            )}
          </li>
        ))}
      </ul>
      <p className="mt-1.5 text-xs text-muted-foreground">
        Found by plain text rules in the advert. A form can ask for more than the advert says.
      </p>
    </div>
  );
}

function QuestionRow({ q }: { q: InterviewQuestion }) {
  return (
    <li className="rounded-lg border border-border bg-surface p-3 text-sm">
      <p className="font-medium leading-snug">{q.question}</p>
      {q.checks && <p className="mt-0.5 text-xs text-muted-foreground">Checking: {q.checks}</p>}
      {q.evidence ? (
        <p className="mt-1.5 text-xs">
          <span
            className={
              q.evidence.label === "direct"
                ? "font-medium text-success"
                : "font-medium text-warning"
            }
          >
            {q.evidence.label === "direct" ? "Your closest evidence" : "Related experience"}
          </span>
          <span className="text-muted-foreground"> — “{q.evidence.cv_line}”</span>
        </p>
      ) : (
        <p className="mt-1.5 text-xs font-medium text-muted-foreground">
          Nothing in your CV comes close: prepare an honest answer rather than stretching.
        </p>
      )}
    </li>
  );
}

function Prep({ jobId }: { jobId: number }) {
  const { baseUrl } = useSettings();
  const qc = useQueryClient();
  const status = useAiStatus();
  const q = useInterviewPrep(jobId);
  const run = useMutation({
    mutationFn: (force: boolean) =>
      api<InterviewPrep>(`/api/v1/apply/jobs/${jobId}/interview-prep`, {
        method: "POST",
        query: { force },
      }),
    onSuccess: (d) => qc.setQueryData(["interview-prep", baseUrl, jobId], d),
    onError: (e) => toast.error(errMsg(e)),
  });
  const d = q.data;
  const off = status.data && !status.data.enabled;
  return (
    <div className="space-y-2">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h4 className="eyebrow">Interview preparation</h4>
        <Button
          size="sm"
          variant="secondary"
          disabled={run.isPending || !!off}
          onClick={() => run.mutate(d?.state === "ready" || d?.state === "stale")}
        >
          <MessageSquareQuote />
          {run.isPending
            ? "Writing questions… (1–3 min)"
            : d?.state === "ready" || d?.state === "stale"
              ? "Make again"
              : "Prepare questions"}
        </Button>
      </div>
      {off && (
        <p className="text-xs text-muted-foreground">
          Needs local AI.{" "}
          <Link to="/settings" search={{ tab: "ai" }} className="text-primary underline">
            Turn it on in Settings
          </Link>
          .
        </p>
      )}
      {q.isLoading ? (
        <Skeleton className="h-16" />
      ) : d && d.state !== "missing" ? (
        <>
          {d.state === "stale" && (
            <p className="rounded-md bg-warning-tint px-3 py-2 text-xs text-warning">
              The job, your CV or the model changed since these were written.
            </p>
          )}
          {d.state === "failed" && (
            <p className="rounded-md bg-danger-tint px-3 py-2 text-xs text-destructive">
              The last attempt failed: {d.error}
            </p>
          )}
          {d.questions.length > 0 && (
            <ul className="grid gap-2">
              {d.questions.map((x, i) => (
                <QuestionRow key={i} q={x} />
              ))}
            </ul>
          )}
          {d.gaps.length > 0 && (
            <div className="rounded-lg border border-border bg-surface p-3 text-sm">
              <p className="font-medium">Be ready to talk about these gaps</p>
              <ul className="mt-1 list-disc pl-5 text-xs text-muted-foreground">
                {d.gaps.map((g, i) => (
                  <li key={i}>
                    {g.requirement} <Badge tone="neutral">{g.kind}</Badge>
                  </li>
                ))}
              </ul>
            </div>
          )}
          {!d.analysed && d.questions.length > 0 && (
            <p className="text-xs text-muted-foreground">
              Analyse the job above to also list the gaps between it and your CV.
            </p>
          )}
          {d.created_at && (
            <p className="text-xs text-muted-foreground">
              Questions by {d.chat_model} on {fmt(d.created_at, "MMM d, HH:mm")}. The evidence next
              to each is copied from your CV by code.
            </p>
          )}
        </>
      ) : (
        !run.isPending && (
          <p className="text-xs text-muted-foreground">
            The local model writes the questions this advert suggests; your closest CV line is
            attached to each.
          </p>
        )
      )}
    </div>
  );
}

/** Everything for applying to one job: privacy warning, CV and letter PDFs, interview questions. */
export function ApplyPanel({ jobId }: { jobId: number }) {
  const cv = useMutation({
    mutationFn: () => downloadPdf(`/api/v1/apply/jobs/${jobId}/cv`, "GET"),
    onSuccess: (d) =>
      toast.success(
        `Saved ${d.filename} (lines ordered by ${d.how === "embeddings" ? "meaning" : "shared words"})`,
      ),
    onError: (e) => toast.error(errMsg(e)),
  });
  const letter = useMutation({
    mutationFn: (useModel: boolean) =>
      downloadPdf(`/api/v1/apply/jobs/${jobId}/cover-letter`, "POST", { use_model: useModel }),
    onSuccess: (d) =>
      d.how === "model"
        ? toast.success(`Saved ${d.filename} (drafted by the local model from your CV lines)`)
        : toast.message(`Saved ${d.filename} (plain template from your own CV lines)`, {
            description: d.notes ?? undefined,
          }),
    onError: (e) => toast.error(errMsg(e)),
  });
  return (
    <section aria-label="Apply" className="space-y-3 border-t border-border pt-4">
      <h3 className="text-sm font-semibold">Apply</h3>
      <PrivacyWarning jobId={jobId} />
      <div className="flex flex-wrap gap-2">
        <Button size="sm" variant="secondary" disabled={cv.isPending} onClick={() => cv.mutate()}>
          <Download /> {cv.isPending ? "Building…" : "CV for this job (PDF)"}
        </Button>
        <Button
          size="sm"
          variant="secondary"
          disabled={letter.isPending}
          onClick={() => letter.mutate(true)}
        >
          <FileText /> {letter.isPending ? "Writing… (up to 2 min)" : "Cover letter (PDF)"}
        </Button>
        <Button
          size="sm"
          variant="ghost"
          disabled={letter.isPending}
          onClick={() => letter.mutate(false)}
          title="No model: a plain letter made of your own CV lines"
        >
          Plain letter
        </Button>
      </div>
      <p className="text-xs text-muted-foreground">
        The CV is your own text with the lines that fit this job moved up: nothing is added or
        reworded. The letter uses only your CV lines and is replaced by a plain template if the
        draft says anything your CV doesn't.
      </p>
      <Prep jobId={jobId} />
    </section>
  );
}
