import { Fragment, useEffect, useRef, useState, type FormEvent, type ReactNode } from "react";
import { Link } from "@tanstack/react-router";
import { useQuery } from "@tanstack/react-query";
import { Send, Square } from "lucide-react";
import { api, ApiError, useSettings } from "@/lib/api";
import { streamChat, useAiStatus, type BulkStatus, type ChatMessage } from "@/lib/ai";
import { Button } from "@/components/kit";
import { useStoredState } from "@/lib/stored";
import { cn } from "@/lib/utils";

export const SUGGESTIONS = [
  "Which jobs close this week?",
  "Which jobs fit me best right now?",
  "What am I missing for the best-fitting job?",
];
const MAX_KEPT = 30;
const MAX_CHARS = 6000; // the server rejects longer messages

/** "#123" in an answer becomes a link to that job. */
function withJobLinks(text: string, onNavigate: () => void): ReactNode[] {
  return text.split(/(#\d{1,7})\b/g).map((part, i) =>
    /^#\d+$/.test(part) ? (
      <Link
        key={i}
        to="/jobs/$jobId"
        params={{ jobId: part.slice(1) }}
        onClick={onNavigate}
        className="font-medium text-primary underline"
      >
        {part}
      </Link>
    ) : (
      <Fragment key={i}>{part}</Fragment>
    ),
  );
}

/** One conversation, shared by the popup and the Assistant page (kept in this browser). */
export function useChat(jobId: number | null) {
  const [messages, setMessages, ready] = useStoredState<ChatMessage[]>("jr-chat", [], (saved) =>
    Array.isArray(saved) ? (saved as ChatMessage[]).slice(-MAX_KEPT) : [],
  );
  const [busy, setBusy] = useState(false);
  const abort = useRef<AbortController | null>(null);

  const ask = async (text: string) => {
    const question = text.trim();
    if (!question || busy) return;
    const history: ChatMessage[] = [...messages, { role: "user", content: question }];
    const show = (answer: string) =>
      setMessages([...history, { role: "assistant" as const, content: answer }].slice(-MAX_KEPT));
    show("");
    setBusy(true);
    abort.current = new AbortController();
    try {
      await streamChat(history, jobId, show, abort.current.signal);
    } catch (e) {
      show(
        e instanceof ApiError
          ? `Sorry, that failed: ${e.message}`
          : "Sorry, that failed unexpectedly.",
      );
    } finally {
      setBusy(false);
      abort.current = null;
    }
  };
  return {
    messages,
    ready,
    busy,
    ask,
    stop: () => abort.current?.abort(),
    clear: () => setMessages([]),
  };
}
export type Chat = ReturnType<typeof useChat>;

/** The message list and the input box. The caller supplies the frame and the header. */
export function ChatBody({
  chat,
  onNavigate,
  footerNote,
  className,
}: {
  chat: Chat;
  onNavigate: () => void;
  footerNote?: ReactNode;
  className?: string;
}) {
  const [draft, setDraft] = useState("");
  const end = useRef<HTMLDivElement | null>(null);
  const status = useAiStatus();
  const { baseUrl } = useSettings();
  const bulk = useQuery({
    queryKey: ["ai-bulk", baseUrl],
    queryFn: () => api<BulkStatus>("/api/v1/ai/analyse-all/status"),
    refetchInterval: (q) => (q.state.data?.running ? 5000 : false),
  });
  const { messages, ready, busy } = chat;

  useEffect(() => {
    end.current?.scrollIntoView({ block: "end" });
  }, [messages]);

  const send = () => {
    void chat.ask(draft);
    setDraft("");
  };
  const submit = (e: FormEvent) => {
    e.preventDefault();
    send();
  };

  return (
    <div className={cn("flex min-h-0 flex-1 flex-col", className)}>
      <div className="flex-1 space-y-3 overflow-y-auto p-4 text-sm">
        {status.data && !status.data.enabled ? (
          <p className="text-muted-foreground">
            Local AI is off.{" "}
            <Link
              to="/settings"
              search={{ tab: "ai" }}
              onClick={onNavigate}
              className="text-primary underline"
            >
              Turn it on in Settings
            </Link>
            .
          </p>
        ) : status.data && !status.data.reachable ? (
          <p className="text-muted-foreground">
            {status.data.message ?? "Ollama is not running."} Start it with{" "}
            <code className="font-mono">ollama serve</code> and try again.
          </p>
        ) : (
          <>
            {ready && messages.length === 0 && (
              <div className="space-y-2">
                <p className="text-muted-foreground">
                  Ask about your jobs, your CV fit or anything general. I answer from your CV, your
                  facts and the live jobs, and say when I don't know.
                </p>
                <div className="flex flex-wrap gap-1.5">
                  {SUGGESTIONS.map((s) => (
                    <button
                      key={s}
                      type="button"
                      onClick={() => void chat.ask(s)}
                      className="rounded-full border border-border bg-surface px-3 py-1 text-xs hover:bg-secondary"
                    >
                      {s}
                    </button>
                  ))}
                </div>
              </div>
            )}
            {messages.map((m, i) => (
              <div key={i} className={cn("flex", m.role === "user" && "justify-end")}>
                <div
                  className={cn(
                    "max-w-[88%] whitespace-pre-wrap rounded-lg px-3 py-2 leading-relaxed",
                    m.role === "user"
                      ? "bg-primary text-primary-foreground"
                      : "bg-secondary text-foreground",
                  )}
                >
                  {m.role === "assistant" ? (
                    m.content ? (
                      withJobLinks(m.content, onNavigate)
                    ) : (
                      <span className="text-muted-foreground">
                        Thinking… the first words can take a minute
                      </span>
                    )
                  ) : (
                    m.content
                  )}
                </div>
              </div>
            ))}
          </>
        )}
        <div ref={end} />
      </div>

      <form onSubmit={submit} className="border-t border-border p-3">
        {bulk.data?.running && (
          <p className="mb-2 rounded-md bg-warning-tint px-3 py-2 text-xs text-warning">
            Jobs are being analysed in the background ({bulk.data.done}/{bulk.data.total}), so
            answers are slow.{" "}
            <Link to="/settings" search={{ tab: "ai" }} onClick={onNavigate} className="underline">
              Stop it in Settings
            </Link>
            .
          </p>
        )}
        {footerNote}
        {draft.length > 1500 && (
          <p className="mb-1 text-right text-xs text-muted-foreground">
            {draft.length}/{MAX_CHARS} characters
          </p>
        )}
        <div className="flex gap-2">
          <textarea
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey) {
                e.preventDefault();
                send();
              }
            }}
            rows={2}
            maxLength={MAX_CHARS}
            placeholder="Ask a question…"
            aria-label="Your question"
            className="min-h-0 flex-1 resize-none rounded-md border border-input bg-surface px-3 py-2 text-sm placeholder:text-muted-foreground focus:outline-none focus:ring-2 focus:ring-ring/60"
          />
          {busy ? (
            <Button type="button" variant="secondary" aria-label="Stop" onClick={chat.stop}>
              <Square />
            </Button>
          ) : (
            <Button type="submit" variant="primary" aria-label="Send" disabled={!draft.trim()}>
              <Send />
            </Button>
          )}
        </div>
      </form>
    </div>
  );
}
