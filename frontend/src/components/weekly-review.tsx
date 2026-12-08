import { useQuery } from "@tanstack/react-query";
import { api, useSettings, type WeekStats, type WeeklyReview } from "@/lib/api";
import { Card, CardHeader } from "@/components/kit";
import { cn } from "@/lib/utils";

const ROWS: { key: keyof WeekStats; label: string }[] = [
  { key: "new_matches", label: "New matches" },
  { key: "saved", label: "Saved" },
  { key: "applied", label: "Applied" },
  { key: "interviews", label: "Interviews" },
  { key: "offers", label: "Offers" },
  { key: "rejected", label: "Rejected" },
];

function Delta({ now, before, good }: { now: number; before: number; good: boolean }) {
  const diff = now - before;
  if (diff === 0)
    return <span className="text-[12px] text-muted-foreground">same as last week</span>;
  const better = good ? diff > 0 : diff < 0;
  return (
    <span className={cn("text-[12px]", better ? "text-success" : "text-muted-foreground")}>
      {diff > 0 ? "▲" : "▼"} {Math.abs(diff)} vs last week ({before})
    </span>
  );
}

/** This week against last week: how your hunt is moving. Hidden until there is anything to show. */
export function WeeklyReviewCard() {
  const { baseUrl } = useSettings();
  const q = useQuery({
    queryKey: ["weekly-review", baseUrl],
    queryFn: () => api<WeeklyReview>("/api/v1/hunt/weekly-review"),
  });
  const d = q.data;
  if (!d) return null;
  const total = (w: WeekStats) => Object.values(w).reduce((a, b) => a + b, 0);
  if (total(d.this_week) + total(d.last_week) === 0) return null;
  return (
    <Card className="mb-6">
      <CardHeader title="Your week" sub="Monday until now, compared with the week before" />
      <div className="grid grid-cols-2 gap-3 p-4 sm:grid-cols-3 lg:grid-cols-6">
        {ROWS.map(({ key, label }) => (
          <div key={key} className="rounded-lg border border-border bg-card p-3">
            <p className="text-[11px] font-medium uppercase tracking-[0.05em] text-muted-foreground">
              {label}
            </p>
            <p
              className={cn(
                "mt-1 text-lg font-semibold tabular-nums",
                key === "offers" && d.this_week[key] > 0 && "text-success",
              )}
            >
              {d.this_week[key]}
            </p>
            <Delta now={d.this_week[key]} before={d.last_week[key]} good={key !== "rejected"} />
          </div>
        ))}
      </div>
    </Card>
  );
}
