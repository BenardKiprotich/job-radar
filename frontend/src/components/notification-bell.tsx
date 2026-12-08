import { useEffect, useRef } from "react";
import { useNavigate } from "@tanstack/react-router";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { Bell, BellRing, CheckCheck, Trash2 } from "lucide-react";
import { api, useSettings, type AppNotification, type NotificationList } from "@/lib/api";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { useConfirm } from "@/components/confirm-dialog";
import { ago } from "@/lib/format";
import { cn } from "@/lib/utils";

const KIND_LABEL: Record<AppNotification["kind"], string> = {
  matches: "New matches",
  source: "Source problem",
  test: "Test",
  info: "Info",
};

/** The in-app notification centre: unread count, a list, and a toast when something new arrives. */
export function NotificationBell({ className }: { className?: string }) {
  const { baseUrl } = useSettings();
  const qc = useQueryClient();
  const nav = useNavigate();
  const confirm = useConfirm();
  const key = ["notifications", baseUrl];
  const q = useQuery({
    queryKey: key,
    queryFn: () => api<NotificationList>("/api/v1/notifications"),
    refetchInterval: 30_000,
    retry: 0,
  });

  // Toast anything that arrives while the app is open (not the backlog on first load).
  const seen = useRef<number | null>(null);
  useEffect(() => {
    const items = q.data?.items;
    if (!items) return;
    const newest = items[0]?.id ?? 0;
    if (seen.current !== null && newest > seen.current) {
      items
        .filter((n) => n.id > (seen.current ?? 0) && !n.read)
        .reverse()
        .forEach((n) =>
          toast(n.title, {
            description: n.body.split("\n")[0],
            action: n.link ? { label: "Open", onClick: () => open(n) } : undefined,
          }),
        );
    }
    seen.current = newest;
    // `open` only needs the router; re-creating it each render must not retrigger toasts.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [q.data]);

  const read = useMutation({
    mutationFn: (ids: number[] | null) =>
      api<NotificationList>("/api/v1/notifications/read", {
        method: "POST",
        body: ids ? { ids } : {},
      }),
    onSuccess: (d) => qc.setQueryData(key, d),
  });
  const clear = useMutation({
    mutationFn: () => api("/api/v1/notifications", { method: "DELETE" }),
    onSuccess: () => qc.setQueryData(key, { unread: 0, items: [] }),
  });

  const open = (n: AppNotification) => {
    if (!n.read) read.mutate([n.id]);
    if (n.link) {
      const [path, query] = n.link.split("?");
      const tab = new URLSearchParams(query).get("tab");
      nav({ to: path as "/", ...(tab ? { search: { tab } } : {}) } as never);
    }
  };

  const unread = q.data?.unread ?? 0;
  const items = q.data?.items ?? [];
  return (
    <Popover>
      <PopoverTrigger asChild>
        <button
          type="button"
          aria-label={unread ? `Notifications, ${unread} unread` : "Notifications"}
          className={cn(
            "relative inline-flex size-9 items-center justify-center rounded-md border border-border text-muted-foreground transition-colors hover:text-foreground [&_svg]:size-4",
            className,
          )}
        >
          {unread > 0 ? <BellRing /> : <Bell />}
          {unread > 0 && (
            <span className="absolute -right-1 -top-1 min-w-4 rounded-full bg-primary px-1 text-center font-mono text-[10px] leading-4 text-primary-foreground">
              {unread > 9 ? "9+" : unread}
            </span>
          )}
        </button>
      </PopoverTrigger>
      <PopoverContent align="end" className="w-[22rem] max-w-[calc(100vw-2rem)] p-0">
        <div className="flex items-center justify-between border-b border-border px-4 py-2.5">
          <p className="text-sm font-semibold">Notifications</p>
          <div className="flex items-center gap-1">
            <button
              type="button"
              disabled={unread === 0 || read.isPending}
              onClick={() => read.mutate(null)}
              className="inline-flex items-center gap-1 rounded px-2 py-1 text-xs text-muted-foreground hover:text-foreground disabled:opacity-40"
            >
              <CheckCheck className="size-3.5" />
              Mark all read
            </button>
            <button
              type="button"
              aria-label="Clear all notifications"
              disabled={items.length === 0 || clear.isPending}
              onClick={async () => {
                const ok = await confirm({
                  title: "Clear all notifications?",
                  description: "They are removed from the list. This does not affect any jobs.",
                  confirmLabel: "Clear all",
                  tone: "danger",
                });
                if (ok) clear.mutate();
              }}
              className="rounded p-1.5 text-muted-foreground hover:text-destructive disabled:opacity-40"
            >
              <Trash2 className="size-3.5" />
            </button>
          </div>
        </div>
        {items.length === 0 ? (
          <p className="px-4 py-8 text-center text-sm text-muted-foreground">
            Nothing yet. New matches and broken sources show up here after a scan.
          </p>
        ) : (
          <ul className="max-h-96 divide-y divide-border overflow-y-auto">
            {items.map((n) => (
              <li key={n.id}>
                <button
                  type="button"
                  onClick={() => open(n)}
                  className={cn(
                    "flex w-full flex-col gap-0.5 px-4 py-3 text-left hover:bg-secondary/50",
                    !n.read && "bg-primary/5",
                  )}
                >
                  <span className="flex items-center gap-2 text-[11px] uppercase tracking-wider text-muted-foreground">
                    {!n.read && (
                      <span className="size-1.5 rounded-full bg-primary" aria-label="Unread" />
                    )}
                    {KIND_LABEL[n.kind]} · {ago(n.created_at)}
                  </span>
                  <span className="text-sm font-medium">{n.title}</span>
                  {n.body && (
                    <span className="line-clamp-3 whitespace-pre-line text-xs text-muted-foreground">
                      {n.body}
                    </span>
                  )}
                </button>
              </li>
            ))}
          </ul>
        )}
      </PopoverContent>
    </Popover>
  );
}
