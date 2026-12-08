import { createFileRoute } from "@tanstack/react-router";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useMemo, useState, type ReactNode } from "react";
import { toast } from "sonner";
import {
  Bookmark,
  CheckCircle2,
  ChevronDown,
  ExternalLink,
  EyeOff,
  MapPin,
  Search,
  SlidersHorizontal,
  X,
  Download,
  Ban,
  Eye,
  MoreHorizontal,
  Rows3,
  ThumbsUp,
} from "lucide-react";
import { api, ApiError, useSettings } from "@/lib/api";
import {
  Badge,
  Button,
  Card,
  Empty,
  ErrorBox,
  Input,
  NoDeadlineBadge,
  PageHeader,
  Select,
  Skeleton,
  StatCard,
  buttonVariants,
} from "@/components/kit";
import { Combobox } from "@/components/combobox";
import { SkillFit } from "@/components/skill-fit";
import { HowToApply, PreviousApplicationNote } from "@/components/how-to-apply";
import { JobDrawer } from "@/components/job-drawer";
import { useStoredState } from "@/lib/stored";
import { useConfirm } from "@/components/confirm-dialog";
import { SavedSearches } from "@/components/saved-searches";
import { cn } from "@/lib/utils";
import { fmt, fmtDay } from "@/lib/format";
import {
  DEFAULT_FILTERS,
  activeFilters,
  badgeFlags,
  buildFacets,
  buildView,
  clearFilter,
  applyThisWeek,
  countdown,
  huntToCsv,
  SENIORITY_LABEL,
  notStated,
  toggle,
  whyLine,
  type Decision,
  type HuntFilters,
  type HuntJob,
  type HuntResponse,
} from "@/lib/hunt";

export const Route = createFileRoute("/hunt")({
  head: () => ({
    meta: [
      { title: "My hunt — Job Radar" },
      {
        name: "description",
        content: "Jobs analysed against your role profile, grouped and ranked by fit.",
      },
    ],
  }),
  component: HuntPage,
});

const errMsg = (e: unknown) => (e instanceof ApiError ? `${e.code}: ${e.message}` : String(e));
const MAX_STACK_CHIPS = 6;

function saveCsv(text: string, filename: string) {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([text], { type: "text/csv;charset=utf-8" }));
  a.download = filename;
  a.click();
  URL.revokeObjectURL(a.href);
}

function HuntPage() {
  const { baseUrl } = useSettings();
  const qc = useQueryClient();
  // Filters and density are remembered between visits.
  const [f, setF] = useStoredState<HuntFilters>(
    "jobradar:hunt-filters",
    DEFAULT_FILTERS,
    (saved, initial) =>
      saved && typeof saved === "object"
        ? { ...initial, ...(saved as Partial<HuntFilters>) }
        : initial,
  );
  const [dense, setDense] = useStoredState<boolean>("jobradar:hunt-dense", false);
  const [previewId, setPreviewId] = useState<number | null>(null);
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const set = (patch: Partial<HuntFilters>) => setF((p) => ({ ...p, ...patch }));

  const q = useQuery({
    queryKey: ["hunt", baseUrl],
    queryFn: () => api<HuntResponse>("/api/v1/hunt"),
    refetchOnWindowFocus: false,
  });

  type DecideVars = { job: HuntJob; decision: Decision | null; quiet?: boolean };
  const huntKey = ["hunt", baseUrl];
  const decide = useMutation({
    mutationFn: async (v: DecideVars) => {
      if (v.decision === null) {
        await api(`/api/v1/hunt/decisions/${v.job.job_id}`, { method: "DELETE" });
      } else {
        await api("/api/v1/hunt/decisions", {
          method: "PUT",
          body: { job_id: v.job.job_id, decision: v.decision, note: v.job.note },
        });
      }
    },
    // Update the card at once; roll back if the server says no.
    onMutate: async (v) => {
      await qc.cancelQueries({ queryKey: huntKey });
      const previous = qc.getQueryData<HuntResponse>(huntKey);
      if (previous)
        qc.setQueryData<HuntResponse>(huntKey, {
          ...previous,
          items: previous.items.map((j) =>
            j.job_id === v.job.job_id ? { ...j, decision: v.decision } : j,
          ),
        });
      return { previous };
    },
    onError: (e, _v, ctx) => {
      if (ctx?.previous) qc.setQueryData(huntKey, ctx.previous);
      toast.error(errMsg(e));
    },
    onSettled: () => {
      qc.invalidateQueries({ queryKey: ["hunt"] });
      qc.invalidateQueries({ queryKey: ["tracker"] });
    },
  });
  const confirm = useConfirm();
  const restoreRuledOut = async () => {
    const ids = (q.data?.items ?? [])
      .filter((j) => j.decision === "ruled_out")
      .map((j) => j.job_id);
    if (!ids.length) return;
    const ok = await confirm({
      title: `Restore ${ids.length} ruled-out job${ids.length === 1 ? "" : "s"}?`,
      description: "They will appear in My hunt again and their rule-out decision is removed.",
      confirmLabel: "Restore all",
    });
    if (!ok) return;
    const results = await Promise.allSettled(
      ids.map((id) => api(`/api/v1/hunt/decisions/${id}`, { method: "DELETE" })),
    );
    const failed = results.filter((r) => r.status === "rejected").length;
    await qc.invalidateQueries({ queryKey: ["hunt"] });
    await qc.invalidateQueries({ queryKey: ["tracker"] });
    if (failed) toast.error(`${failed} could not be restored`);
    else toast.success(`Restored ${ids.length} job${ids.length === 1 ? "" : "s"}`);
  };
  const DECISION_TEXT: Record<string, string> = {
    saved: "Saved",
    applied: "Marked as applied",
    interview: "Moved to interview",
    offer: "Marked as offer",
    rejected: "Marked as rejected",
    ruled_out: "Ruled out",
  };
  const onDecide = (job: HuntJob, decision: Decision | null) => {
    const before = job.decision;
    decide.mutate({ job, decision });
    toast(decision ? `${DECISION_TEXT[decision]}: ${job.title}` : `Cleared: ${job.title}`, {
      action: {
        label: "Undo",
        onClick: () => decide.mutate({ job: { ...job, decision }, decision: before, quiet: true }),
      },
    });
  };

  const prefs = useQuery({
    queryKey: ["preferences", baseUrl],
    queryFn: () => api<{ muted_employer_ids: number[] }>("/api/v1/preferences"),
  });
  const mute = useMutation({
    mutationFn: (job: HuntJob) =>
      api("/api/v1/preferences", {
        method: "PUT",
        body: {
          muted_employer_ids: [
            ...new Set([...(prefs.data?.muted_employer_ids ?? []), job.employer_id]),
          ],
        },
      }),
    onSuccess: (_d, job) => {
      const before = prefs.data?.muted_employer_ids ?? [];
      toast(`Hiding ${job.employer_name} from My hunt`, {
        description: "You can manage hidden employers in Settings → My hunt.",
        action: {
          label: "Undo",
          onClick: () =>
            api("/api/v1/preferences", {
              method: "PUT",
              body: { muted_employer_ids: before },
            }).then(() => {
              qc.invalidateQueries({ queryKey: ["hunt"] });
              qc.invalidateQueries({ queryKey: ["preferences"] });
            }),
        },
      });
      qc.invalidateQueries({ queryKey: ["hunt"] });
      qc.invalidateQueries({ queryKey: ["preferences"] });
    },
    onError: (e) => toast.error(errMsg(e)),
  });

  const items = useMemo(() => q.data?.items ?? [], [q.data]);
  const facets = useMemo(() => buildFacets(items), [items]);
  const view = useMemo(() => buildView(items, f), [items, f]);
  const shown = view.confirmed.length + view.unverified.length;
  const employerName = (id: number) =>
    items.find((j) => j.employer_id === id)?.employer_name ?? `#${id}`;
  const chips = activeFilters(f, q.data?.categories ?? [], employerName);
  const thisWeek = useMemo(() => applyThisWeek(items), [items]);

  // Keyboard: j/k move through the visible jobs, s/a/r decide, o opens the posting.
  const visible = useMemo(
    () => [...view.confirmed, ...view.unverified, ...(f.showFilteredOut ? view.filteredOut : [])],
    [view, f.showFilteredOut],
  );
  const [focusId, setFocusId] = useState<number | null>(null);
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const el = e.target as HTMLElement | null;
      if (e.ctrlKey || e.metaKey || e.altKey) return;
      if (el && (/^(INPUT|TEXTAREA|SELECT)$/.test(el.tagName) || el.isContentEditable)) return;
      const at = visible.findIndex((j) => j.job_id === focusId);
      const current = at >= 0 ? visible[at] : undefined;
      const move = (to: number) => {
        const next = visible[Math.min(Math.max(to, 0), visible.length - 1)];
        if (!next) return;
        setFocusId(next.job_id);
        document.getElementById(`job-${next.job_id}`)?.scrollIntoView({ block: "center" });
      };
      if (e.key === "j") move(at + 1);
      else if (e.key === "k") move(at < 0 ? 0 : at - 1);
      else if (!current) return;
      else if (e.key === "s") onDecide(current, current.decision === "saved" ? null : "saved");
      else if (e.key === "a") onDecide(current, current.decision === "applied" ? null : "applied");
      else if (e.key === "r")
        onDecide(current, current.decision === "ruled_out" ? null : "ruled_out");
      else if (e.key === "o") window.open(current.apply_url, "_blank", "noopener");
      else if (e.key === "p" || e.key === "Enter") setPreviewId(current.job_id);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
    // onDecide changes identity every render; the handler only needs the latest `visible`.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [visible, focusId]);

  const tools = (
    <>
      <SavedSearches
        page="hunt"
        params={f as unknown as Record<string, unknown>}
        onApply={(p) => setF({ ...DEFAULT_FILTERS, ...(p as Partial<HuntFilters>) })}
      />
      <Select
        aria-label="Sort jobs"
        title="Sort order"
        className="w-auto"
        value={f.sort}
        onChange={(e) => set({ sort: e.target.value as HuntFilters["sort"] })}
      >
        <option value="best">Sort: Best match</option>
        <option value="newest">Sort: Newest fetched</option>
      </Select>
      <Button
        aria-pressed={dense}
        title="Show one compact line per job"
        onClick={() => setDense((d) => !d)}
      >
        <Rows3 />
        {dense ? "Detailed view" : "Compact view"}
      </Button>
      <Button
        disabled={shown === 0}
        onClick={() =>
          saveCsv(huntToCsv([...view.confirmed, ...view.unverified]), "job-radar-hunt.csv")
        }
      >
        <Download />
        Export CSV
      </Button>
    </>
  );

  return (
    <>
      <JobDrawer jobId={previewId} onClose={() => setPreviewId(null)} />
      <PageHeader
        title="My hunt"
        sub={
          q.data
            ? `${shown} to review · ${facets.filteredOut} outside your criteria`
            : "Jobs analysed against your role profile"
        }
        action={
          <div className="flex flex-wrap items-center gap-2">
            {/* Tools: inline on wide screens, behind one button on a phone. */}
            <div className="hidden flex-wrap items-center gap-2 md:flex">{tools}</div>
            <details className="relative md:hidden">
              <summary className="inline-flex h-9 cursor-pointer list-none items-center gap-2 rounded-md border border-border bg-secondary px-4 text-sm font-medium">
                <MoreHorizontal className="size-4" />
                Tools
              </summary>
              <div className="absolute left-0 z-20 mt-2 flex w-72 flex-col gap-2 rounded-lg border border-border bg-popover p-3 shadow-lg">
                {tools}
              </div>
            </details>
            <Button className="lg:hidden" onClick={() => setSidebarOpen((o) => !o)}>
              <SlidersHorizontal />
              Filters
            </Button>
          </div>
        }
      />

      <div className="mb-6 grid grid-cols-2 gap-3 lg:grid-cols-5">
        <StatCard
          label="To review"
          value={shown}
          hint="matching your filters now"
          tone="primary"
          loading={q.isLoading}
        />
        <StatCard
          label="Closing within 7 days"
          value={facets.closingSoon}
          hint="inside your criteria"
          tone={facets.closingSoon > 0 ? "warning" : "neutral"}
          loading={q.isLoading}
        />
        <StatCard
          label="Saved"
          value={facets.decisions.saved}
          hint="bookmarked to come back to"
          tone="info"
          loading={q.isLoading}
        />
        <StatCard
          label="Applied"
          value={facets.decisions.applied}
          hint="waiting or in progress"
          tone="success"
          loading={q.isLoading}
        />
        <StatCard
          label="Outside your criteria"
          value={facets.filteredOut}
          hint="hidden by your rules"
          tone="neutral"
          loading={q.isLoading}
        />
      </div>

      {q.isError ? (
        <Card>
          <ErrorBox error={q.error} onRetry={() => q.refetch()} />
        </Card>
      ) : (
        <div className="grid gap-6 lg:grid-cols-[16.5rem_minmax(0,1fr)]">
          <Sidebar
            open={sidebarOpen}
            data={q.data}
            items={items}
            facets={facets}
            f={f}
            set={set}
            loading={q.isLoading}
            onRestoreRuledOut={restoreRuledOut}
          />

          <div className="min-w-0 space-y-6">
            <div className="space-y-3">
              <div className="relative">
                <Search className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-muted-foreground" />
                <Input
                  className="pl-9"
                  placeholder="Search title, employer, location or technology…"
                  value={f.q}
                  onChange={(e) => set({ q: e.target.value })}
                />
              </div>
              {chips.length > 0 && (
                <div className="flex flex-wrap items-center gap-1.5">
                  {chips.map((c) => (
                    <button
                      key={c.key}
                      type="button"
                      onClick={() => setF((p) => clearFilter(p, c.key))}
                      className="inline-flex items-center gap-1 rounded-full border border-border bg-surface px-2.5 py-1 text-xs hover:border-primary/60"
                    >
                      {c.label}
                      <X className="size-3 text-muted-foreground" />
                    </button>
                  ))}
                  <button
                    type="button"
                    onClick={() => setF(DEFAULT_FILTERS)}
                    className="px-1 text-xs text-muted-foreground hover:text-foreground"
                  >
                    Clear all
                  </button>
                </div>
              )}
            </div>

            {thisWeek.length > 0 && (
              <Card>
                <div className="border-b border-border px-4 py-2.5 text-sm font-semibold">
                  Apply this week
                  <span className="ml-2 text-xs font-normal text-muted-foreground">
                    your best matches closing within 7 days
                  </span>
                </div>
                <ul className="divide-y divide-border">
                  {thisWeek.map((j) => (
                    <li key={j.job_id} className="flex items-center gap-3 px-4 py-2 text-sm">
                      <span className="w-8 shrink-0 font-mono text-xs">{j.score}</span>
                      <span className="min-w-0 flex-1 truncate">
                        <span className="font-medium">{j.title}</span>
                        <span className="text-muted-foreground"> · {j.employer_name}</span>
                      </span>
                      <span className="shrink-0 text-xs text-warning">
                        {countdown(j.days_left)}
                      </span>
                      <a
                        href={j.apply_url}
                        target="_blank"
                        rel="noreferrer"
                        className="shrink-0 text-xs text-primary hover:underline"
                      >
                        Apply
                      </a>
                    </li>
                  ))}
                </ul>
              </Card>
            )}

            {!f.includeOtherRoles && facets.otherRoles > 0 && !q.isLoading && (
              <p className="rounded-lg border border-dashed border-border px-3 py-2 text-sm text-muted-foreground">
                {facets.otherRoles} other roles outside your role groups are hidden.{" "}
                <button
                  type="button"
                  className="text-primary hover:underline"
                  onClick={() => set({ includeOtherRoles: true })}
                >
                  Show them
                </button>
              </p>
            )}

            {q.isLoading ? (
              <div className="space-y-3">
                {[0, 1, 2].map((i) => (
                  <Skeleton key={i} className="h-32" />
                ))}
              </div>
            ) : shown === 0 && view.filteredOut.length === 0 ? (
              <Card>
                <Empty title="Nothing to review with these filters">
                  Clear a filter, or switch on “Other roles” to see postings outside your role
                  groups.
                </Empty>
              </Card>
            ) : (
              <>
                <p className="hidden text-xs text-muted-foreground lg:block">
                  Shortcuts: <kbd className="rounded border border-border px-1 font-mono">j</kbd>/
                  <kbd className="rounded border border-border px-1 font-mono">k</kbd> move ·{" "}
                  <kbd className="rounded border border-border px-1 font-mono">s</kbd> save ·{" "}
                  <kbd className="rounded border border-border px-1 font-mono">a</kbd> applied ·{" "}
                  <kbd className="rounded border border-border px-1 font-mono">r</kbd> rule out ·{" "}
                  <kbd className="rounded border border-border px-1 font-mono">o</kbd> open posting
                  · <kbd className="rounded border border-border px-1 font-mono">p</kbd> preview
                </p>
                <Section
                  title={f.sort === "newest" ? "Newest fetched first" : "Confirmed open"}
                  note={
                    f.sort === "newest"
                      ? "Confirmed and unverified together, most recently fetched at the top"
                      : "On the employer’s page, seen recently, not past a deadline"
                  }
                  jobs={f.sort === "newest" ? view.newest : view.confirmed}
                  onDecide={onDecide}
                  onMute={(job) => mute.mutate(job)}
                  onPreview={(job) => setPreviewId(job.job_id)}
                  dense={dense}
                  focusId={focusId}
                  busy={decide.isPending}
                />
                {f.sort !== "newest" && view.unverified.length > 0 && (
                  <Section
                    title="Status can’t be verified"
                    note="Check the employer’s site before applying"
                    jobs={view.unverified}
                    onDecide={onDecide}
                    onMute={(job) => mute.mutate(job)}
                    onPreview={(job) => setPreviewId(job.job_id)}
                    dense={dense}
                    focusId={focusId}
                    busy={decide.isPending}
                    muted
                  />
                )}
                {f.showFilteredOut && view.filteredOut.length > 0 && (
                  <Section
                    title="Filtered out by your criteria"
                    note="Outside Kenya, contract, remote-only or frontend-focused"
                    jobs={view.filteredOut}
                    onDecide={onDecide}
                    onMute={(job) => mute.mutate(job)}
                    onPreview={(job) => setPreviewId(job.job_id)}
                    dense={dense}
                    focusId={focusId}
                    busy={decide.isPending}
                    muted
                  />
                )}
              </>
            )}
          </div>
        </div>
      )}
    </>
  );
}

/* ---------------------------------------------------------------- sidebar */

type SidebarProps = {
  open: boolean;
  data: HuntResponse | undefined;
  items: HuntJob[];
  facets: ReturnType<typeof buildFacets>;
  f: HuntFilters;
  set: (patch: Partial<HuntFilters>) => void;
  loading: boolean;
  onRestoreRuledOut: () => void;
};

function Sidebar({ open, data, items, facets, f, set, loading, onRestoreRuledOut }: SidebarProps) {
  const employers = useMemo(() => {
    const names = new Map<number, string>();
    items.forEach((j) => names.set(j.employer_id, j.employer_name));
    return [...facets.employers.entries()]
      .map(([id, n]) => ({ id, n, name: names.get(id) ?? `#${id}` }))
      .sort((a, b) => b.n - a.n);
  }, [items, facets.employers]);

  const priority = (data?.priority_stack ?? []).filter(
    (t) => (facets.stack.get(t) ?? 0) > 0 || f.stack.includes(t),
  );

  return (
    <aside
      className={cn(
        "min-w-0 lg:sticky lg:top-4 lg:block lg:max-h-[calc(100vh-2rem)] lg:self-start lg:overflow-y-auto",
        !open && "hidden",
      )}
    >
      <Card>
        <div className="divide-y divide-border text-sm">
          <Group
            title="Status"
            selected={
              Number(f.verification.length < 2) + Number(f.closingSoon) + Number(f.noDeadline)
            }
            defaultOpen
          >
            <Check
              checked={f.verification.includes("confirmed")}
              onChange={() => set({ verification: toggle(f.verification, "confirmed") })}
              label="Confirmed open"
              count={facets.verification.get("confirmed")}
            />
            <Check
              checked={f.verification.includes("unverified")}
              onChange={() => set({ verification: toggle(f.verification, "unverified") })}
              label="Can’t be verified"
              count={facets.verification.get("unverified")}
            />
            <Check
              checked={f.closingSoon}
              onChange={() => set({ closingSoon: !f.closingSoon })}
              label="Closing within 7 days"
              count={facets.closingSoon}
            />
            <Check
              checked={f.noDeadline}
              onChange={() => set({ noDeadline: !f.noDeadline })}
              label="No closing date published"
              count={facets.noDeadline}
            />
          </Group>

          <Group
            title="Role group"
            selected={f.groups.length + (f.includeOtherRoles ? 1 : 0)}
            defaultOpen
          >
            {loading && <Skeleton className="h-24" />}
            {data?.categories.map((c) => (
              <Check
                key={c.id}
                checked={f.groups.includes(c.id)}
                onChange={() => set({ groups: toggle(f.groups, c.id) })}
                label={c.name}
                count={facets.groups.get(c.id) ?? 0}
              />
            ))}
            <Check
              checked={f.includeOtherRoles}
              onChange={() => set({ includeOtherRoles: !f.includeOtherRoles })}
              label="Other roles"
              count={facets.otherRoles}
            />
          </Group>

          <Group
            title="Location & terms"
            selected={f.locations.length + f.arrangements.length + f.employment.length}
          >
            <SubTitle>Location</SubTitle>
            {(["Nairobi", "Kenya"] as const).map((t) => (
              <Check
                key={t}
                checked={f.locations.includes(t)}
                onChange={() => set({ locations: toggle(f.locations, t) })}
                label={t === "Kenya" ? "Rest of Kenya" : "Nairobi"}
                count={facets.locations.get(t) ?? 0}
              />
            ))}
            <SubTitle>Arrangement</SubTitle>
            {(["on-site", "hybrid", "not stated"] as const).map((t) => (
              <Check
                key={t}
                checked={f.arrangements.includes(t)}
                onChange={() => set({ arrangements: toggle(f.arrangements, t) })}
                label={t === "not stated" ? "Not stated" : t === "on-site" ? "On-site" : "Hybrid"}
                count={facets.arrangements.get(t) ?? 0}
              />
            ))}
            <SubTitle>Employment</SubTitle>
            {(["permanent / full-time", "not stated"] as const).map((t) => (
              <Check
                key={t}
                checked={f.employment.includes(t)}
                onChange={() => set({ employment: toggle(f.employment, t) })}
                label={t === "not stated" ? "Not stated" : "Permanent / full-time"}
                count={facets.employment.get(t) ?? 0}
              />
            ))}
          </Group>

          <Group title="Experience level" selected={f.seniority.length}>
            {(["entry", "mid", "senior", "not stated"] as const).map((t) => (
              <Check
                key={t}
                checked={f.seniority.includes(t)}
                onChange={() => set({ seniority: toggle(f.seniority, t) })}
                label={SENIORITY_LABEL[t]}
                count={facets.seniority.get(t) ?? 0}
              />
            ))}
          </Group>

          <Group title="Technology" selected={f.stack.length}>
            {priority.length === 0 ? (
              <p className="text-xs text-muted-foreground">
                No posting mentions your priority technologies yet.
              </p>
            ) : (
              <div className="flex flex-wrap gap-1.5">
                {priority.map((t) => (
                  <button
                    key={t}
                    type="button"
                    aria-pressed={f.stack.includes(t)}
                    onClick={() => set({ stack: toggle(f.stack, t) })}
                    className={cn(
                      "rounded-md border px-2 py-1 font-mono text-xs transition-colors",
                      f.stack.includes(t)
                        ? "border-primary bg-primary/15"
                        : "border-border text-muted-foreground hover:text-foreground",
                    )}
                  >
                    {t} <span className="opacity-60">{facets.stack.get(t) ?? 0}</span>
                  </button>
                ))}
              </div>
            )}
          </Group>

          <Group title="Employer" selected={f.employerId !== null ? 1 : 0}>
            <Combobox
              value={f.employerId !== null ? String(f.employerId) : ""}
              onChange={(v) => set({ employerId: v ? Number(v) : null })}
              allLabel="All employers"
              searchPlaceholder="Search employers…"
              options={employers.map((e) => ({ value: String(e.id), label: e.name, hint: e.n }))}
            />
          </Group>

          <Group
            title="Decisions & more"
            selected={
              Number(f.savedOnly) +
              Number(f.showApplied) +
              Number(f.showRuledOut) +
              Number(f.showFilteredOut)
            }
          >
            <Check
              checked={f.savedOnly}
              onChange={() => set({ savedOnly: !f.savedOnly })}
              label="Saved only"
              count={facets.decisions.saved}
            />
            <Check
              checked={f.showApplied}
              onChange={() => set({ showApplied: !f.showApplied })}
              label="Include applied"
              count={facets.decisions.applied}
            />
            <Check
              checked={f.showRuledOut}
              onChange={() => set({ showRuledOut: !f.showRuledOut })}
              label="Include ruled out"
              count={facets.decisions.ruled_out}
            />
            {facets.decisions.ruled_out > 0 && (
              <button
                type="button"
                onClick={onRestoreRuledOut}
                className="ml-6 text-left text-xs text-primary underline-offset-2 hover:underline"
              >
                Undo all rule-outs ({facets.decisions.ruled_out})
              </button>
            )}
            <Check
              checked={f.showFilteredOut}
              onChange={() => set({ showFilteredOut: !f.showFilteredOut })}
              label="Include filtered-out"
              count={facets.filteredOut}
            />
          </Group>
        </div>
      </Card>
    </aside>
  );
}

/** A collapsible sidebar section; shows how many of its options are selected when closed. */
function Group({
  title,
  selected,
  defaultOpen,
  children,
}: {
  title: string;
  selected: number;
  defaultOpen?: boolean;
  children: ReactNode;
}) {
  return (
    <details open={defaultOpen} className="group px-4 py-3">
      <summary className="flex cursor-pointer list-none items-center justify-between gap-2 text-xs font-medium uppercase tracking-wider text-muted-foreground [&::-webkit-details-marker]:hidden">
        <span className="flex items-center gap-2">
          {title}
          {selected > 0 && (
            <span className="rounded-full bg-primary/20 px-1.5 text-[11px] text-foreground">
              {selected}
            </span>
          )}
        </span>
        <ChevronDown className="size-4 transition-transform group-open:rotate-180" />
      </summary>
      <div className="mt-3 space-y-2">{children}</div>
    </details>
  );
}

function SubTitle({ children }: { children: ReactNode }) {
  return (
    <p className="pt-1 text-[11px] uppercase tracking-wider text-muted-foreground/70">{children}</p>
  );
}

function Check({
  checked,
  onChange,
  label,
  count,
}: {
  checked: boolean;
  onChange: () => void;
  label: string;
  count?: number | undefined;
}) {
  return (
    <label
      className={cn(
        "flex cursor-pointer items-start justify-between gap-3",
        count === 0 && !checked && "opacity-50",
      )}
    >
      <span className="flex min-w-0 items-start gap-2">
        <input
          type="checkbox"
          className="mt-0.5 shrink-0 accent-primary"
          checked={checked}
          onChange={onChange}
        />
        <span className="min-w-0 leading-snug">{label}</span>
      </span>
      {count !== undefined && (
        <span className="shrink-0 font-mono text-xs text-muted-foreground">{count}</span>
      )}
    </label>
  );
}

/* --------------------------------------------------------------- job cards */

function Section({
  title,
  note,
  jobs,
  onDecide,
  onMute,
  onPreview,
  dense,
  focusId,
  busy,
  muted,
}: {
  title: string;
  note: string;
  jobs: HuntJob[];
  onDecide: (job: HuntJob, decision: Decision | null) => void;
  onMute: (job: HuntJob) => void;
  onPreview: (job: HuntJob) => void;
  dense: boolean;
  focusId: number | null;
  busy: boolean;
  muted?: boolean;
}) {
  return (
    <section>
      <div className="mb-3 flex flex-wrap items-baseline gap-x-3 gap-y-1">
        <h2 className="text-base font-semibold">
          {title} <span className="font-mono text-sm text-muted-foreground">{jobs.length}</span>
        </h2>
        <p className="text-xs text-muted-foreground">{note}</p>
      </div>
      {jobs.length === 0 ? (
        <Card>
          <p className="p-4 text-sm text-muted-foreground">None with the current filters.</p>
        </Card>
      ) : (
        <ul className="space-y-2.5">
          {jobs.map((j) => (
            <li key={j.job_id} id={`job-${j.job_id}`}>
              <JobCard
                job={j}
                onDecide={onDecide}
                onMute={onMute}
                onPreview={onPreview}
                dense={dense}
                focused={focusId === j.job_id}
                busy={busy}
                muted={muted}
              />
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

function IconAction({
  label,
  active,
  tone,
  onClick,
  disabled,
  children,
}: {
  label: string;
  active: boolean;
  tone?: "danger";
  onClick: () => void;
  disabled: boolean;
  children: ReactNode;
}) {
  return (
    <button
      type="button"
      title={label}
      aria-label={label}
      aria-pressed={active}
      disabled={disabled}
      onClick={onClick}
      className={cn(
        "inline-flex size-8 items-center justify-center rounded-md border transition-colors duration-150 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring/50 disabled:opacity-50 [&_svg]:size-4",
        active
          ? tone === "danger"
            ? "border-destructive/50 bg-destructive/15 text-destructive"
            : "border-primary/50 bg-primary/15 text-primary"
          : "border-border text-muted-foreground hover:border-primary/40 hover:bg-primary-tint hover:text-primary",
      )}
    >
      {children}
    </button>
  );
}

function JobCard({
  job: j,
  onDecide,
  onMute,
  onPreview,
  dense,
  focused,
  busy,
  muted,
}: {
  job: HuntJob;
  onDecide: (job: HuntJob, decision: Decision | null) => void;
  onMute: (job: HuntJob) => void;
  onPreview: (job: HuntJob) => void;
  dense: boolean;
  focused: boolean;
  busy: boolean;
  muted?: boolean | undefined;
}) {
  const toggleDecision = (d: Decision) => onDecide(j, j.decision === d ? null : d);
  const soon = j.days_left !== null && j.days_left <= 7;
  const why = whyLine(j);
  const missing = notStated(j);
  const extraBadges = badgeFlags(j);
  const stack = j.stack.slice(0, MAX_STACK_CHIPS);
  const hiddenStack = j.stack.length - stack.length;
  const terms = [
    j.arrangement !== "not stated" ? j.arrangement : null,
    j.employment_class !== "not stated" ? j.employment_class : null,
  ].filter(Boolean);

  return (
    <Card
      className={cn(
        muted && "border-dashed",
        j.decision === "ruled_out" && "opacity-60",
        j.expires_at === null && "border-l-2 border-l-warning",
        focused && "ring-2 ring-primary/70",
      )}
    >
      <div className="p-5">
        <div className="flex items-start justify-between gap-4">
          <div className="min-w-0">
            <h3 className="text-[15px] font-semibold leading-snug">{j.title}</h3>
            <p className="mt-0.5 flex flex-wrap items-center gap-x-2 text-sm text-muted-foreground">
              <span className="text-foreground/90">{j.employer_name}</span>
              <span aria-hidden>·</span>
              <span className="inline-flex items-center gap-1">
                <MapPin className="size-3" />
                {j.location ?? j.location_tier}
              </span>
              {terms.map((t) => (
                <span key={t} className="flex items-center gap-2">
                  <span aria-hidden>·</span>
                  {t}
                </span>
              ))}
            </p>
          </div>
          <div
            className={cn(
              "shrink-0 rounded-lg border px-3 py-1.5 text-center",
              j.score >= 70 ? "border-success/25 bg-success-tint" : "border-border bg-card",
            )}
            title="Fit score (0–100)"
          >
            <p
              className={cn(
                "text-xl font-semibold leading-none tabular-nums",
                j.score >= 70 && "text-success",
              )}
            >
              {j.score}
            </p>
            <p className="eyebrow mt-1 !text-[10px]">fit</p>
          </div>
        </div>

        {j.previous_application && <PreviousApplicationNote prior={j.previous_application} />}

        {(j.category_name ||
          j.cv_match?.score != null ||
          j.seniority !== "not stated" ||
          j.verification === "unverified" ||
          j.decision ||
          j.filtered_reason ||
          extraBadges.length > 0) && (
          <div className="mt-2 flex flex-wrap items-center gap-1.5">
            {j.category_name && <Badge tone="primary">{j.category_name}</Badge>}
            {j.cv_match?.score != null && (
              <span
                title={
                  j.cv_match.missing.length
                    ? `Your CV lacks: ${j.cv_match.missing.join(", ")}`
                    : "Your CV mentions every skill this posting names"
                }
              >
                <Badge tone={j.cv_match.score >= 70 ? "success" : "neutral"}>
                  CV {j.cv_match.score}%
                </Badge>
              </span>
            )}
            {j.seniority !== "not stated" && (
              <Badge>
                {j.experience_years
                  ? `${j.experience_years}+ yrs`
                  : SENIORITY_LABEL[j.seniority].split(" ")[0]}
              </Badge>
            )}
            {j.verification === "unverified" && (
              <Badge tone="warning" dot>
                unverified
              </Badge>
            )}
            {j.filtered_reason && (
              <Badge tone="danger" dot>
                {j.filtered_reason}
              </Badge>
            )}
            {j.decision && (
              <Badge tone={j.decision === "ruled_out" ? "danger" : "success"} dot>
                {j.decision.replace("_", " ")}
              </Badge>
            )}
            {extraBadges.map((flag) => (
              <Badge key={flag}>{flag}</Badge>
            ))}
          </div>
        )}

        {!dense && stack.length > 0 && (
          <div className="mt-2 flex flex-wrap items-center gap-1.5">
            {stack.map((t) => (
              <span
                key={t}
                className="rounded border border-border bg-surface px-1.5 py-0.5 font-mono text-[11px]"
              >
                {t}
              </span>
            ))}
            {hiddenStack > 0 && (
              <span className="text-[11px] text-muted-foreground">+{hiddenStack} more</span>
            )}
          </div>
        )}

        {!dense && <SkillFit skills={j.skills} compact />}

        {!dense && why && (
          <p className="mt-2 flex items-start gap-1.5 text-[13px] text-muted-foreground">
            <CheckCircle2 className="mt-0.5 size-3.5 shrink-0 text-primary" />
            <span>{why}</span>
          </p>
        )}
        {j.verification === "unverified" && (
          <p className="mt-1 text-xs text-muted-foreground">{j.verification_reason}</p>
        )}
        {!dense && j.apply_email && (
          <HowToApply email={j.apply_email} subject={j.apply_subject} title={j.title} />
        )}
        {j.duplicates > 0 && (
          <p className="mt-1 text-xs text-muted-foreground">
            {j.duplicates} duplicate posting{j.duplicates > 1 ? "s" : ""} of this role folded in.
          </p>
        )}

        <div className="mt-4 flex flex-wrap items-end justify-between gap-x-6 gap-y-3 border-t border-border pt-4">
          <dl className="flex flex-wrap items-start gap-x-7 gap-y-2">
            <div>
              <dt className="eyebrow">Closes</dt>
              <dd className={cn("mt-0.5 text-[13px]", soon && "font-medium text-warning")}>
                {j.expires_at ? (
                  `${fmtDay(j.expires_at, "MMM d")} · ${countdown(j.days_left)}`
                ) : (
                  <NoDeadlineBadge />
                )}
              </dd>
            </div>
            {j.posted_at && (
              <div>
                <dt className="eyebrow">Posted</dt>
                <dd className="mt-0.5 text-[13px]">{fmtDay(j.posted_at, "MMM d")}</dd>
              </div>
            )}
            <div title="When Job Radar first fetched this job">
              <dt className="eyebrow">Fetched</dt>
              <dd className="mt-0.5 text-[13px] tabular-nums">
                {fmt(j.first_seen_at, "MMM d, HH:mm")}
              </dd>
            </div>
            {j.salary && (
              <div>
                <dt className="eyebrow">Salary</dt>
                <dd className="mt-0.5 font-mono text-[13px]">{j.salary}</dd>
              </div>
            )}
            {missing.length > 0 && (
              <div title="The posting does not say">
                <dt className="eyebrow">Not stated</dt>
                <dd className="mt-0.5 text-[13px] text-muted-foreground">{missing.join(", ")}</dd>
              </div>
            )}
          </dl>
          <div className="flex items-center gap-1.5">
            <IconAction
              label="Preview the description and fit (P)"
              active={false}
              disabled={false}
              onClick={() => onPreview(j)}
            >
              <Eye />
            </IconAction>
            <IconAction
              label={j.decision === "saved" ? "Saved (click to unsave)" : "Save"}
              active={j.decision === "saved"}
              disabled={busy}
              onClick={() => toggleDecision("saved")}
            >
              <Bookmark />
            </IconAction>
            <IconAction
              label={j.decision === "applied" ? "Applied (click to undo)" : "Mark as applied"}
              active={j.decision === "applied"}
              disabled={busy}
              onClick={() => toggleDecision("applied")}
            >
              <CheckCircle2 />
            </IconAction>
            {j.filtered_reason && j.decision === null && (
              <IconAction
                label="This actually fits: keep it despite the rule"
                active={false}
                disabled={busy}
                onClick={() => onDecide(j, "saved")}
              >
                <ThumbsUp />
              </IconAction>
            )}
            <IconAction
              label={`Hide ${j.employer_name} from My hunt`}
              active={false}
              disabled={busy}
              onClick={() => onMute(j)}
            >
              <Ban />
            </IconAction>
            <IconAction
              label={j.decision === "ruled_out" ? "Ruled out (click to undo)" : "Rule out"}
              active={j.decision === "ruled_out"}
              tone="danger"
              disabled={busy}
              onClick={() => toggleDecision("ruled_out")}
            >
              <EyeOff />
            </IconAction>
            <a
              href={j.apply_url}
              target="_blank"
              rel="noreferrer"
              className={cn(buttonVariants({ variant: "primary", size: "sm" }), "ml-1")}
            >
              Apply <ExternalLink />
            </a>
          </div>
        </div>
      </div>
    </Card>
  );
}
