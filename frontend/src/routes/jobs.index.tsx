import { createFileRoute, Link, useNavigate } from "@tanstack/react-router";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { z } from "zod";
import { Fragment, useEffect, useState } from "react";
import { Search, Globe, MapPin, Download, Eye, SlidersHorizontal } from "lucide-react";
import { toast } from "sonner";
import { api, getSettings, useSettings, type Employer, type Job, type Page } from "@/lib/api";
import { SavedSearches } from "@/components/saved-searches";
import { JobDrawer } from "@/components/job-drawer";
import { Combobox } from "@/components/combobox";
import {
  Badge,
  Button,
  Card,
  Empty,
  ErrorBox,
  Input,
  NoDeadlineBadge,
  PageHeader,
  Pager,
  RegionBadge,
  Segmented,
  Select,
  Skeleton,
  TH,
  TR,
} from "@/components/kit";
import { cn } from "@/lib/utils";
import { ago, daysUntil, fmt, fmtDay, isoDaysAgo } from "@/lib/format";

const search = z.object({
  q: z.string().optional(),
  employer_id: z.number().optional(),
  remote: z.enum(["true", "false"]).optional(),
  location: z.string().optional(),
  employment_type: z.string().optional(),
  since: z.enum(["24h", "7d", "30d"]).optional(),
  region: z.enum(["kenya", "other"]).optional(),
  role_first: z.enum(["false"]).optional(),
  fold: z.enum(["false"]).optional(), // duplicates are folded unless fold=false
  sort: z.string().optional(),
  offset: z.number().optional(),
});

export const Route = createFileRoute("/jobs/")({
  validateSearch: search,
  head: () => ({
    meta: [
      { title: "Jobs — Job Radar" },
      {
        name: "description",
        content: "Search and filter every job tracked across employer career pages.",
      },
      { property: "og:title", content: "Jobs — Job Radar" },
      {
        property: "og:description",
        content: "Search and filter every job tracked across employer career pages.",
      },
    ],
  }),
  component: JobsPage,
});

const LIMIT = 20;
const isNew = (j: Job) => Date.now() - new Date(j.first_seen_at).getTime() < 864e5;

/** The filters worth saving: everything except paging. */
const filtersOf = (s: z.infer<typeof search>): Record<string, unknown> => {
  const { offset: _offset, ...rest } = s;
  return Object.fromEntries(Object.entries(rest).filter(([, v]) => v !== undefined));
};

/** Same filters as the list, as a CSV file (fetched with the API key, then saved). */
async function downloadCsv(s: z.infer<typeof search>) {
  const { baseUrl, apiKey } = getSettings();
  const url = new URL(baseUrl + "/api/v1/jobs/export.csv");
  const { since, offset: _offset, role_first: _rf, fold, ...rest } = s;
  Object.entries(rest).forEach(([k, v]) => v !== undefined && url.searchParams.set(k, String(v)));
  if (fold !== "false") url.searchParams.set("collapse_duplicates", "true");
  if (since) url.searchParams.set("first_seen_from", isoDaysAgo(SINCE_DAYS[since]));
  try {
    const res = await fetch(url, { headers: apiKey ? { "X-API-Key": apiKey } : {} });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const blob = await res.blob();
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = "job-radar-jobs.csv";
    a.click();
    URL.revokeObjectURL(a.href);
  } catch (e) {
    toast.error(`Export failed: ${e instanceof Error ? e.message : String(e)}`);
  }
}
const closesIn = (iso: string) => {
  const d = daysUntil(iso);
  return d === 0 ? "today" : d === 1 ? "tomorrow" : `in ${d} days`;
};
const SINCE_DAYS = { "24h": 1, "7d": 7, "30d": 30 } as const;

function JobsPage() {
  const s = Route.useSearch();
  const nav = useNavigate({ from: "/jobs/" });
  const { baseUrl } = useSettings();
  const set = (patch: Partial<z.infer<typeof search>>) =>
    nav({ search: (p) => ({ ...p, offset: undefined, ...patch }), replace: true });

  const [q, setQ] = useState(s.q ?? "");
  const [moreOpen, setMoreOpen] = useState(false);
  const [previewId, setPreviewId] = useState<number | null>(null);
  // Filters tucked into "More": count the ones that are not at their default.
  const extraActive = [s.employment_type, s.since, s.fold, s.role_first, s.remote, s.sort].filter(
    Boolean,
  ).length;
  useEffect(() => {
    if (extraActive > 0) setMoreOpen(true);
  }, [extraActive]);
  useEffect(() => {
    const t = setTimeout(() => {
      if (q !== (s.q ?? "")) set({ q: q || undefined });
    }, 350);
    return () => clearTimeout(t);
    // Debounce only on typing: re-running when the URL changes (e.g. back button) would push the stale input back.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [q]);

  const employers = useQuery({
    queryKey: ["employers-with-jobs", baseUrl],
    queryFn: () =>
      api<Page<Employer>>("/api/v1/employers", { query: { limit: 100, with_jobs: true } }),
  });
  const jobs = useQuery({
    queryKey: ["jobs", baseUrl, s],
    queryFn: () => {
      const { since, ...filters } = s;
      return api<Page<Job>>("/api/v1/jobs", {
        query: {
          ...filters,
          // Picking a sort means "order by this", so it must not sit under the role-first grouping.
          role_first: s.sort ? "false" : s.role_first,
          kenya_first: s.sort ? false : undefined,
          fold: undefined,
          collapse_duplicates: s.fold === "false" ? undefined : true,
          first_seen_from: since ? isoDaysAgo(SINCE_DAYS[since]) : undefined,
          limit: LIMIT,
        },
      });
    },
    placeholderData: keepPreviousData,
  });

  // On a first scan every job is "new": a badge on every row says nothing, so hide it then.
  const pageItems = jobs.data?.items ?? [];
  const showNew = pageItems.length > 0 && pageItems.filter(isNew).length / pageItems.length < 0.7;

  return (
    <>
      <JobDrawer jobId={previewId} onClose={() => setPreviewId(null)} />
      <PageHeader
        title="Jobs"
        sub={
          jobs.data
            ? `${jobs.data.total.toLocaleString()} matching postings`
            : "Search across all tracked boards"
        }
        action={
          <div className="flex flex-wrap items-center gap-2">
            <SavedSearches
              page="jobs"
              params={filtersOf(s)}
              onApply={(p) =>
                nav({
                  search: () => search.parse({ ...p }),
                  replace: true,
                })
              }
            />
            <Button onClick={() => downloadCsv(s)} aria-label="Export CSV">
              <Download />
              Export CSV
            </Button>
            <Segmented
              label="Region"
              value={s.region ?? "all"}
              onChange={(v) => set({ region: v === "all" ? undefined : v })}
              options={[
                { value: "all", label: "Kenya first" },
                { value: "kenya", label: "Kenya only" },
                { value: "other", label: "Outside Kenya" },
              ]}
            />
          </div>
        }
      />
      <Card className="mb-4 p-3">
        <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-4">
          <div className="relative">
            <Search className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-muted-foreground" />
            <Input
              className="pl-9"
              placeholder="Title, description or employer…"
              value={q}
              onChange={(e) => setQ(e.target.value)}
            />
          </div>
          <Combobox
            value={s.employer_id ? String(s.employer_id) : ""}
            onChange={(v) => set({ employer_id: v ? Number(v) : undefined })}
            allLabel="All employers"
            searchPlaceholder="Search employers…"
            options={(employers.data?.items ?? []).map((e) => ({
              value: String(e.id),
              label: e.name,
            }))}
          />
          <Input
            placeholder="Location"
            defaultValue={s.location}
            onBlur={(e) => set({ location: e.target.value || undefined })}
            onKeyDown={(e) =>
              e.key === "Enter" && set({ location: e.currentTarget.value || undefined })
            }
          />
          <Button
            type="button"
            aria-expanded={moreOpen}
            onClick={() => setMoreOpen((o) => !o)}
            className="justify-between"
          >
            <span className="flex items-center gap-2">
              <SlidersHorizontal />
              More filters &amp; view
            </span>
            {extraActive > 0 && <Badge tone="primary">{extraActive}</Badge>}
          </Button>
        </div>
        {moreOpen && (
          <div className="mt-2 grid gap-2 border-t border-border pt-2 sm:grid-cols-2 lg:grid-cols-4">
            <Input
              placeholder="Employment type (e.g. Full-time)"
              defaultValue={s.employment_type}
              onBlur={(e) => set({ employment_type: e.target.value || undefined })}
              onKeyDown={(e) =>
                e.key === "Enter" && set({ employment_type: e.currentTarget.value || undefined })
              }
            />
            <Select
              value={s.since ?? ""}
              onChange={(e) =>
                set({ since: (e.target.value || undefined) as "24h" | "7d" | "30d" | undefined })
              }
            >
              <option value="">First seen: any time</option>
              <option value="24h">First seen: last 24h</option>
              <option value="7d">First seen: last 7 days</option>
              <option value="30d">First seen: last 30 days</option>
            </Select>
            <Select
              value={s.fold ?? ""}
              onChange={(e) => set({ fold: e.target.value === "false" ? "false" : undefined })}
            >
              <option value="">Fold duplicate postings</option>
              <option value="false">Show every posting</option>
            </Select>
            <Select
              value={s.role_first ?? ""}
              onChange={(e) =>
                set({ role_first: e.target.value === "false" ? "false" : undefined })
              }
            >
              <option value="">Related to my role first</option>
              <option value="false">Don’t prioritise my role</option>
            </Select>
            <Select
              value={s.remote ?? ""}
              onChange={(e) =>
                set({ remote: (e.target.value || undefined) as "true" | "false" | undefined })
              }
            >
              <option value="">Any setup</option>
              <option value="true">Remote</option>
              <option value="false">On-site</option>
            </Select>
            <Select
              value={s.sort ?? ""}
              onChange={(e) => set({ sort: e.target.value || undefined })}
            >
              <option value="">Best match (my role, then newest)</option>
              <option value="-first_seen_at">Newest fetched first</option>
              <option value="first_seen_at">Oldest fetched first</option>
              <option value="-last_seen_at">Recently seen</option>
              <option value="title">Title A–Z</option>
              <option value="-title">Title Z–A</option>
            </Select>
          </div>
        )}
      </Card>

      <Card
        className={
          jobs.isFetching && !jobs.isLoading
            ? "opacity-70 transition-opacity"
            : "transition-opacity"
        }
      >
        {jobs.isLoading ? (
          <div className="space-y-2 p-4">
            {Array.from({ length: 6 }).map((_, i) => (
              <Skeleton key={i} className="h-16" />
            ))}
          </div>
        ) : jobs.isError ? (
          <ErrorBox error={jobs.error} onRetry={() => jobs.refetch()} />
        ) : !jobs.data?.items.length ? (
          <Empty title="No jobs match these filters">
            Try widening your search
            {s.region === "kenya" ? " or switch to “Kenya first” to include other regions" : ""}.
          </Empty>
        ) : (
          <>
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr className="border-b border-border">
                    <th className={TH}>Job</th>
                    <th className={TH}>Location</th>
                    <th className={TH}>Posted</th>
                    <th className={TH}>Closes</th>
                    <th className={TH}>Tags</th>
                    <th className={cn(TH, "text-right")}>Seen</th>
                    <th className={cn(TH, "text-right")}>View</th>
                  </tr>
                </thead>
                <tbody>
                  {jobs.data.items.map((j, i, all) => {
                    const left = daysUntil(j.expires_at);
                    const soon = left !== null && left <= 3;
                    return (
                      <Fragment key={j.id}>
                        {!s.region &&
                          !s.sort &&
                          !j.is_kenya &&
                          (i === 0 || all[i - 1]?.is_kenya) && (
                            <tr className="border-b border-border bg-muted/40">
                              <td colSpan={7} className="eyebrow px-5 py-2">
                                Outside Kenya · secondary results
                              </td>
                            </tr>
                          )}
                        <tr
                          className={cn(TR, "group", !j.is_kenya && "opacity-80 hover:opacity-100")}
                        >
                          <td
                            className={cn(
                              "min-w-[12rem] max-w-[20rem] border-l-2 py-2.5 pl-5 pr-3 align-middle",
                              j.is_kenya ? "border-l-primary" : "border-l-transparent",
                            )}
                          >
                            <Link
                              to="/jobs/$jobId"
                              params={{ jobId: String(j.id) }}
                              className="block truncate font-medium text-foreground hover:text-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring/50"
                              title={j.title}
                            >
                              {j.title}
                            </Link>
                            <p className="truncate text-[12px] text-muted-foreground">
                              <span className="text-foreground/80">{j.employer_name}</span>
                              {j.department && <span> · {j.department}</span>}
                              {j.salary_text && (
                                <span className="font-mono"> · {j.salary_text}</span>
                              )}
                            </p>
                          </td>
                          <td className="min-w-[7rem] max-w-[10rem] px-3 py-2.5 align-middle text-[13px] text-muted-foreground">
                            <span className="flex flex-wrap items-center gap-x-2 gap-y-0.5">
                              {j.location && (
                                <span className="flex items-center gap-1">
                                  <MapPin className="size-3 shrink-0" />
                                  {j.location}
                                </span>
                              )}
                              {j.is_remote && (
                                <span className="flex items-center gap-1 text-primary">
                                  <Globe className="size-3" />
                                  Remote
                                </span>
                              )}
                              {!j.location && !j.is_remote && "—"}
                            </span>
                          </td>
                          <td className="whitespace-nowrap px-3 py-2.5 align-middle text-[13px] text-muted-foreground">
                            {j.posted_at ? (
                              fmtDay(j.posted_at, "MMM d, yyyy")
                            ) : (
                              <span
                                className="text-muted-foreground/70"
                                title="The employer shows no posting date; this is when Job Radar first saw it"
                              >
                                seen {fmt(j.first_seen_at, "MMM d")}
                              </span>
                            )}
                          </td>
                          <td
                            className={cn(
                              "whitespace-nowrap px-3 py-2.5 align-middle text-[13px]",
                              soon ? "font-medium text-warning" : "text-muted-foreground",
                            )}
                          >
                            {j.expires_at ? (
                              <>
                                {fmtDay(j.expires_at, "MMM d, yyyy")}
                                {soon && (
                                  <span className="block text-[11px]">
                                    {closesIn(j.expires_at)}
                                  </span>
                                )}
                              </>
                            ) : (
                              <NoDeadlineBadge compact />
                            )}
                          </td>
                          <td className="min-w-[10rem] px-3 py-2.5 align-middle">
                            <div className="flex flex-wrap items-center gap-1.5">
                              {j.role_match && <Badge tone="success">your role</Badge>}
                              {/* Region only where it tells rows apart; "new" only when not everything is. */}
                              {!j.is_kenya && s.region !== "other" && (
                                <RegionBadge isKenya={false} />
                              )}
                              {showNew && isNew(j) && <Badge tone="primary">new</Badge>}
                              {j.employment_type && <Badge>{j.employment_type}</Badge>}
                              {j.duplicates > 0 && (
                                <span
                                  className="text-xs text-muted-foreground"
                                  title="Other postings of the same role at this employer, folded in"
                                >
                                  +{j.duplicates} duplicate{j.duplicates > 1 ? "s" : ""}
                                </span>
                              )}
                            </div>
                          </td>
                          <td
                            className="whitespace-nowrap px-3 py-2.5 text-right align-middle font-mono text-[11px] text-muted-foreground"
                            title={fmt(j.first_seen_at)}
                          >
                            {ago(j.first_seen_at)}
                          </td>
                          <td className="sticky right-0 z-10 bg-card px-3 py-2.5 text-right align-middle shadow-[-10px_0_12px_-12px_rgb(0_0_0/0.45)] group-even:bg-[color-mix(in_oklab,var(--muted)_40%,var(--card))] group-hover:bg-[color-mix(in_oklab,var(--muted)_60%,var(--card))]">
                            <button
                              type="button"
                              aria-label={`Preview ${j.title}`}
                              title="Preview"
                              onClick={() => setPreviewId(j.id)}
                              className="inline-flex size-8 items-center justify-center rounded-md border border-border text-muted-foreground transition-colors duration-150 hover:border-primary/40 hover:bg-primary-tint hover:text-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring/50 [&_svg]:size-4"
                            >
                              <Eye strokeWidth={1.75} />
                            </button>
                          </td>
                        </tr>
                      </Fragment>
                    );
                  })}
                </tbody>
              </table>
            </div>
            <Pager
              total={jobs.data.total}
              limit={LIMIT}
              offset={s.offset ?? 0}
              onChange={(o) => nav({ search: (p) => ({ ...p, offset: o || undefined }) })}
            />
          </>
        )}
      </Card>
    </>
  );
}
