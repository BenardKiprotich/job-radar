import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { Plus, Sparkles, Trash2 } from "lucide-react";
import { api, ApiError, useSettings } from "@/lib/api";
import { useAiStatus, type AiSettings, type BulkStatus, type FactJob, type Facts } from "@/lib/ai";
import { Badge, Button, Card, CardHeader, Input, Label, Skeleton } from "@/components/kit";

const hint = (ready: boolean | undefined) =>
  ready === undefined ? {} : { hint: ready ? "installed" : "not installed" };
const errMsg = (e: unknown) => (e instanceof ApiError ? e.message : String(e));

export function AiSettingsCard() {
  const { baseUrl } = useSettings();
  const qc = useQueryClient();
  const settings = useQuery({
    queryKey: ["ai-settings", baseUrl],
    queryFn: () => api<AiSettings>("/api/v1/ai/settings"),
  });
  const status = useAiStatus();
  const [form, setForm] = useState<AiSettings | null>(null);
  useEffect(() => {
    if (settings.data) setForm(settings.data);
  }, [settings.data]);
  const save = useMutation({
    mutationFn: (body: Partial<AiSettings>) =>
      api<AiSettings>("/api/v1/ai/settings", { method: "PUT", body }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["ai-settings"] });
      qc.invalidateQueries({ queryKey: ["ai-status"] });
      qc.invalidateQueries({ queryKey: ["job-ai"] });
      toast.success("AI settings saved");
    },
    onError: (e) => toast.error(errMsg(e)),
  });
  const bulk = useQuery({
    queryKey: ["ai-bulk", baseUrl],
    queryFn: () => api<BulkStatus>("/api/v1/ai/analyse-all/status"),
    refetchInterval: (q) => (q.state.data?.running ? 4000 : false),
  });
  const start = useMutation({
    mutationFn: (force: boolean) =>
      api<BulkStatus>("/api/v1/ai/analyse-all", { method: "POST", query: { force } }),
    onSuccess: (d) => {
      qc.invalidateQueries({ queryKey: ["ai-bulk"] });
      toast.success(d.total ? `Analysing ${d.total} jobs in the background` : "Nothing to analyse");
    },
    onError: (e) => toast.error(errMsg(e)),
  });
  const stop = useMutation({
    mutationFn: () => api<BulkStatus>("/api/v1/ai/analyse-all/stop", { method: "POST" }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["ai-bulk"] });
      toast.success("Stopping after the job being read now");
    },
    onError: (e) => toast.error(errMsg(e)),
  });
  const st = status.data;
  const b = bulk.data;
  if (!form) return <Skeleton className="h-64" />;
  return (
    <Card>
      <CardHeader
        title="Local AI"
        sub="Ollama on this machine reads adverts and answers questions. Nothing leaves the laptop."
      />
      <div className="grid gap-4 p-5">
        <label className="flex items-center gap-3 text-sm">
          <input
            type="checkbox"
            className="size-4 accent-[var(--primary)]"
            checked={form.enabled}
            onChange={(e) => {
              setForm({ ...form, enabled: e.target.checked });
              save.mutate({ enabled: e.target.checked });
            }}
          />
          <span className="font-medium">Use local AI</span>
          {st &&
            (st.reachable ? (
              <Badge tone="success" dot>
                Ollama running
              </Badge>
            ) : (
              <Badge tone="danger" dot>
                Ollama not reachable
              </Badge>
            ))}
        </label>
        {st?.message && (
          <p className="rounded-md bg-warning-tint px-3 py-2 text-xs text-warning">{st.message}</p>
        )}
        <div className="grid gap-3 sm:grid-cols-2">
          <label>
            <Label {...hint(st?.chat_model_ready)}>Reading and chat model</Label>
            <Input
              className="font-mono"
              value={form.chat_model}
              onChange={(e) => setForm({ ...form, chat_model: e.target.value })}
            />
          </label>
          <label>
            <Label {...hint(st?.embed_model_ready)}>Embedding model</Label>
            <Input
              className="font-mono"
              value={form.embed_model}
              onChange={(e) => setForm({ ...form, embed_model: e.target.value })}
            />
          </label>
          <label className="sm:col-span-2">
            <Label>Ollama address</Label>
            <Input
              className="font-mono"
              value={form.ollama_url}
              onChange={(e) => setForm({ ...form, ollama_url: e.target.value })}
            />
          </label>
        </div>
        <p className="text-xs text-muted-foreground">
          Changing a model marks earlier analyses stale; they are redone when you open the job.
        </p>
        <div>
          <Button
            variant="primary"
            disabled={save.isPending}
            onClick={() =>
              save.mutate({
                chat_model: form.chat_model,
                embed_model: form.embed_model,
                ollama_url: form.ollama_url,
              })
            }
          >
            Save models
          </Button>
        </div>
        <div className="border-t border-border pt-4">
          <h3 className="text-sm font-semibold">Analyse jobs</h3>
          <p className="mb-3 text-xs text-muted-foreground">
            {st?.analysed ?? 0} jobs analysed. New role-related jobs are analysed after each scan (a
            few at a time); this does all the rest in the background. Each takes 1–3 minutes on a
            CPU laptop.
          </p>
          <div className="flex flex-wrap items-center gap-2">
            <Button
              disabled={!form.enabled || start.isPending || b?.running}
              onClick={() => start.mutate(false)}
            >
              <Sparkles /> Analyse missing / outdated
            </Button>
            <Button
              variant="secondary"
              disabled={!form.enabled || start.isPending || b?.running}
              onClick={() => start.mutate(true)}
            >
              Re-analyse all
            </Button>
            {b?.running && (
              <Button variant="destructive" disabled={stop.isPending} onClick={() => stop.mutate()}>
                Stop
              </Button>
            )}
            {b && b.total > 0 && (
              <span className="text-xs text-muted-foreground">
                {b.running ? "Working: " : "Last batch: "}
                {b.done}/{b.total} done{b.failed ? `, ${b.failed} failed` : ""}
              </span>
            )}
          </div>
        </div>
      </div>
    </Card>
  );
}

const EMPTY_JOB: FactJob = {
  employer: "",
  title: "",
  start: "",
  end: null,
  technologies: [],
  domains: [],
};
const csv = (v: string) =>
  v
    .split(",")
    .map((x) => x.trim())
    .filter(Boolean);

export function FactsCard() {
  const { baseUrl } = useSettings();
  const qc = useQueryClient();
  const q = useQuery({
    queryKey: ["ai-facts", baseUrl],
    queryFn: () => api<{ facts: Facts | null }>("/api/v1/ai/facts"),
  });
  const [facts, setFacts] = useState<Facts>({ degree: null, certifications: [], jobs: [] });
  const [dirty, setDirty] = useState(false);
  useEffect(() => {
    if (q.data?.facts) setFacts(q.data.facts);
  }, [q.data]);
  const edit = (next: Facts) => {
    setFacts(next);
    setDirty(true);
  };
  const setJob = (i: number, patch: Partial<FactJob>) =>
    edit({ ...facts, jobs: facts.jobs.map((j, k) => (k === i ? { ...j, ...patch } : j)) });
  const save = useMutation({
    mutationFn: () => api<{ facts: Facts }>("/api/v1/ai/facts", { method: "PUT", body: facts }),
    onSuccess: () => {
      setDirty(false);
      qc.invalidateQueries({ queryKey: ["ai-facts"] });
      qc.invalidateQueries({ queryKey: ["job-ai"] });
      toast.success("My facts saved");
    },
    onError: (e) => toast.error(errMsg(e)),
  });
  const draft = useMutation({
    mutationFn: () => api<{ facts: Facts }>("/api/v1/ai/facts/draft", { method: "POST" }),
    onSuccess: (d) => {
      if (d.facts) edit(d.facts);
      toast.success("Draft ready: correct the technologies and dates, then save");
    },
    onError: (e) => toast.error(errMsg(e)),
  });
  return (
    <Card className="xl:col-span-2">
      <CardHeader
        title="My facts"
        sub="What eligibility is checked against. Experience in a skill counts only from jobs where you tag it; overlapping jobs are merged."
      />
      <div className="grid gap-4 p-5">
        {q.isLoading ? (
          <Skeleton className="h-40" />
        ) : (
          <>
            <div className="grid gap-3 sm:grid-cols-2">
              <label>
                <Label>Highest qualification</Label>
                <Input
                  value={facts.degree ?? ""}
                  placeholder="BSc Computer Science, Example University"
                  onChange={(e) => edit({ ...facts, degree: e.target.value || null })}
                />
              </label>
              <label>
                <Label hint="comma separated">Certifications</Label>
                <Input
                  value={facts.certifications.join(", ")}
                  onChange={(e) => edit({ ...facts, certifications: csv(e.target.value) })}
                />
              </label>
            </div>
            <div className="grid gap-3">
              {facts.jobs.map((j, i) => (
                <div
                  key={i}
                  className="grid gap-2 rounded-lg border border-border bg-surface p-3 md:grid-cols-6"
                >
                  <Input
                    className="md:col-span-2"
                    placeholder="Employer"
                    value={j.employer}
                    onChange={(e) => setJob(i, { employer: e.target.value })}
                  />
                  <Input
                    className="md:col-span-2"
                    placeholder="Title"
                    value={j.title}
                    onChange={(e) => setJob(i, { title: e.target.value })}
                  />
                  <Input
                    placeholder="From (YYYY-MM)"
                    value={j.start}
                    onChange={(e) => setJob(i, { start: e.target.value })}
                  />
                  <Input
                    placeholder="To (blank = now)"
                    value={j.end ?? ""}
                    onChange={(e) => setJob(i, { end: e.target.value || null })}
                  />
                  <Input
                    className="md:col-span-3"
                    placeholder="Technologies really used here, comma separated"
                    value={j.technologies.join(", ")}
                    onChange={(e) => setJob(i, { technologies: csv(e.target.value) })}
                  />
                  <Input
                    className="md:col-span-2"
                    placeholder="Areas (payments, integration…)"
                    value={j.domains.join(", ")}
                    onChange={(e) => setJob(i, { domains: csv(e.target.value) })}
                  />
                  <Button
                    variant="ghost"
                    size="icon"
                    aria-label="Remove job"
                    onClick={() => edit({ ...facts, jobs: facts.jobs.filter((_, k) => k !== i) })}
                  >
                    <Trash2 />
                  </Button>
                </div>
              ))}
            </div>
            <div className="flex flex-wrap gap-2">
              <Button
                variant="secondary"
                onClick={() => edit({ ...facts, jobs: [...facts.jobs, EMPTY_JOB] })}
              >
                <Plus /> Add job
              </Button>
              <Button variant="secondary" disabled={draft.isPending} onClick={() => draft.mutate()}>
                <Sparkles /> {draft.isPending ? "Reading your CV… (1–3 min)" : "Draft from my CV"}
              </Button>
              <Button
                variant="primary"
                disabled={!dirty || save.isPending}
                onClick={() => save.mutate()}
              >
                Save facts
              </Button>
            </div>
            <p className="text-xs text-muted-foreground">
              Only tag what you can defend in an interview. The draft is a starting point written by
              a small model: check every date and technology.
            </p>
          </>
        )}
      </div>
    </Card>
  );
}
