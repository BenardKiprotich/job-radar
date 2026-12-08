import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { api, ApiError, useSettings } from "@/lib/api";
import { Button, Card, CardHeader, Input, Label, Skeleton } from "@/components/kit";
import { cn } from "@/lib/utils";

interface Preferences {
  max_undated_age_days: number;
  default_max_undated_age_days: number;
  is_default: boolean;
  hidden_jobs: number;
}

const PRESETS = [
  { days: 30, label: "30 days" },
  { days: 60, label: "2 months" },
  { days: 90, label: "3 months" },
  { days: 180, label: "6 months" },
  { days: 0, label: "Off" },
];

const errMsg = (e: unknown) => (e instanceof ApiError ? `${e.code}: ${e.message}` : String(e));

/** How old a posting with NO closing date may be before it is no longer fetched or shown. */
export function StalePostingsCard() {
  const { baseUrl } = useSettings();
  const qc = useQueryClient();
  const [days, setDays] = useState("");

  const prefs = useQuery({
    queryKey: ["preferences", baseUrl],
    queryFn: () => api<Preferences>("/api/v1/preferences"),
  });
  useEffect(() => {
    if (prefs.data) setDays(String(prefs.data.max_undated_age_days));
  }, [prefs.data]);

  const save = useMutation({
    mutationFn: (value: number | null) =>
      api<Preferences>("/api/v1/preferences", {
        method: "PUT",
        body: { max_undated_age_days: value },
      }),
    onSuccess: (p) => {
      toast.success(
        p.max_undated_age_days === 0
          ? "Age limit turned off"
          : `Postings without a closing date older than ${p.max_undated_age_days} days are dropped`,
      );
      qc.invalidateQueries(); // job lists and counts all change
    },
    onError: (e) => toast.error(errMsg(e)),
  });

  const parsed = Number(days);
  const valid = days.trim() !== "" && Number.isInteger(parsed) && parsed >= 0 && parsed <= 3650;
  const current = prefs.data?.max_undated_age_days;

  return (
    <Card>
      <CardHeader
        title="Old postings without a closing date"
        sub="Not fetched and not shown once they are older than this"
      />
      <div className="grid gap-4 p-5">
        {prefs.isLoading ? (
          <Skeleton className="h-24" />
        ) : (
          <>
            <p className="text-sm text-muted-foreground">
              Postings with no closing date that were posted longer ago than this are skipped and
              hidden. Postings with a closing date, or no posted date, are never affected.
            </p>

            <div className="flex flex-wrap gap-2" role="group" aria-label="Presets">
              {PRESETS.map((p) => (
                <button
                  key={p.days}
                  type="button"
                  aria-pressed={current === p.days}
                  disabled={save.isPending}
                  onClick={() => save.mutate(p.days)}
                  className={cn(
                    "rounded-md border px-3 py-1.5 text-sm transition-colors disabled:opacity-50",
                    current === p.days
                      ? "border-primary bg-primary/15 text-foreground"
                      : "border-border text-muted-foreground hover:text-foreground",
                  )}
                >
                  {p.label}
                </button>
              ))}
            </div>

            <form
              className="flex flex-wrap items-end gap-3"
              onSubmit={(e) => {
                e.preventDefault();
                if (valid) save.mutate(parsed);
              }}
            >
              <label className="w-40">
                <Label hint="0 = off">Custom (days)</Label>
                <Input
                  type="number"
                  min={0}
                  max={3650}
                  step={1}
                  value={days}
                  onChange={(e) => setDays(e.target.value)}
                />
              </label>
              <Button
                type="submit"
                variant="primary"
                disabled={!valid || save.isPending || parsed === current}
              >
                Save
              </Button>
              {prefs.data && !prefs.data.is_default && (
                <Button
                  type="button"
                  variant="ghost"
                  disabled={save.isPending}
                  onClick={() => save.mutate(null)}
                >
                  Reset to default ({prefs.data.default_max_undated_age_days} days)
                </Button>
              )}
            </form>

            {prefs.data && (
              <p
                className={cn(
                  "rounded-lg border px-3 py-2 text-sm",
                  prefs.data.hidden_jobs > 0
                    ? "border-warning/40 bg-warning/10"
                    : "border-border bg-surface text-muted-foreground",
                )}
                aria-live="polite"
              >
                {current === 0
                  ? "Limit is off: no postings are hidden by age."
                  : prefs.data.hidden_jobs > 0
                    ? `${prefs.data.hidden_jobs} open ${prefs.data.hidden_jobs === 1 ? "posting is" : "postings are"} hidden right now by this limit.`
                    : "No open postings are hidden by this limit right now."}
              </p>
            )}
          </>
        )}
      </div>
    </Card>
  );
}
