import { useEffect, useState } from "react";
import { useNavigate } from "@tanstack/react-router";
import { useQuery } from "@tanstack/react-query";
import { Briefcase, Building2, CornerDownLeft, FileText } from "lucide-react";
import {
  CommandDialog,
  CommandEmpty,
  CommandGroup,
  CommandInput,
  CommandItem,
  CommandList,
} from "@/components/ui/command";
import { api, useSettings, type Employer, type Job, type Page } from "@/lib/api";
import { NAV } from "@/components/nav";

const SETTINGS_TABS = [
  { tab: "hunt", label: "Settings: My hunt (role keywords, CV, hidden)" },
  { tab: "scans", label: "Settings: Scans & alerts" },
  { tab: "connection", label: "Settings: Connection" },
  { tab: "data", label: "Settings: Data cleanup" },
] as const;

/** Ctrl/⌘+K: jump to a page, an employer's jobs, or a job by title. */
export function CommandPalette({
  open,
  onOpenChange,
}: {
  open: boolean;
  onOpenChange: (o: boolean) => void;
}) {
  const nav = useNavigate();
  const { baseUrl } = useSettings();
  const [text, setText] = useState("");
  const [debounced, setDebounced] = useState("");
  useEffect(() => {
    const t = setTimeout(() => setDebounced(text.trim()), 250);
    return () => clearTimeout(t);
  }, [text]);
  useEffect(() => {
    if (!open) setText("");
  }, [open]);

  const employers = useQuery({
    queryKey: ["employers-palette", baseUrl],
    queryFn: () =>
      api<Page<Employer>>("/api/v1/employers", { query: { limit: 100, with_jobs: true } }),
    enabled: open,
    staleTime: 5 * 60_000,
  });
  const jobs = useQuery({
    queryKey: ["jobs-palette", baseUrl, debounced],
    queryFn: () =>
      api<Page<Job>>("/api/v1/jobs", {
        query: { q: debounced, limit: 8, collapse_duplicates: true },
      }),
    enabled: open && debounced.length >= 2,
  });

  const needle = text.trim().toLowerCase();
  const match = (s: string) => !needle || s.toLowerCase().includes(needle);
  const go = (fn: () => void) => {
    onOpenChange(false);
    fn();
  };
  const pages = NAV.filter((n) => match(n.label));
  const tabs = SETTINGS_TABS.filter((t) => match(t.label));
  const emps = (employers.data?.items ?? []).filter((e) => match(e.name)).slice(0, 6);

  return (
    <CommandDialog open={open} onOpenChange={onOpenChange}>
      <CommandInput
        placeholder="Jump to a page, employer or job…"
        value={text}
        onValueChange={setText}
        aria-label="Search everything"
      />
      <CommandList>
        {/* Filtering is done here (jobs come from the server), not by cmdk. */}
        <CommandEmpty>Nothing matches “{text}”.</CommandEmpty>
        {pages.length > 0 && (
          <CommandGroup heading="Pages">
            {pages.map(({ to, label, icon: Icon }) => (
              <CommandItem
                key={to}
                value={`page ${label}`}
                forceMount
                onSelect={() => go(() => nav({ to }))}
              >
                <Icon className="mr-2 size-4" />
                {label}
              </CommandItem>
            ))}
            {tabs.map((t) => (
              <CommandItem
                key={t.tab}
                value={`tab ${t.label}`}
                forceMount
                onSelect={() => go(() => nav({ to: "/settings", search: { tab: t.tab } }))}
              >
                <FileText className="mr-2 size-4" />
                {t.label}
              </CommandItem>
            ))}
          </CommandGroup>
        )}
        {emps.length > 0 && (
          <CommandGroup heading="Employers with open jobs">
            {emps.map((e) => (
              <CommandItem
                key={e.id}
                value={`employer ${e.name}`}
                forceMount
                onSelect={() => go(() => nav({ to: "/jobs", search: { employer_id: e.id } }))}
              >
                <Building2 className="mr-2 size-4" />
                {e.name}
                <span className="ml-auto text-xs text-muted-foreground">their jobs</span>
              </CommandItem>
            ))}
          </CommandGroup>
        )}
        {debounced.length >= 2 && (jobs.data?.items.length ?? 0) > 0 && (
          <CommandGroup heading="Jobs">
            {jobs.data?.items.map((j) => (
              <CommandItem
                key={j.id}
                value={`job ${j.id} ${j.title}`}
                forceMount
                onSelect={() =>
                  go(() => nav({ to: "/jobs/$jobId", params: { jobId: String(j.id) } }))
                }
              >
                <Briefcase className="mr-2 size-4 shrink-0" />
                <span className="min-w-0 truncate">{j.title}</span>
                <span className="ml-2 shrink-0 text-xs text-muted-foreground">
                  {j.employer_name}
                </span>
              </CommandItem>
            ))}
          </CommandGroup>
        )}
      </CommandList>
      <p className="flex items-center gap-1.5 border-t border-border px-3 py-2 text-[11px] text-muted-foreground">
        <CornerDownLeft className="size-3" /> to open · <kbd className="font-mono">Esc</kbd> to
        close
      </p>
    </CommandDialog>
  );
}
