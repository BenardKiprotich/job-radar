import { useFunnel } from "@/lib/apply";
import { Card, CardHeader, ErrorBox, Skeleton, StatCard } from "@/components/kit";
import { fmtDay } from "@/lib/format";

const pct = (r: number | null) => (r === null ? "—" : `${Math.round(r * 100)}%`);

/** Your own applications: how many reached an interview or an offer, and who answers fast. */
export function FunnelCard() {
  const q = useFunnel();
  if (q.isError) return <ErrorBox error={q.error} onRetry={() => q.refetch()} />;
  const f = q.data;
  const stage = (name: string) => f?.stages.find((s) => s.stage === name);
  const peak = Math.max(1, ...(f?.weekly.map((w) => w.applications) ?? [1]));
  return (
    <section aria-label="My applications" className="mb-6">
      <h2 className="mb-3 text-sm font-semibold">My applications</h2>
      <div className="mb-3 grid grid-cols-2 gap-3 lg:grid-cols-4">
        <StatCard
          label="Applied"
          value={f ? String(f.applications) : "—"}
          hint={f ? `${f.waiting} still waiting, ${f.rejected} rejected` : undefined}
          tone="primary"
          loading={q.isLoading}
        />
        <StatCard
          label="Reached interview"
          value={f ? String(stage("interview")?.count ?? 0) : "—"}
          hint={
            f ? `${pct(stage("interview")?.rate_from_previous ?? null)} of applications` : undefined
          }
          tone="success"
          loading={q.isLoading}
        />
        <StatCard
          label="Offers"
          value={f ? String(stage("offer")?.count ?? 0) : "—"}
          hint={f ? `${pct(stage("offer")?.rate_from_previous ?? null)} of interviews` : undefined}
          tone="info"
          loading={q.isLoading}
        />
        <StatCard
          label="Typical wait for an answer"
          value={f?.median_days_to_response != null ? `${f.median_days_to_response} d` : "—"}
          hint="median days from applying to an interview or rejection"
          tone="neutral"
          loading={q.isLoading}
        />
      </div>
      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader title="By employer" sub="Where your applications stand" />
          <div className="p-4">
            {q.isLoading ? (
              <Skeleton className="h-24" />
            ) : !f || f.by_employer.length === 0 ? (
              <p className="text-sm text-muted-foreground">
                Nothing applied for yet. Mark a job as applied in the tracker and it shows up here.
              </p>
            ) : (
              <table className="w-full text-left text-xs">
                <thead className="text-muted-foreground">
                  <tr>
                    <th className="py-1 pr-2 font-medium">Employer</th>
                    <th className="py-1 pr-2 font-medium">Applied</th>
                    <th className="py-1 pr-2 font-medium">Interview</th>
                    <th className="py-1 pr-2 font-medium">Offer</th>
                    <th className="py-1 pr-2 font-medium">Rejected</th>
                    <th className="py-1 pr-2 font-medium">Waiting</th>
                    <th className="py-1 font-medium">Answer in</th>
                  </tr>
                </thead>
                <tbody>
                  {f.by_employer.map((e) => (
                    <tr key={e.employer_id} className="border-t border-border">
                      <td className="py-1.5 pr-2 font-medium">{e.employer_name}</td>
                      <td className="py-1.5 pr-2 tabular-nums">{e.applications}</td>
                      <td className="py-1.5 pr-2 tabular-nums">{e.interviews}</td>
                      <td className="py-1.5 pr-2 tabular-nums">{e.offers}</td>
                      <td className="py-1.5 pr-2 tabular-nums">{e.rejections}</td>
                      <td className="py-1.5 pr-2 tabular-nums">{e.waiting}</td>
                      <td className="py-1.5 tabular-nums">
                        {e.median_days_to_response === null
                          ? "—"
                          : `${e.median_days_to_response} d`}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>
        </Card>
        <Card>
          <CardHeader
            title="Applications per week"
            sub={
              f ? `Last 12 weeks · ${f.saved} saved · ${f.ruled_out} ruled out` : "Last 12 weeks"
            }
          />
          <div className="p-4">
            {q.isLoading ? (
              <Skeleton className="h-24" />
            ) : (
              <div
                className="flex h-24 items-end gap-1.5"
                role="img"
                aria-label="Applications per week"
              >
                {f?.weekly.map((w) => (
                  <div key={w.week_start} className="flex flex-1 flex-col items-center gap-1">
                    <div
                      className="w-full rounded-sm bg-primary/80"
                      style={{
                        height: `${Math.max(w.applications ? 8 : 2, (w.applications / peak) * 80)}px`,
                      }}
                      title={`Week of ${fmtDay(w.week_start)}: ${w.applications}`}
                    />
                  </div>
                ))}
              </div>
            )}
          </div>
        </Card>
      </div>
    </section>
  );
}
