import { createFileRoute, useNavigate } from "@tanstack/react-router";
import { z } from "zod";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState, type FormEvent } from "react";
import { toast } from "sonner";
import { AlertTriangle, Bot, Database, Plug, Radar, Target, type LucideIcon } from "lucide-react";
import { api, ApiError, saveSettings, useSettings } from "@/lib/api";
import { cn } from "@/lib/utils";
import { useConfirm } from "@/components/confirm-dialog";
import { Button, Card, CardHeader, Input, Label, PageHeader, Segmented } from "@/components/kit";
import { DeleteJobsCard, WipeDataCard } from "@/components/data-deletion";
import { AiSettingsCard, FactsCard } from "@/components/ai-cards";
import { StalePostingsCard } from "@/components/stale-postings";
import {
  CvCard,
  MutedCard,
  NotificationsCard,
  RoleProfileCard,
  ScanPreferencesCard,
} from "@/components/preferences-cards";

const TABS = ["hunt", "ai", "scans", "connection", "data"] as const;
type Tab = (typeof TABS)[number];

const TAB_INFO: Record<Tab, { label: string; blurb: string; icon: LucideIcon }> = {
  hunt: {
    label: "My hunt",
    blurb: "Tell Job Radar what you are looking for and which postings to trust.",
    icon: Target,
  },
  ai: {
    label: "AI",
    blurb:
      "Optional local AI: reads adverts, checks requirements against your facts, answers questions.",
    icon: Bot,
  },
  scans: {
    label: "Scans & alerts",
    blurb: "How fresh the data is, and how you want to hear about new matches.",
    icon: Radar,
  },
  connection: {
    label: "Connection",
    blurb: "Where this site finds the Job Radar API.",
    icon: Plug,
  },
  data: {
    label: "Data",
    blurb: "Clean up jobs and history. These actions cannot be undone.",
    icon: Database,
  },
};

export const Route = createFileRoute("/settings")({
  validateSearch: z.object({ tab: z.enum(TABS).optional() }),
  head: () => ({
    meta: [
      { title: "Settings — Job Radar" },
      {
        name: "description",
        content: "Configure the Job Radar API connection and run admin maintenance.",
      },
      { property: "og:title", content: "Settings — Job Radar" },
      {
        property: "og:description",
        content: "Configure the Job Radar API connection and run admin maintenance.",
      },
    ],
  }),
  component: SettingsPage,
});

function SettingsPage() {
  const settings = useSettings();
  const confirm = useConfirm();
  const qc = useQueryClient();
  const [baseUrl, setBaseUrl] = useState(settings.baseUrl);
  const [apiKey, setApiKey] = useState(settings.apiKey);
  useEffect(() => {
    setBaseUrl(settings.baseUrl);
    setApiKey(settings.apiKey);
  }, [settings]);

  const submit = (e: FormEvent) => {
    e.preventDefault();
    saveSettings({ baseUrl, apiKey });
    qc.invalidateQueries();
    toast.success("Connection saved");
  };

  const [before, setBefore] = useState("");
  const [action, setAction] = useState<"delete" | "purge" | "wipe">("delete");
  const purge = useMutation({
    mutationFn: () =>
      api<{ before: string; [k: string]: unknown }>("/api/v1/admin/jobs/purge", {
        method: "DELETE",
        query: { before, confirm: true },
      }),
    onSuccess: (r) => {
      toast.success(`Purge complete: ${JSON.stringify(r)}`);
      qc.invalidateQueries();
    },
    onError: (e) => toast.error(e instanceof ApiError ? `${e.code}: ${e.message}` : String(e)),
  });

  const { tab: tabParam } = Route.useSearch();
  const nav = useNavigate({ from: "/settings" });
  const tab: Tab = tabParam ?? "hunt";
  const info = TAB_INFO[tab];

  return (
    <>
      <PageHeader
        title="Settings"
        sub="Changes are saved as soon as you press Save or toggle a switch"
      />
      <div className="grid gap-6 lg:grid-cols-[13rem_minmax(0,1fr)]">
        <nav
          aria-label="Settings sections"
          className="-mx-4 flex gap-1 overflow-x-auto px-4 pb-1 lg:sticky lg:top-6 lg:mx-0 lg:h-fit lg:flex-col lg:overflow-visible lg:px-0 lg:pb-0"
        >
          {TABS.map((t) => {
            const { label, icon: Icon } = TAB_INFO[t];
            const active = t === tab;
            return (
              <button
                key={t}
                type="button"
                aria-current={active ? "page" : undefined}
                onClick={() => nav({ search: { tab: t }, replace: true })}
                className={cn(
                  "flex shrink-0 items-center gap-2.5 rounded-md px-3 py-2 text-left text-sm transition-colors",
                  active
                    ? "bg-secondary font-medium text-foreground shadow-[inset_2px_0_0_var(--primary)]"
                    : "text-muted-foreground hover:bg-secondary/60 hover:text-foreground",
                  t === "data" && !active && "hover:text-destructive",
                )}
              >
                <Icon className="size-4" />
                {label}
              </button>
            );
          })}
        </nav>

        <div className="min-w-0">
          <div className="mb-5">
            <h2 className="text-lg font-semibold">{info.label}</h2>
            <p className="text-sm text-muted-foreground">{info.blurb}</p>
          </div>
          <div className="grid gap-6">
            {tab === "hunt" && (
              <div className="grid items-start gap-6 xl:grid-cols-2">
                <RoleProfileCard />
                <StalePostingsCard />
                <CvCard />
                <MutedCard />
              </div>
            )}
            {tab === "ai" && (
              <div className="grid items-start gap-6 xl:grid-cols-2">
                <AiSettingsCard />
                <FactsCard />
              </div>
            )}
            {tab === "scans" && (
              <div className="grid items-start gap-6 xl:grid-cols-2">
                <ScanPreferencesCard />
                <NotificationsCard />
              </div>
            )}
            {tab === "connection" && (
              <Card className="max-w-xl">
                <CardHeader title="API connection" sub="Stored only in this browser" />
                <form onSubmit={submit} className="grid gap-4 p-5">
                  <label>
                    <Label hint="where the backend runs">API address</Label>
                    <Input
                      required
                      type="url"
                      className="font-mono"
                      value={baseUrl}
                      onChange={(e) => setBaseUrl(e.target.value)}
                    />
                  </label>
                  <label>
                    <Label hint="only if the server has one set">API key</Label>
                    <Input
                      type="password"
                      className="font-mono"
                      value={apiKey}
                      onChange={(e) => setApiKey(e.target.value)}
                      placeholder="X-API-Key"
                    />
                  </label>
                  <p className="text-xs text-muted-foreground">
                    If the page says it can’t reach the API, make sure this site’s address is listed
                    in the server’s{" "}
                    <code className="font-mono text-foreground">JOBRADAR_CORS_ORIGINS</code>.
                  </p>
                  <div>
                    <Button type="submit" variant="primary">
                      Save connection
                    </Button>
                  </div>
                </form>
              </Card>
            )}
            {tab === "data" && (
              <div className="grid max-w-3xl gap-4">
                <div className="flex flex-wrap items-center gap-3">
                  <Segmented
                    label="Cleanup action"
                    value={action}
                    onChange={setAction}
                    options={[
                      { value: "delete", label: "Delete jobs" },
                      { value: "purge", label: "Purge closed" },
                      { value: "wipe", label: "Wipe data" },
                    ]}
                  />
                  <span className="flex items-center gap-1.5 text-xs text-muted-foreground">
                    <AlertTriangle className="size-3.5 text-destructive" />
                    Cannot be undone — each action previews what it removes.
                  </span>
                </div>
                {action === "delete" && <DeleteJobsCard />}
                {action === "purge" && (
                  <Card className="border-destructive/30">
                    <CardHeader
                      title="Purge closed jobs"
                      sub="Removes only jobs that already closed. Open jobs are never touched."
                    />
                    <form
                      className="flex flex-wrap items-end gap-3 p-5"
                      onSubmit={async (e) => {
                        e.preventDefault();
                        const ok = await confirm({
                          title: "Purge closed jobs?",
                          description: `Every job that closed before ${before} will be deleted permanently, with its history. Open jobs are not touched.`,
                          confirmLabel: "Purge jobs",
                          tone: "danger",
                        });
                        if (ok) purge.mutate();
                      }}
                    >
                      <label className="flex-1">
                        <Label>Closed before</Label>
                        <Input
                          required
                          type="date"
                          value={before}
                          onChange={(e) => setBefore(e.target.value)}
                        />
                      </label>
                      <Button type="submit" variant="destructive" disabled={purge.isPending}>
                        <AlertTriangle />
                        {purge.isPending ? "Purging…" : "Purge"}
                      </Button>
                    </form>
                  </Card>
                )}
                {action === "wipe" && <WipeDataCard />}
              </div>
            )}
          </div>
        </div>
      </div>
    </>
  );
}
