import { Link, useRouterState } from "@tanstack/react-router";
import { useQuery } from "@tanstack/react-query";
import { ChevronsLeft, ChevronsRight, Menu, Search, X } from "lucide-react";
import { useEffect, useState, type ReactNode } from "react";
import { api, useSettings, type SystemHealth } from "@/lib/api";
import { ScanFreshnessBanner } from "@/components/scan-freshness";
import { cn } from "@/lib/utils";
import { NAV, NAV_GROUPS } from "@/components/nav";
import { useStoredState } from "@/lib/stored";
import { useNavCounts } from "@/lib/nav-counts";
import { ScanButton } from "@/components/scan-button";
import { ThemeToggle } from "@/components/theme-toggle";
import { CommandPalette } from "@/components/command-palette";
import { NotificationBell } from "@/components/notification-bell";
import { ChatWidget } from "@/components/chat-widget";

function Health() {
  const { baseUrl } = useSettings();
  // Same query as the System health page and the sidebar counter: one request serves all three.
  const q = useQuery({
    queryKey: ["system-health", baseUrl],
    queryFn: () => api<SystemHealth>("/api/v1/system/health"),
    refetchInterval: 60_000,
    staleTime: 60_000,
    retry: 0,
  });
  const overall = q.data?.overall;
  const reachable = q.isSuccess;
  const label = q.isLoading
    ? "Checking…"
    : !reachable
      ? "API unreachable"
      : overall === "ok"
        ? "All systems working"
        : overall === "down"
          ? "Database down"
          : "Needs attention";
  const dot = q.isLoading
    ? "bg-warning"
    : !reachable || overall === "down"
      ? "bg-destructive"
      : overall === "degraded"
        ? "bg-warning"
        : "bg-success";
  return (
    <Link
      to="/system"
      title="Open system health"
      className="block rounded-lg border border-border bg-surface p-3 text-xs transition-colors hover:border-primary/50"
    >
      <div className="flex items-center gap-2">
        <span className="relative flex size-2">
          {overall === "ok" && (
            <span className="absolute inset-0 rounded-full bg-success radar-ping" />
          )}
          <span className={cn("relative size-2 rounded-full", dot)} />
        </span>
        <span className="font-medium">{label}</span>
      </div>
      <p className="mt-1 truncate font-mono text-[11px] text-muted-foreground" title={baseUrl}>
        {baseUrl.replace(/^https?:\/\//, "")}
      </p>
    </Link>
  );
}

/** Where you are: "Jobs / Job #12". The last crumb is the page; earlier ones link back. */
function useCrumbs(): { label: string; to?: string }[] {
  const path = useRouterState({ select: (st) => st.location.pathname });
  const [first, second] = path.split("/").filter(Boolean);
  if (!first) return [{ label: "Overview" }];
  const item = NAV.find((n) => n.to === `/${first}`);
  const label = item?.label ?? first.charAt(0).toUpperCase() + first.slice(1);
  if (!second) return [{ label }];
  return [{ label, to: `/${first}` }, { label: /^\d+$/.test(second) ? `Job #${second}` : second }];
}

export function AppShell({ children }: { children: ReactNode }) {
  const [open, setOpen] = useState(false);
  const [palette, setPalette] = useState(false);
  const [collapsed, setCollapsed] = useStoredState<boolean>("jobradar:sidebar-collapsed", false);
  const counts = useNavCounts();
  const crumbs = useCrumbs();

  // Ctrl/⌘+K opens the palette from anywhere (even while typing in a field).
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setPalette((o) => !o);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const renderNav = (narrow: boolean) => (
    <nav aria-label="Main" className="flex flex-1 flex-col gap-5 overflow-y-auto px-2.5 py-4">
      {NAV_GROUPS.map((group) => (
        <div key={group.title}>
          {!narrow && <p className="eyebrow px-2 pb-1.5">{group.title}</p>}
          <div className="flex flex-col gap-0.5">
            {group.items.map(({ to, label, icon: Icon, badge, hint }) => {
              const count = badge ? counts[badge] : 0;
              return (
                <Link
                  key={to}
                  to={to}
                  onClick={() => setOpen(false)}
                  activeOptions={{ exact: to === "/" }}
                  title={narrow ? label : undefined}
                  className={cn(
                    "relative flex min-h-11 items-center gap-2.5 rounded-lg border-l-2 border-transparent px-2.5 py-2 text-sm text-muted-foreground transition-colors duration-150 hover:bg-secondary hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring/50",
                    narrow && "justify-center px-0",
                  )}
                  activeProps={{
                    className:
                      "border-primary bg-primary-tint font-medium text-primary hover:bg-primary-tint hover:text-primary",
                  }}
                >
                  <Icon className="size-[18px] shrink-0" strokeWidth={1.75} />
                  {!narrow && <span className="flex-1">{label}</span>}
                  {count > 0 && (
                    <span
                      title={`${count} ${hint ?? ""}`.trim()}
                      className={cn(
                        "rounded-full px-1.5 text-center font-mono text-[11px] leading-5",
                        narrow ? "absolute right-1 top-1 min-w-4 px-1 leading-4" : "min-w-5",
                        badge === "ingestion" || badge === "system"
                          ? "bg-destructive/20 text-destructive"
                          : "bg-primary/15 text-primary",
                      )}
                    >
                      {count > 99 ? "99+" : count}
                    </span>
                  )}
                </Link>
              );
            })}
          </div>
        </div>
      ))}
    </nav>
  );

  const brand = (narrow: boolean) => (
    <Link
      to="/"
      className={cn(
        "flex h-14 shrink-0 items-center gap-2.5 border-b border-border px-4",
        narrow && "justify-center px-0",
      )}
    >
      <span className="relative grid size-8 shrink-0 place-items-center rounded-full border border-primary/40">
        <span className="absolute inset-1.5 rounded-full border border-primary/30" />
        <span className="size-1.5 rounded-full bg-primary" />
      </span>
      {!narrow && (
        <span className="min-w-0 leading-tight">
          <span className="block text-[13px] font-semibold tracking-tight">Job Radar</span>
          <span className="block text-[11px] text-muted-foreground">Kenya job hunt</span>
        </span>
      )}
    </Link>
  );

  const footer = (narrow: boolean) => (
    <div className="space-y-2.5 border-t border-border p-2.5">
      {!narrow && (
        <>
          <ScanButton />
          <Health />
        </>
      )}
      <button
        type="button"
        onClick={() => setCollapsed((c) => !c)}
        aria-label={narrow ? "Expand sidebar" : "Collapse sidebar"}
        title={narrow ? "Expand sidebar" : "Collapse sidebar"}
        className="flex h-9 w-full items-center justify-center gap-2 rounded-lg text-sm text-muted-foreground transition-colors hover:bg-secondary hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring/50 max-md:hidden"
      >
        {narrow ? <ChevronsRight className="size-4" /> : <ChevronsLeft className="size-4" />}
        {!narrow && "Collapse"}
      </button>
    </div>
  );

  return (
    <div className="flex min-h-screen bg-background">
      <a
        href="#main"
        className="sr-only focus:not-sr-only focus:fixed focus:left-3 focus:top-3 focus:z-50 focus:rounded-md focus:bg-primary focus:px-3 focus:py-2 focus:text-primary-foreground"
      >
        Skip to content
      </a>
      <aside
        className={cn(
          "sticky top-0 hidden h-screen shrink-0 flex-col border-r border-border bg-card transition-[width] duration-200 ease-in-out md:flex",
          collapsed ? "w-[4.25rem]" : "w-[15.5rem]",
        )}
      >
        {brand(collapsed)}
        {renderNav(collapsed)}
        {footer(collapsed)}
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-20 flex h-14 items-center gap-3 border-b border-border bg-card/95 px-4 backdrop-blur sm:px-5">
          <button
            type="button"
            aria-label="Menu"
            aria-expanded={open}
            onClick={() => setOpen(!open)}
            className="grid min-h-11 min-w-11 place-items-center rounded-lg text-muted-foreground hover:bg-secondary md:hidden"
          >
            {open ? <X className="size-5" /> : <Menu className="size-5" />}
          </button>
          <nav
            aria-label="Breadcrumb"
            className="min-w-0 flex-1 truncate text-sm text-muted-foreground"
          >
            {crumbs.map((c, i) => {
              const last = i === crumbs.length - 1;
              return (
                <span key={c.label} className={cn(!last && "max-sm:hidden")}>
                  {i > 0 && <span className="px-1.5 text-border">/</span>}
                  {c.to && !last ? (
                    <Link to={c.to as "/"} className="hover:text-foreground">
                      {c.label}
                    </Link>
                  ) : (
                    <span className="font-medium text-foreground" aria-current="page">
                      {c.label}
                    </span>
                  )}
                </span>
              );
            })}
          </nav>
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => setPalette(true)}
              aria-label="Search"
              className="flex h-9 items-center gap-2 rounded-lg border border-border bg-surface px-3 text-sm text-muted-foreground transition-colors hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring/50"
            >
              <Search className="size-4" />
              <span className="hidden sm:inline">Search…</span>
              <kbd className="hidden rounded border border-border px-1 font-mono text-[11px] lg:inline">
                Ctrl K
              </kbd>
            </button>
            <NotificationBell />
            <ThemeToggle className="size-9" />
          </div>
        </header>
        {open && (
          <div className="flex flex-col border-b border-border bg-card md:hidden">
            {brand(false)}
            {renderNav(false)}
            {footer(false)}
          </div>
        )}
        <main id="main" className="min-w-0 flex-1 p-4 sm:p-6 lg:p-8">
          <div className="mx-auto max-w-[120rem]">
            <ScanFreshnessBanner />
            {children}
          </div>
        </main>
      </div>
      <CommandPalette open={palette} onOpenChange={setPalette} />
      <ChatWidget />
    </div>
  );
}
