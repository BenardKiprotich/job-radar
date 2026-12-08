import { useEffect, useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { AlertTriangle, Eye, Trash2 } from "lucide-react";
import { api, ApiError, useSettings, type Employer, type Page } from "@/lib/api";
import { Button, Card, CardHeader, Input, Label, Select } from "@/components/kit";
import { Combobox } from "@/components/combobox";
import { useConfirm } from "@/components/confirm-dialog";

const errMsg = (e: unknown) => (e instanceof ApiError ? `${e.code}: ${e.message}` : String(e));
const WIPE_PHRASE = "DELETE EVERYTHING";

interface DeleteJobsResult {
  dry_run: boolean;
  jobs_matched: number;
  jobs_deleted: number;
  sightings_deleted: number;
  decisions_deleted: number;
}
interface WipeResult {
  dry_run: boolean;
  scope: "jobs" | "history" | "all";
  jobs: number;
  sightings: number;
  ingestion_runs: number;
  ingestion_run_employers: number;
  decisions: number;
  employers: number;
}

function Checkbox({
  checked,
  onChange,
  children,
}: {
  checked: boolean;
  onChange: (v: boolean) => void;
  children: React.ReactNode;
}) {
  return (
    <label className="flex items-start gap-2 text-sm">
      <input
        type="checkbox"
        className="mt-0.5 accent-primary"
        checked={checked}
        onChange={(e) => onChange(e.target.checked)}
      />
      <span>{children}</span>
    </label>
  );
}

function Stat({ label, value }: { label: string; value: number }) {
  return (
    <div className="rounded-lg border border-border bg-surface p-2 text-center">
      <p className="text-lg font-semibold tabular-nums">{value.toLocaleString()}</p>
      <p className="eyebrow">{label}</p>
    </div>
  );
}

/** Delete jobs by date range / employer / status, with a mandatory dry-run first. */
export function DeleteJobsCard() {
  const confirm = useConfirm();
  const { baseUrl } = useSettings();
  const qc = useQueryClient();
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const [by, setBy] = useState("first_seen_at");
  const [employerId, setEmployerId] = useState("");
  const [status, setStatus] = useState("");
  const [everything, setEverything] = useState(false);
  const [includeDecisions, setIncludeDecisions] = useState(false);
  const [preview, setPreview] = useState<DeleteJobsResult | null>(null);

  const employers = useQuery({
    queryKey: ["employers-all", baseUrl],
    queryFn: () => api<Page<Employer>>("/api/v1/employers", { query: { limit: 100 } }),
  });

  const params = useMemo(
    () => ({
      from,
      to,
      by,
      employer_id: employerId,
      status,
      everything,
      include_decisions: includeDecisions,
    }),
    [from, to, by, employerId, status, everything, includeDecisions],
  );
  // Any change to the filters invalidates the preview: you can only delete what you previewed.
  useEffect(() => setPreview(null), [params]);

  const hasFilter = Boolean(from || to || employerId || status || everything);
  const run = useMutation({
    mutationFn: (dryRun: boolean) =>
      api<DeleteJobsResult>("/api/v1/admin/jobs", {
        method: "DELETE",
        query: { ...params, dry_run: dryRun, confirm: !dryRun },
      }),
    onSuccess: (result) => {
      if (result.dry_run) {
        setPreview(result);
      } else {
        toast.success(
          `Deleted ${result.jobs_deleted} jobs, ${result.sightings_deleted} sightings, ${result.decisions_deleted} decisions`,
        );
        setPreview(null);
        qc.invalidateQueries();
      }
    },
    onError: (e) => toast.error(errMsg(e)),
  });

  return (
    <Card className="border-destructive/30">
      <CardHeader
        title="Delete jobs"
        sub="By date range, employer and/or status. Sightings are deleted with the jobs."
      />
      <div className="grid gap-4 p-5">
        <div className="grid gap-3 sm:grid-cols-2">
          <label>
            <Label>From (first day)</Label>
            <Input type="date" value={from} onChange={(e) => setFrom(e.target.value)} />
          </label>
          <label>
            <Label>To (last day, inclusive)</Label>
            <Input type="date" value={to} onChange={(e) => setTo(e.target.value)} />
          </label>
          <label>
            <Label>Date applies to</Label>
            <Select value={by} onChange={(e) => setBy(e.target.value)}>
              <option value="first_seen_at">First seen</option>
              <option value="last_seen_at">Last seen</option>
              <option value="posted_at">Posted</option>
              <option value="closed_at">Closed</option>
            </Select>
          </label>
          <label>
            <Label>Status</Label>
            <Select value={status} onChange={(e) => setStatus(e.target.value)}>
              <option value="">Open and closed</option>
              <option value="open">Open only</option>
              <option value="closed">Closed only</option>
            </Select>
          </label>
        </div>
        <div>
          <Label>Employer</Label>
          <Combobox
            value={employerId}
            onChange={setEmployerId}
            allLabel="All employers"
            searchPlaceholder="Search employers…"
            options={(employers.data?.items ?? []).map((e) => ({
              value: String(e.id),
              label: e.name,
            }))}
          />
        </div>
        <Checkbox checked={includeDecisions} onChange={setIncludeDecisions}>
          Also delete my saved / applied / ruled-out marks for these jobs
        </Checkbox>
        <Checkbox checked={everything} onChange={setEverything}>
          Allow matching <strong>every</strong> job when no filter is set
        </Checkbox>

        {preview && (
          <div className="grid grid-cols-3 gap-2" aria-live="polite">
            <Stat label="jobs to delete" value={preview.jobs_matched} />
            <Stat label="sightings" value={preview.sightings_deleted} />
            <Stat label="decisions" value={preview.decisions_deleted} />
          </div>
        )}

        <div className="flex flex-wrap items-center gap-3">
          <Button
            variant="secondary"
            disabled={run.isPending || !hasFilter}
            onClick={() => run.mutate(true)}
          >
            <Eye />
            Preview
          </Button>
          <Button
            variant="destructive"
            disabled={run.isPending || !preview || preview.jobs_matched === 0}
            onClick={async () => {
              if (!preview) return;
              const ok = await confirm({
                title: `Delete ${preview.jobs_matched} jobs?`,
                description:
                  "These jobs and their scan history are removed permanently. This cannot be undone.",
                confirmLabel: `Delete ${preview.jobs_matched} jobs`,
                tone: "danger",
              });
              if (ok) run.mutate(false);
            }}
          >
            <Trash2 />
            Delete {preview ? preview.jobs_matched : ""} jobs
          </Button>
          {!hasFilter && (
            <span className="text-xs text-muted-foreground">
              Set a date, employer or status (or allow “every job”) to enable preview.
            </span>
          )}
        </div>
      </div>
    </Card>
  );
}

/** Bulk wipe by scope; scope "all" needs a typed phrase. */
export function WipeDataCard() {
  const confirm = useConfirm();
  const qc = useQueryClient();
  const [scope, setScope] = useState<"jobs" | "history" | "all">("jobs");
  const [includeDecisions, setIncludeDecisions] = useState(false);
  const [phrase, setPhrase] = useState("");
  const [preview, setPreview] = useState<WipeResult | null>(null);
  useEffect(() => setPreview(null), [scope, includeDecisions]);

  const run = useMutation({
    mutationFn: (dryRun: boolean) =>
      api<WipeResult>("/api/v1/admin/data", {
        method: "DELETE",
        query: {
          scope,
          include_decisions: includeDecisions,
          dry_run: dryRun,
          confirm: !dryRun,
          confirm_text: scope === "all" && !dryRun ? phrase : undefined,
        },
      }),
    onSuccess: (r) => {
      if (r.dry_run) {
        setPreview(r);
      } else {
        toast.success("Data deleted");
        setPreview(null);
        setPhrase("");
        qc.invalidateQueries();
      }
    },
    onError: (e) => toast.error(errMsg(e)),
  });

  const phraseOk = scope !== "all" || phrase === WIPE_PHRASE;
  return (
    <Card className="border-destructive/50">
      <CardHeader
        title="Danger zone: wipe data"
        sub="Everything in the chosen scope is removed. Database structure is untouched."
      />
      <div className="grid gap-4 p-5">
        <label>
          <Label>Scope</Label>
          <Select value={scope} onChange={(e) => setScope(e.target.value as typeof scope)}>
            <option value="jobs">Jobs and their sightings</option>
            <option value="history">Jobs + ingestion run history</option>
            <option value="all">Everything, including employers (full reset)</option>
          </Select>
        </label>
        {scope !== "all" && (
          <Checkbox checked={includeDecisions} onChange={setIncludeDecisions}>
            Also delete my saved / applied / ruled-out marks
          </Checkbox>
        )}
        {scope === "all" && (
          <label>
            <Label hint={`type ${WIPE_PHRASE}`}>Confirmation</Label>
            <Input
              value={phrase}
              onChange={(e) => setPhrase(e.target.value)}
              placeholder={WIPE_PHRASE}
              className="font-mono"
            />
          </label>
        )}

        {preview && (
          <div className="grid grid-cols-3 gap-2 sm:grid-cols-6" aria-live="polite">
            <Stat label="jobs" value={preview.jobs} />
            <Stat label="sightings" value={preview.sightings} />
            <Stat label="runs" value={preview.ingestion_runs} />
            <Stat label="run rows" value={preview.ingestion_run_employers} />
            <Stat label="decisions" value={preview.decisions} />
            <Stat label="employers" value={preview.employers} />
          </div>
        )}

        <div className="flex flex-wrap items-center gap-3">
          <Button variant="secondary" disabled={run.isPending} onClick={() => run.mutate(true)}>
            <Eye />
            Preview
          </Button>
          <Button
            variant="destructive"
            disabled={run.isPending || !preview || !phraseOk}
            onClick={async () => {
              const ok = await confirm({
                title: "Wipe this data?",
                description:
                  "Everything listed above is deleted permanently. Saved searches and settings are kept.",
                confirmLabel: "Wipe data",
                tone: "danger",
              });
              if (ok) run.mutate(false);
            }}
          >
            <AlertTriangle />
            Wipe
          </Button>
        </div>
      </div>
    </Card>
  );
}
