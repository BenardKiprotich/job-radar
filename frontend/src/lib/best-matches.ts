import { useMutation, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { api, ApiError } from "@/lib/api";

interface BestMatchesResult {
  matches: { job_id: number; title: string; employer_name: string; score: number }[];
  results: { channel: "app" | "desktop" | "email"; ok: boolean; detail: string }[];
}

const CHANNEL = { app: "the bell", desktop: "a system pop-up", email: "e-mail" } as const;

/** "Send me my current best matches": to the bell and every channel that is switched on. */
export function useSendBestMatches() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () =>
      api<BestMatchesResult>("/api/v1/notifications/best-matches", { method: "POST" }),
    onSuccess: (r) => {
      qc.invalidateQueries({ queryKey: ["notifications"] });
      if (r.matches.length === 0) {
        toast.message("Nothing to send right now", {
          description:
            "No job inside your criteria scores at least your alert threshold (and you have not already decided on it). Lower the threshold in Settings to include more.",
        });
        return;
      }
      const sent = r.results.filter((x) => x.ok).map((x) => CHANNEL[x.channel]);
      const failed = r.results.filter((x) => !x.ok);
      toast.success(
        `Sent your ${r.matches.length} best match${r.matches.length === 1 ? "" : "es"}`,
        {
          description: `Delivered to ${sent.join(" and ")}.`,
        },
      );
      failed.forEach((x) => toast.error(`${CHANNEL[x.channel]}: ${x.detail}`));
    },
    onError: (e) => toast.error(e instanceof ApiError ? `${e.code}: ${e.message}` : String(e)),
  });
}
