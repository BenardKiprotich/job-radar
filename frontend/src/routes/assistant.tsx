import { createFileRoute } from "@tanstack/react-router";
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Trash2 } from "lucide-react";
import { z } from "zod";
import { api, useSettings } from "@/lib/api";
import type { HuntResponse } from "@/lib/hunt";
import { useAiStatus } from "@/lib/ai";
import { Button, Card, PageHeader, Select } from "@/components/kit";
import { ChatBody, useChat } from "@/components/chat-panel";

export const Route = createFileRoute("/assistant")({
  validateSearch: z.object({ job: z.coerce.number().optional() }),
  head: () => ({
    meta: [
      { title: "Assistant — Job Radar" },
      {
        name: "description",
        content: "Ask your local AI about your jobs, CV fit and applications.",
      },
    ],
  }),
  component: AssistantPage,
});

function AssistantPage() {
  const { baseUrl } = useSettings();
  const { job } = Route.useSearch();
  const [focus, setFocus] = useState<number | null>(job ?? null);
  const status = useAiStatus();
  const hunt = useQuery({
    queryKey: ["hunt", baseUrl],
    queryFn: () => api<HuntResponse>("/api/v1/hunt"),
    staleTime: 60_000,
  });
  const chat = useChat(focus);
  const jobs = (hunt.data?.items ?? []).filter((j) => j.filtered_reason === null).slice(0, 60);

  return (
    <>
      <PageHeader
        title="Assistant"
        sub={
          status.data
            ? `${status.data.chat_model} running on this machine. It answers from your CV, your facts and the live jobs.`
            : "Your local AI"
        }
      />
      <Card className="flex h-[calc(100dvh-13rem)] min-h-[28rem] flex-col overflow-hidden">
        <div className="flex flex-wrap items-center gap-3 border-b border-border px-4 py-3">
          <label className="flex min-w-0 flex-1 items-center gap-2 text-sm">
            <span className="shrink-0 text-muted-foreground">About</span>
            <Select
              aria-label="Job to discuss"
              value={focus ?? ""}
              onChange={(e) => setFocus(e.target.value ? Number(e.target.value) : null)}
            >
              <option value="">All my jobs (general)</option>
              {focus !== null && !jobs.some((j) => j.job_id === focus) && (
                <option value={focus}>Job #{focus}</option>
              )}
              {jobs.map((j) => (
                <option key={j.job_id} value={j.job_id}>
                  {j.title} — {j.employer_name} ({j.score})
                </option>
              ))}
            </Select>
          </label>
          <Button
            variant="ghost"
            disabled={chat.busy || chat.messages.length === 0}
            onClick={chat.clear}
          >
            <Trash2 /> Clear chat
          </Button>
        </div>
        <ChatBody chat={chat} onNavigate={() => undefined} />
      </Card>
    </>
  );
}
