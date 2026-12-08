import { Link } from "@tanstack/react-router";
import { useQuery } from "@tanstack/react-query";
import { api, useSettings } from "@/lib/api";
import { countdown, type HuntResponse } from "@/lib/hunt";
import { Card, CardHeader } from "@/components/kit";
import { cn } from "@/lib/utils";
import { Send } from "lucide-react";
import { useSendBestMatches } from "@/lib/best-matches";

/** The best open matches you have not acted on yet: the first thing worth doing today. */
export function TopMatches() {
  const { baseUrl } = useSettings();
  const q = useQuery({
    queryKey: ["hunt", baseUrl],
    queryFn: () => api<HuntResponse>("/api/v1/hunt"),
    refetchOnWindowFocus: false,
  });
  const send = useSendBestMatches();
  const best = (q.data?.items ?? [])
    .filter(
      (j) =>
        !j.filtered_reason &&
        j.decision === null &&
        j.category_id !== null &&
        j.verification === "confirmed",
    )
    .sort((a, b) => b.score - a.score)
    .slice(0, 5);
  if (best.length === 0) return null;
  return (
    <Card className="mb-6">
      <CardHeader
        title="Best matches to look at"
        sub="Open, in your role groups, not yet saved or applied"
        action={
          <div className="flex items-center gap-3">
            <button
              type="button"
              disabled={send.isPending}
              onClick={() => send.mutate()}
              className="inline-flex items-center gap-1 text-xs text-primary hover:underline disabled:opacity-50"
              title="Send these to the bell and any channel that is on (e-mail, pop-up)"
            >
              <Send className="size-3" />
              {send.isPending ? "Sending…" : "Send me these"}
            </button>
            <Link to="/hunt" className="text-xs text-primary hover:underline">
              See all in My hunt
            </Link>
          </div>
        }
      />
      <ul className="divide-y divide-border">
        {best.map((j) => (
          <li key={j.job_id} className="flex items-center gap-3 px-5 py-2.5 text-sm">
            <span className="w-8 shrink-0 font-mono text-xs" title="Fit score">
              {j.score}
            </span>
            <a
              href={j.apply_url}
              target="_blank"
              rel="noreferrer"
              className="min-w-0 flex-1 truncate hover:text-primary"
              title={j.title}
            >
              <span className="font-medium">{j.title}</span>
              <span className="text-muted-foreground"> · {j.employer_name}</span>
            </a>
            {j.cv_match?.score != null && (
              <span className="hidden shrink-0 text-xs text-muted-foreground sm:inline">
                CV {j.cv_match.score}%
              </span>
            )}
            <span
              className={cn(
                "shrink-0 text-xs",
                j.days_left !== null && j.days_left <= 7 ? "text-warning" : "text-muted-foreground",
              )}
            >
              {countdown(j.days_left)}
            </span>
          </li>
        ))}
      </ul>
    </Card>
  );
}
