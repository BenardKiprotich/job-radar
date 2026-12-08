import { createFileRoute } from "@tanstack/react-router";
import { useQuery } from "@tanstack/react-query";
import { useMemo, useState } from "react";
import { api, useSettings, type Region, type TimeToClose, type Trends } from "@/lib/api";
import type { HuntResponse } from "@/lib/hunt";
import {
  Card,
  CardHeader,
  Empty,
  ErrorBox,
  PageHeader,
  Segmented,
  Skeleton,
  StatCard,
} from "@/components/kit";
import { Donut } from "@/components/donut";
import { FunnelCard } from "@/components/funnel-card";
import { fmtDay } from "@/lib/format";

export const Route = createFileRoute("/trends")({
  head: () => ({
    meta: [
      { title: "Trends — Job Radar" },
      { name: "description", content: "How hiring moves week by week." },
      { property: "og:title", content: "Trends — Job Radar" },
      { property: "og:description", content: "How hiring moves week by week." },
    ],
  }),
  component: TrendsPage,
});

const WEEKS = 12;

function TrendsPage() {
  const { baseUrl } = useSettings();
  const [region, setRegion] = useState<Region | "all">("kenya");
  const r = region === "all" ? undefined : region;

  const trends = useQuery({
    queryKey: ["trends", baseUrl, region],
    queryFn: () => api<Trends>("/api/v1/stats/trends", { query: { weeks: WEEKS, region: r } }),
  });
  const ttc = useQuery({
    queryKey: ["time-to-close", baseUrl, region],
    queryFn: () =>
      api<{ items: TimeToClose[] }>("/api/v1/stats/time-to-close", { query: { region: r } }),
  });
  const hunt = useQuery({
    queryKey: ["hunt", baseUrl],
    queryFn: () => api<HuntResponse>("/api/v1/hunt"),
    refetchOnWindowFocus: false,
  });

  const groups = useMemo(() => {
    const items = (hunt.data?.items ?? []).filter(
      (j) =>
        !j.filtered_reason &&
        (region === "all" || (region === "kenya") === (j.location_tier !== "outside Kenya")),
    );
    return (hunt.data?.categories ?? []).map((c) => ({
      name: c.name,
      count: items.filter((j) => j.category_id === c.id).length,
    }));
  }, [hunt.data, region]);

  const totalNew = trends.data?.new_per_week.reduce((a, b) => a + b, 0) ?? 0;
  const totalClosed = trends.data?.closed_per_week.reduce((a, b) => a + b, 0) ?? 0;
  const newWeeks = trends.data?.new_per_week ?? [];
  const thisWeek = newWeeks.at(-1) ?? 0;
  const lastWeek = newWeeks.at(-2) ?? 0;
  const top = trends.data?.employers[0];

  return (
    <>
      <PageHeader
        title="Trends"
        sub={`Last ${WEEKS} weeks · history builds up as you keep scanning`}
        action={
          <Segmented
            label="Region"
            value={region}
            onChange={setRegion}
            options={[
              { value: "kenya", label: "Kenya" },
              { value: "other", label: "Outside Kenya" },
              { value: "all", label: "All" },
            ]}
          />
        }
      />

      <FunnelCard />

      <div className="mb-6 grid grid-cols-2 gap-3 lg:grid-cols-4">
        <StatCard
          label="New postings"
          value={totalNew.toLocaleString()}
          hint={`first seen in the last ${WEEKS} weeks`}
          tone="success"
          loading={trends.isLoading}
        />
        <StatCard
          label="Closed postings"
          value={totalClosed.toLocaleString()}
          hint="detected as gone from employer pages"
          tone="info"
          loading={trends.isLoading}
        />
        <StatCard
          label="New this week"
          value={thisWeek.toLocaleString()}
          hint={
            thisWeek === lastWeek
              ? "same as last week"
              : `${thisWeek > lastWeek ? "up" : "down"} ${Math.abs(thisWeek - lastWeek)} on last week (${lastWeek})`
          }
          tone="primary"
          loading={trends.isLoading}
        />
        <StatCard
          label="Busiest employer"
          value={top ? String(top.total) : "—"}
          hint={top ? `${top.employer_name}, new postings` : "no history yet"}
          tone="neutral"
          loading={trends.isLoading}
        />
      </div>

      <Card className="mb-4">
        <CardHeader
          title="New and closed postings per week"
          sub="Postings first seen vs postings detected as gone"
        />
        <div className="p-5">
          {trends.isLoading ? (
            <Skeleton className="h-40" />
          ) : trends.isError ? (
            <ErrorBox error={trends.error} onRetry={() => trends.refetch()} />
          ) : totalNew === 0 && trends.data?.closed_per_week.every((n) => n === 0) ? (
            <Empty title="No history yet">Scan a few times and weekly numbers appear here.</Empty>
          ) : (
            trends.data && <WeeklyBars data={trends.data} />
          )}
        </div>
      </Card>

      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader title="Busiest employers" sub="New postings per week, top 8" />
          <div className="divide-y divide-border">
            {(trends.data?.employers ?? []).map((e) => (
              <div key={e.employer_id} className="flex items-center gap-3 px-5 py-2.5">
                <span className="min-w-0 flex-1 truncate text-sm">{e.employer_name}</span>
                <Spark values={e.new_per_week} />
                <span className="w-8 text-right font-mono text-xs">{e.total}</span>
              </div>
            ))}
            {trends.data && trends.data.employers.length === 0 && (
              <p className="px-5 py-6 text-sm text-muted-foreground">Nothing in this period.</p>
            )}
          </div>
        </Card>

        <Card>
          <CardHeader
            title="How long postings stay open"
            sub="Median days until a posting disappears (3+ closed postings)"
          />
          <div className="divide-y divide-border">
            {(ttc.data?.items ?? []).map((e) => (
              <div key={e.employer_id} className="flex items-center gap-3 px-5 py-2.5 text-sm">
                <span className="min-w-0 flex-1 truncate">{e.employer_name}</span>
                <span className="font-mono text-xs text-muted-foreground">
                  {e.closed_jobs} closed
                </span>
                <span className="w-16 text-right font-mono text-xs">{e.median_days} d</span>
              </div>
            ))}
            {ttc.data && ttc.data.items.length === 0 && (
              <p className="px-5 py-6 text-sm text-muted-foreground">
                Not enough closed postings yet — this fills in after a few weeks of scanning.
              </p>
            )}
          </div>
        </Card>
      </div>

      <Card className="mt-4">
        <CardHeader title="Open jobs by role group" sub="Live jobs inside your criteria" />
        {groups.some((g) => g.count > 0) ? (
          <Donut
            data={groups.map((g) => ({ name: g.name, value: g.count }))}
            totalLabel="open jobs"
          />
        ) : (
          <Empty title="No open jobs in your role groups">
            Scan again, or widen your role profile.
          </Empty>
        )}
      </Card>
    </>
  );
}

function WeeklyBars({ data }: { data: Trends }) {
  const max = Math.max(1, ...data.new_per_week, ...data.closed_per_week);
  return (
    <div>
      <div
        className="flex h-40 items-end gap-2"
        role="img"
        aria-label="New and closed postings per week"
      >
        {data.weeks.map((w, i) => (
          <div
            key={w}
            className="flex h-full min-w-0 flex-1 flex-col items-center justify-end gap-1"
          >
            <div className="flex h-full w-full items-end justify-center gap-0.5">
              <span
                title={`${data.new_per_week[i]} new`}
                className="w-1/2 max-w-4 rounded-t bg-primary/80"
                style={{ height: `${((data.new_per_week[i] ?? 0) / max) * 100}%`, minHeight: 2 }}
              />
              <span
                title={`${data.closed_per_week[i]} closed`}
                className="w-1/2 max-w-4 rounded-t bg-muted-foreground/50"
                style={{ height: `${((data.closed_per_week[i] ?? 0) / max) * 100}%`, minHeight: 2 }}
              />
            </div>
            <span className="truncate text-[11px] text-muted-foreground">{fmtDay(w, "d MMM")}</span>
          </div>
        ))}
      </div>
      <p className="mt-3 flex gap-4 text-xs text-muted-foreground">
        <span className="flex items-center gap-1.5">
          <span className="size-2 rounded-sm bg-primary/80" /> New
        </span>
        <span className="flex items-center gap-1.5">
          <span className="size-2 rounded-sm bg-muted-foreground/50" /> Closed
        </span>
      </p>
    </div>
  );
}

function Spark({ values }: { values: number[] }) {
  const max = Math.max(1, ...values);
  return (
    <div className="flex h-5 items-end gap-0.5" aria-hidden>
      {values.map((v, i) => (
        <span
          key={i}
          className="w-1 rounded-sm bg-primary/70"
          style={{ height: `${Math.max(8, (v / max) * 100)}%`, opacity: v === 0 ? 0.25 : 1 }}
        />
      ))}
    </div>
  );
}
