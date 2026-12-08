import { Link } from "@tanstack/react-router";
import { useQuery } from "@tanstack/react-query";
import { Check, Circle } from "lucide-react";
import { api, useSettings, type Summary } from "@/lib/api";
import { Button, Card, CardHeader } from "@/components/kit";
import { useStoredState } from "@/lib/stored";

interface Step {
  done: boolean;
  label: string;
  hint: string;
  to?: "/settings" | "/employers" | "/ingestion";
  tab?: "hunt";
}

/** First-run guide: shows until the basics are set up (or you dismiss it). */
export function SetupChecklist({ summary }: { summary: Summary | undefined }) {
  const { baseUrl } = useSettings();
  const [dismissed, setDismissed, ready] = useStoredState<boolean>(
    "jobradar:setup-dismissed",
    false,
  );
  const prefs = useQuery({
    queryKey: ["preferences", baseUrl],
    queryFn: () => api<{ hunt_profile_is_custom: boolean }>("/api/v1/preferences"),
  });
  const cv = useQuery({
    queryKey: ["cv", baseUrl],
    queryFn: () => api<{ is_custom: boolean; text: string | null }>("/api/v1/preferences/cv"),
  });
  if (!ready || dismissed || !summary || !prefs.data || !cv.data) return null;

  const steps: Step[] = [
    {
      done: summary.employers_count > 0,
      label: "Track some employers",
      hint: "Add the companies you want to follow.",
      to: "/employers",
    },
    {
      done: summary.last_successful_run_at !== null,
      label: "Run your first scan",
      hint: "Use “Scan now” in the sidebar to fetch their jobs.",
      to: "/ingestion",
    },
    {
      done: cv.data.is_custom,
      label: "Review your CV",
      hint: cv.data.text
        ? "A default CV is in use for the CV match. Edit it so matches reflect you."
        : "Paste your CV so each job shows how well you match.",
      to: "/settings",
      tab: "hunt",
    },
    {
      done: prefs.data.hunt_profile_is_custom,
      label: "Tune your role profile",
      hint: "Set the role keywords and groups that count as your kind of job.",
      to: "/settings",
      tab: "hunt",
    },
  ];
  const left = steps.filter((s) => !s.done).length;
  if (left === 0) return null;

  return (
    <Card className="mb-6 border-primary/30">
      <CardHeader
        title="Finish setting up"
        sub={`${steps.length - left} of ${steps.length} done`}
        action={
          <Button size="sm" variant="ghost" onClick={() => setDismissed(true)}>
            Dismiss
          </Button>
        }
      />
      <ul className="divide-y divide-border">
        {steps.map((s) => (
          <li key={s.label} className="flex items-center gap-3 px-5 py-2.5 text-sm">
            {s.done ? (
              <Check className="size-4 shrink-0 text-success" aria-label="Done" />
            ) : (
              <Circle className="size-4 shrink-0 text-muted-foreground" aria-label="To do" />
            )}
            <span className="min-w-0 flex-1">
              <span className={s.done ? "text-muted-foreground line-through" : "font-medium"}>
                {s.label}
              </span>
              {!s.done && <span className="block text-xs text-muted-foreground">{s.hint}</span>}
            </span>
            {!s.done && s.to && (
              <Link
                to={s.to}
                {...(s.tab ? { search: { tab: s.tab } } : {})}
                className="shrink-0 text-xs text-primary hover:underline"
              >
                Open
              </Link>
            )}
          </li>
        ))}
      </ul>
    </Card>
  );
}
