import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Check, Plus, RefreshCw, Search, X } from "lucide-react";
import { toast } from "sonner";
import { api, ApiError, useSettings } from "@/lib/api";
import { useSuggestions, type EmployerSuggestion } from "@/lib/apply";
import { Badge, Button, Card, CardHeader, Input, Skeleton } from "@/components/kit";

const errMsg = (e: unknown) => (e instanceof ApiError ? e.message : String(e));
const BASE = "/api/v1/employers/suggestions";

function Row({ s, onChange }: { s: EmployerSuggestion; onChange: () => void }) {
  const d = s.discovery;
  const act = useMutation({
    mutationFn: (what: "check" | "accept" | "dismiss") =>
      api(`${BASE}/${s.id}/${what}`, { method: "POST" }),
    onSuccess: (_, what) => {
      if (what === "accept") toast.success("Now tracking it. Run a scan to fetch its jobs.");
      onChange();
    },
    onError: (e) => {
      toast.error(errMsg(e));
      onChange();
    },
  });
  return (
    <li className="rounded-lg border border-border bg-surface p-3 text-sm">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="min-w-0">
          <p className="truncate font-medium">{s.name ?? d?.suggested_name ?? s.careers_url}</p>
          <a
            href={s.careers_url}
            target="_blank"
            rel="noreferrer"
            className="block truncate text-xs text-primary underline"
          >
            {s.careers_url}
          </a>
        </div>
        <div className="flex gap-1.5">
          <Button
            size="sm"
            variant="ghost"
            disabled={act.isPending}
            onClick={() => act.mutate("check")}
          >
            <RefreshCw /> Check
          </Button>
          <Button
            size="sm"
            variant="secondary"
            disabled={act.isPending || !(d?.verified && d.ats_type)}
            title={
              d?.verified && d.ats_type
                ? "Start tracking this employer"
                : "Needs a supported job board that could be read; otherwise add it on this page with selectors"
            }
            onClick={() => act.mutate("accept")}
          >
            <Check /> Track
          </Button>
          <Button
            size="sm"
            variant="ghost"
            disabled={act.isPending}
            onClick={() => act.mutate("dismiss")}
          >
            <X /> Dismiss
          </Button>
        </div>
      </div>
      <p className="mt-1.5 flex flex-wrap items-center gap-1.5 text-xs text-muted-foreground">
        {s.source === "advert" && <Badge tone="info">from an advert</Badge>}
        {!d ? (
          <span>Not checked yet.</span>
        ) : d.verified ? (
          <span>
            <Badge tone="success">
              {d.ats_type} · {d.jobs_found ?? "?"} jobs
            </Badge>{" "}
            {d.sample_titles.slice(0, 2).join(" · ")}
          </span>
        ) : (
          <span>
            <Badge tone="warning">no readable job board found</Badge> {d.notes[0] ?? ""}
          </span>
        )}
        {d?.already_tracked_as && (
          <Badge tone="neutral">already tracked as {d.already_tracked_as}</Badge>
        )}
      </p>
      {s.note && <p className="mt-1 text-xs">{s.note}</p>}
    </li>
  );
}

/** Careers pages you want to look at: paste one, it is checked, and you decide to track it. */
export function EmployerInbox() {
  const { baseUrl } = useSettings();
  const qc = useQueryClient();
  const q = useSuggestions();
  const [url, setUrl] = useState("");
  const [name, setName] = useState("");
  const refresh = () => qc.invalidateQueries({ queryKey: ["employer-suggestions", baseUrl] });
  const add = useMutation({
    mutationFn: () =>
      api(BASE, {
        method: "POST",
        body: { careers_url: url.trim(), name: name.trim() || null },
      }),
    onSuccess: () => {
      setUrl("");
      setName("");
      refresh();
    },
    onError: (e) => toast.error(errMsg(e)),
  });
  const scan = useMutation({
    mutationFn: () =>
      api<{ added: number; examined_hosts: number }>(`${BASE}/scan`, { method: "POST" }),
    onSuccess: (r) => {
      toast.message(
        r.added
          ? `Found ${r.added} possible employer${r.added === 1 ? "" : "s"} in job adverts`
          : "No new employers linked from live adverts",
      );
      refresh();
    },
    onError: (e) => toast.error(errMsg(e)),
  });
  const items = q.data?.items ?? [];
  return (
    <Card className="mb-4">
      <CardHeader
        title="Employer inbox"
        sub="Careers pages to look at. Nothing is tracked until you press Track."
        action={
          <Button size="sm" variant="ghost" disabled={scan.isPending} onClick={() => scan.mutate()}>
            <Search /> Look in adverts
          </Button>
        }
      />
      <div className="space-y-3 p-4">
        <form
          className="flex flex-wrap gap-2"
          onSubmit={(e) => {
            e.preventDefault();
            if (url.trim()) add.mutate();
          }}
        >
          <Input
            className="min-w-[16rem] flex-1"
            placeholder="https://careers.example.co.ke/"
            value={url}
            onChange={(e) => setUrl(e.target.value)}
            aria-label="Careers page URL"
          />
          <Input
            className="w-48"
            placeholder="Name (optional)"
            value={name}
            onChange={(e) => setName(e.target.value)}
            aria-label="Employer name"
          />
          <Button type="submit" disabled={add.isPending || !url.trim()}>
            <Plus /> {add.isPending ? "Checking…" : "Add and check"}
          </Button>
        </form>
        {q.isLoading ? (
          <Skeleton className="h-16" />
        ) : items.length === 0 ? (
          <p className="text-sm text-muted-foreground">
            Empty. Paste a careers page above; it is checked for a supported job board (Greenhouse,
            Lever, Workday and others) and shows how many jobs it returned.
          </p>
        ) : (
          <ul className="grid gap-2">
            {items.map((s) => (
              <Row key={s.id} s={s} onChange={refresh} />
            ))}
          </ul>
        )}
      </div>
    </Card>
  );
}
