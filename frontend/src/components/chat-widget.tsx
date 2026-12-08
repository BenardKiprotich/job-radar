import { useState } from "react";
import { Link, useRouterState } from "@tanstack/react-router";
import { Bot, Maximize2, Trash2, X } from "lucide-react";
import { useAiStatus } from "@/lib/ai";
import { Button } from "@/components/kit";
import { ChatBody, useChat } from "@/components/chat-panel";

/** A small popup version of the Assistant page; hidden on that page. */
export function ChatWidget() {
  const [open, setOpen] = useState(false);
  const [aboutJob, setAboutJob] = useState(true);
  const path = useRouterState({ select: (s) => s.location.pathname });
  const jobId = /^\/jobs\/(\d+)$/.exec(path)?.[1];
  const chat = useChat(aboutJob && jobId ? Number(jobId) : null);
  const status = useAiStatus(open);

  if (path === "/assistant") return null;
  return (
    <>
      {!open && (
        <button
          type="button"
          onClick={() => setOpen(true)}
          aria-label="Open the assistant"
          className="fixed bottom-5 right-5 z-40 inline-flex size-12 items-center justify-center rounded-full bg-primary text-primary-foreground shadow-lg transition hover:brightness-110 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring/50"
        >
          <Bot className="size-5" />
        </button>
      )}
      {open && (
        <section
          aria-label="Assistant"
          className="fixed inset-x-2 bottom-2 z-50 flex h-[min(36rem,calc(100dvh-1rem))] flex-col overflow-hidden rounded-xl border border-border bg-card shadow-2xl sm:inset-x-auto sm:bottom-5 sm:right-5 sm:w-[26rem]"
        >
          <header className="flex items-center justify-between gap-2 border-b border-border px-4 py-3">
            <div className="min-w-0">
              <h2 className="text-sm font-semibold">Assistant</h2>
              <p className="truncate text-xs text-muted-foreground">
                {status.data ? `${status.data.chat_model} · runs on this machine` : "Local model"}
              </p>
            </div>
            <div className="flex gap-1">
              <Link
                to="/assistant"
                onClick={() => setOpen(false)}
                aria-label="Open the full Assistant page"
                className="inline-flex h-8 w-8 items-center justify-center rounded-lg text-muted-foreground hover:bg-secondary hover:text-foreground"
              >
                <Maximize2 className="size-4" />
              </Link>
              <Button
                variant="ghost"
                size="icon"
                aria-label="Clear conversation"
                disabled={chat.busy || chat.messages.length === 0}
                onClick={chat.clear}
              >
                <Trash2 />
              </Button>
              <Button variant="ghost" size="icon" aria-label="Close" onClick={() => setOpen(false)}>
                <X />
              </Button>
            </div>
          </header>
          <ChatBody
            chat={chat}
            onNavigate={() => setOpen(false)}
            footerNote={
              jobId ? (
                <label className="mb-2 flex items-center gap-2 text-xs text-muted-foreground">
                  <input
                    type="checkbox"
                    className="accent-[var(--primary)]"
                    checked={aboutJob}
                    onChange={(e) => setAboutJob(e.target.checked)}
                  />
                  Include the job I'm viewing (#{jobId})
                </label>
              ) : null
            }
          />
        </section>
      )}
    </>
  );
}
