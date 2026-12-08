import { createFileRoute, Link } from "@tanstack/react-router";
import { DigestPanel } from "@/components/digest-panel";
import { SetupChecklist } from "@/components/setup-checklist";
import { TopMatches } from "@/components/top-matches";
import { WeeklyReviewCard } from "@/components/weekly-review";
import { useQuery } from "@tanstack/react-query";
import { useState, type ReactNode } from "react";
import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { ArrowUpRight } from "lucide-react";
import {
  api,
  useSettings,
  type Job,
  type Page,
  type SkillsSummary,
  type StatsList,
  type Summary,
} from "@/lib/api";
import {
  Badge,
  Card,
  CardHeader,
  ErrorBox,
  Empty,
  PageHeader,
  RegionBadge,
  Segmented,
  Skeleton,
  Select,
  StatCard,
} from "@/components/kit";
import { ago, fmt, isoDaysAgo, num } from "@/lib/format";

export const Route = createFileRoute("/")({
  head: () => ({
    meta: [
      { title: "Overview — Job Radar" },
      {
        name: "description",
        content: "Live hiring signals: open jobs, new postings, trending titles and skills.",
      },
      { property: "og:title", content: "Overview — Job Radar" },
      {
        property: "og:description",
        content: "Live hiring signals: open jobs, new postings, trending titles and skills.",
      },
    ],
  }),
  component: Overview,
});

const RANGES = { 7: "Last 7 days", 30: "Last 30 days", 90: "Last 90 days" } as const;

function Overview() {
  const { baseUrl } = useSettings();
  const [days, setDays] = useState<7 | 30 | 90>(30);
  // Kenya is the primary market, so the dashboard starts scoped to it.
  const [scope, setScope] = useState<"kenya" | "all">("kenya");
  const region = scope === "kenya" ? "kenya" : undefined;
  const range = {
    from: isoDaysAgo(days),
    to: new Date().toISOString().slice(0, 19) + "Z",
    region,
  };
  const k = [baseUrl, days, scope];

  const summary = useQuery({
    queryKey: ["summary", baseUrl],
    queryFn: () => api<Summary>("/api/v1/stats/summary"),
  });
  const series = useQuery({
    queryKey: ["pot", ...k],
    queryFn: () =>
      api<StatsList<{ bucket_start: string; count: number }>>("/api/v1/stats/postings-over-time", {
        query: { interval: days > 30 ? "week" : "day", ...range },
      }),
  });
  const titles = useQuery({
    queryKey: ["titles", ...k],
    queryFn: () =>
      api<StatsList<{ title: string; count: number; role_match: boolean }>>(
        "/api/v1/stats/top-titles",
        {
          query: { limit: 8, ...range },
        },
      ),
  });
  const employers = useQuery({
    queryKey: ["temp", ...k],
    queryFn: () =>
      api<
        StatsList<{ employer_name?: string; name?: string; employer_id?: number; count: number }>
      >("/api/v1/stats/top-employers", { query: { limit: 8, ...range } }),
  });
  const [skillsScope, setSkillsScope] = useState<"all" | "roles">("all");
  const skills = useQuery({
    queryKey: ["skills", ...k, skillsScope],
    queryFn: () =>
      api<SkillsSummary>("/api/v1/stats/skills", {
        query: { limit: 8, scope: skillsScope, ...range },
      }),
  });
  const fresh = useQuery({
    queryKey: ["new", baseUrl, scope],
    queryFn: () => api<Page<Job>>("/api/v1/jobs/new", { query: { limit: 6, region } }),
  });

  const s = summary.data;
  const stats: {
    label: string;
    value: string;
    hint: string;
    tone: "primary" | "success" | "info" | "neutral" | "warning";
  }[] = [
    {
      label: "Open in Kenya",
      value: num(s?.kenya_open_jobs),
      hint: s ? `of ${num(s.open_jobs)} open in total` : "live on employers' pages",
      tone: "primary",
    },
    {
      label: "New in Kenya (24h)",
      // Right after the first scan everything is "new": say so instead of repeating the total.
      value:
        s && s.kenya_open_jobs > 0 && s.kenya_new_today >= s.kenya_open_jobs
          ? "first scan"
          : s
            ? "+" + num(s.kenya_new_today)
            : "—",
      hint: s ? `${num(s.new_today)} new across all regions` : "first seen since yesterday",
      tone: "success",
    },
    {
      label: "Open outside Kenya",
      value: s ? num(s.open_jobs - s.kenya_open_jobs) : "—",
      hint: "listed after Kenya results",
      tone: "neutral",
    },
    {
      label: "Closed today",
      value: s ? num(s.closed_today) : "—",
      hint: "no longer on the employer's page",
      tone: "info",
    },
    {
      label: "Active employers",
      value: num(s?.employers_count),
      hint: "sources scanned on every run",
      tone: "neutral",
    },
  ];

  return (
    <>
      <PageHeader
        title="Overview"
        sub={
          s?.last_successful_run_at
            ? `Last successful scan ${ago(s.last_successful_run_at)}`
            : "Hiring signals across tracked employers"
        }
        action={
          <div className="flex flex-wrap items-center gap-2">
            <Segmented
              label="Region"
              value={scope}
              onChange={setScope}
              options={[
                { value: "kenya", label: "Kenya" },
                { value: "all", label: "All regions" },
              ]}
            />
            <Select
              className="w-40"
              value={days}
              onChange={(e) => setDays(Number(e.target.value) as 7 | 30 | 90)}
            >
              {Object.entries(RANGES).map(([v, l]) => (
                <option key={v} value={v}>
                  {l}
                </option>
              ))}
            </Select>
          </div>
        }
      />

      {summary.isError ? (
        <Card className="mb-6">
          <ErrorBox error={summary.error} onRetry={() => summary.refetch()} />
        </Card>
      ) : (
        <div className="mb-6 grid grid-cols-2 gap-3 lg:grid-cols-5">
          {stats.map((st) => (
            <StatCard
              key={st.label}
              label={st.label}
              value={st.value}
              hint={st.hint}
              tone={st.tone}
              loading={summary.isLoading}
            />
          ))}
        </div>
      )}

      <SetupChecklist summary={s} />
      <DigestPanel />
      <TopMatches />
      <WeeklyReviewCard />

      <Card className="mb-6">
        <CardHeader title="Postings over time" sub="New jobs first seen per bucket" />
        <div className="h-64 p-4">
          {series.isLoading ? (
            <Skeleton className="h-full w-full" />
          ) : series.isError ? (
            <ErrorBox error={series.error} />
          ) : !series.data?.items.length ? (
            <Empty title="No postings in this range" />
          ) : series.data.items.filter((b) => b.count > 0).length < 3 ? (
            <Empty title="Not enough history for a trend yet">
              The chart appears once postings have been seen on at least three different days. Keep
              scanning and it fills in.
            </Empty>
          ) : (
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={series.data.items} margin={{ left: -20, right: 8, top: 8 }}>
                <defs>
                  <linearGradient id="g" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="0%" stopColor="var(--primary)" stopOpacity={0.4} />
                    <stop offset="100%" stopColor="var(--primary)" stopOpacity={0} />
                  </linearGradient>
                </defs>
                <CartesianGrid stroke="var(--border)" strokeDasharray="3 3" vertical={false} />
                <XAxis
                  dataKey="bucket_start"
                  tickFormatter={(v) => fmt(v, "MMM d")}
                  stroke="var(--muted-foreground)"
                  fontSize={11}
                  tickLine={false}
                  axisLine={false}
                />
                <YAxis
                  stroke="var(--muted-foreground)"
                  fontSize={11}
                  tickLine={false}
                  axisLine={false}
                  allowDecimals={false}
                />
                <Tooltip
                  contentStyle={{
                    background: "var(--popover)",
                    border: "1px solid var(--border)",
                    borderRadius: 8,
                    fontSize: 12,
                  }}
                  labelFormatter={(v) => fmt(v as string, "MMM d, yyyy")}
                />
                <Area
                  type="monotone"
                  dataKey="count"
                  stroke="var(--primary)"
                  strokeWidth={2}
                  fill="url(#g)"
                />
              </AreaChart>
            </ResponsiveContainer>
          )}
        </div>
      </Card>

      <div className="mb-6 grid gap-6 lg:grid-cols-2">
        <RankCard
          title="Top titles"
          q={titles}
          label={(r) => (
            <span className="inline-flex items-center gap-2">
              {r.title}
              {r.role_match && <Badge tone="success">your role</Badge>}
            </span>
          )}
        />
        <RankCard
          title="Top employers"
          q={employers}
          label={(r) => r.employer_name ?? r.name ?? `#${r.employer_id}`}
        />
      </div>

      <div className="grid gap-6 lg:grid-cols-5">
        <Card className="lg:col-span-3">
          <CardHeader
            title="Fresh on the radar"
            sub="First seen in the last 24h"
            action={
              <Link to="/jobs" className="text-xs text-primary hover:underline">
                All jobs →
              </Link>
            }
          />
          {fresh.isLoading ? (
            <div className="space-y-2 p-4">
              {[0, 1, 2].map((i) => (
                <Skeleton key={i} className="h-12" />
              ))}
            </div>
          ) : fresh.isError ? (
            <ErrorBox error={fresh.error} />
          ) : !fresh.data?.items.length ? (
            <Empty title="No new jobs today" />
          ) : (
            <ul className="divide-y divide-border">
              {fresh.data.items.map((j) => (
                <li key={j.id}>
                  <Link
                    to="/jobs/$jobId"
                    params={{ jobId: String(j.id) }}
                    className="group flex items-center justify-between gap-4 px-5 py-3 hover:bg-secondary/50"
                  >
                    <div className="min-w-0">
                      <p className="flex items-center gap-2 truncate text-sm font-medium">
                        <span className="truncate">{j.title}</span>
                        {scope === "all" && <RegionBadge isKenya={j.is_kenya} />}
                      </p>
                      <p className="truncate text-xs text-muted-foreground">
                        {j.employer_name} · {j.location ?? (j.is_remote ? "Remote" : "—")}
                      </p>
                    </div>
                    <span className="flex shrink-0 items-center gap-1 font-mono text-[11px] text-muted-foreground">
                      {ago(j.first_seen_at)}
                      <ArrowUpRight className="size-3 opacity-0 transition group-hover:opacity-100" />
                    </span>
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </Card>
        <Card className="lg:col-span-2">
          <CardHeader
            title="Skills mentioned in postings"
            sub="Counts postings, not market demand"
            action={
              <Segmented
                label="Skills scope"
                value={skillsScope}
                onChange={setSkillsScope}
                options={[
                  { value: "all", label: "All" },
                  { value: "roles", label: "My roles" },
                ]}
              />
            }
          />
          <div className="space-y-3 p-5">
            {skills.isLoading ? (
              <Skeleton className="h-32 w-full" />
            ) : skills.isError ? (
              <ErrorBox error={skills.error} />
            ) : !skills.data?.items.length ? (
              <Empty title="No skills detected">
                {skillsScope === "roles"
                  ? "No postings in your role groups in this range."
                  : "None of the tracked technologies appear in these postings."}
              </Empty>
            ) : (
              <>
                {skills.data.items.map((x) => (
                  <div key={x.skill}>
                    <div className="mb-1 flex items-baseline justify-between gap-3 text-sm">
                      <span className="truncate font-medium">{x.skill}</span>
                      <span className="shrink-0 font-mono text-xs text-muted-foreground">
                        {x.count} of {skills.data.jobs_considered} · {Math.round(x.share * 100)}%
                      </span>
                    </div>
                    <div className="h-1.5 overflow-hidden rounded-full bg-muted">
                      <div
                        className="h-full rounded-full bg-primary/80"
                        style={{ width: `${Math.max(x.share * 100, 2)}%` }}
                      />
                    </div>
                    <p className="mt-1 text-[11px] text-muted-foreground">
                      {x.required_count} required/stated · {x.advantage_count} added advantage
                    </p>
                  </div>
                ))}
                <p className="border-t border-border pt-3 text-[11px] leading-relaxed text-muted-foreground">
                  Based on {skills.data.jobs_considered} postings
                  {skills.data.jobs_without_description > 0 &&
                    `; ${skills.data.jobs_without_description} have no description text and can’t match`}
                  . “Added advantage” is detected from phrases like “preferred” or “an advantage”
                  and is approximate.
                </p>
              </>
            )}
          </div>
        </Card>
      </div>
    </>
  );
}

function RankCard<T extends { count: number }>({
  title,
  q,
  label,
}: {
  title: string;
  q: { data?: StatsList<T> | undefined; isLoading: boolean; isError: boolean; error: unknown };
  label: (r: T) => ReactNode;
}) {
  const items = q.data?.items ?? [];
  const max = Math.max(1, ...items.map((i) => i.count));
  return (
    <Card>
      <CardHeader title={title} />
      <div className="space-y-3 p-5">
        {q.isLoading ? (
          [0, 1, 2, 3].map((i) => <Skeleton key={i} className="h-6" />)
        ) : q.isError ? (
          <ErrorBox error={q.error} />
        ) : !items.length ? (
          <Empty title="No data in this range" />
        ) : (
          items.map((r, i) => (
            <div key={i}>
              <div className="mb-1 flex justify-between gap-3 text-sm">
                <span className="min-w-0 truncate capitalize">{label(r)}</span>
                <span className="font-mono text-muted-foreground">{r.count}</span>
              </div>
              <div className="h-1.5 overflow-hidden rounded-full bg-muted">
                <div
                  className="h-full rounded-full bg-primary/80"
                  style={{ width: `${(r.count / max) * 100}%` }}
                />
              </div>
            </div>
          ))
        )}
      </div>
    </Card>
  );
}
