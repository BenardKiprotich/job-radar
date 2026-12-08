import { createFileRoute } from "@tanstack/react-router";
import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { toast } from "sonner";
import { RefreshCw, Search } from "lucide-react";
import {
  api,
  ApiError,
  useSettings,
  type IngestionRun,
  type IngestionRunDetail,
  type Page,
} from "@/lib/api";
import {
  Badge,
  Button,
  Card,
  Empty,
  ErrorBox,
  Input,
  Modal,
  PageHeader,
  Pager,
  Select,
  Skeleton,
  statusTone,
  TH,
  TR,
} from "@/components/kit";
import { cn } from "@/lib/utils";
import { EmployerHealthCard } from "@/components/employer-health";
import { duration, fmt, ago } from "@/lib/format";

export const Route = createFileRoute("/ingestion")({
  head: () => ({
    meta: [
      { title: "Ingestion runs — Job Radar" },
      {
        name: "description",
        content: "Trigger scans and inspect the history of every ingestion run.",
      },
      { property: "og:title", content: "Ingestion runs — Job Radar" },
      {
        property: "og:description",
        content: "Trigger scans and inspect the history of every ingestion run.",
      },
    ],
  }),
  component: IngestionPage,
});

const LIMIT = 20;

function IngestionPage() {
  const { baseUrl } = useSettings();
  const qc = useQueryClient();
  const [offset, setOffset] = useState(0);
  const [openId, setOpenId] = useState<number | null>(null);
  const [text, setText] = useState("");
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState("");
  useEffect(() => {
    const t = setTimeout(() => {
      setSearch(text.trim());
      setOffset(0);
    }, 350);
    return () => clearTimeout(t);
  }, [text]);

  const q = useQuery({
    queryKey: ["runs", baseUrl, offset, search, status],
    queryFn: () =>
      api<Page<IngestionRun>>("/api/v1/ingestion/runs", {
        query: { limit: LIMIT, offset, q: search || undefined, status: status || undefined },
      }),
    placeholderData: keepPreviousData,
    refetchInterval: (query) =>
      query.state.data?.items.some((r) => !r.finished_at) ? 5000 : false,
  });
  const run = useMutation({
    mutationFn: () => api<IngestionRun>("/api/v1/ingestion/runs", { method: "POST" }),
    onSuccess: () => {
      toast.success("Full scan started");
      qc.invalidateQueries({ queryKey: ["runs"] });
      qc.invalidateQueries({ queryKey: ["summary"] });
    },
    onError: (e) => toast.error(e instanceof ApiError ? `${e.code}: ${e.message}` : String(e)),
  });

  return (
    <>
      <PageHeader
        title="Ingestion"
        sub="Scrape runs across all active employers"
        action={
          <Button variant="primary" disabled={run.isPending} onClick={() => run.mutate()}>
            <RefreshCw className={run.isPending ? "animate-spin" : ""} />
            Run full scan
          </Button>
        }
      />
      <EmployerHealthCard />
      <div className="mb-3 flex flex-wrap items-center gap-2">
        <div className="relative w-full max-w-sm">
          <Search className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-muted-foreground" />
          <Input
            className="pl-9"
            placeholder="Search runs: #id, employer or error…"
            aria-label="Search runs"
            value={text}
            onChange={(e) => setText(e.target.value)}
          />
        </div>
        <Select
          className="w-40"
          aria-label="Run status"
          value={status}
          onChange={(e) => {
            setStatus(e.target.value);
            setOffset(0);
          }}
        >
          <option value="">Any status</option>
          <option value="success">Success</option>
          <option value="partial">Partial</option>
          <option value="failed">Failed</option>
          <option value="running">Running</option>
        </Select>
      </div>
      <Card>
        {q.isLoading ? (
          <div className="space-y-2 p-4">
            {[0, 1, 2, 3].map((i) => (
              <Skeleton key={i} className="h-12" />
            ))}
          </div>
        ) : q.isError ? (
          <ErrorBox error={q.error} onRetry={() => q.refetch()} />
        ) : !q.data?.items.length ? (
          search || status ? (
            <Empty title="No runs match">Try a different search or status.</Empty>
          ) : (
            <Empty title="No runs yet">Start a scan to populate jobs.</Empty>
          )
        ) : (
          <>
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr className="border-b border-border">
                    {[
                      "Run",
                      "Status",
                      "Started",
                      "Duration",
                      "Employers",
                      "Found",
                      "New",
                      "Closed",
                    ].map((h) => (
                      <th key={h} className={TH}>
                        {h}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody className="font-mono text-xs">
                  {q.data.items.map((r) => (
                    <tr
                      key={r.id}
                      onClick={() => setOpenId(r.id)}
                      className={cn(TR, "cursor-pointer")}
                    >
                      <td className="py-3 pl-5 pr-4">#{r.id}</td>
                      <td className="px-4 py-3">
                        <Badge tone={statusTone(r.status)}>{r.status}</Badge>
                      </td>
                      <td className="px-4 py-3 text-muted-foreground" title={fmt(r.started_at)}>
                        {ago(r.started_at)}
                      </td>
                      <td className="px-4 py-3">{duration(r.started_at, r.finished_at)}</td>
                      <td className="px-4 py-3">
                        {r.employers_attempted}
                        {r.employers_failed > 0 && (
                          <span className="text-destructive"> / {r.employers_failed} failed</span>
                        )}
                      </td>
                      <td className="px-4 py-3">{r.jobs_found}</td>
                      <td className="px-4 py-3 text-primary">+{r.jobs_new}</td>
                      <td className="px-4 py-3 text-muted-foreground">−{r.jobs_closed}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <Pager total={q.data.total} limit={LIMIT} offset={offset} onChange={setOffset} />
          </>
        )}
      </Card>
      {openId !== null && <RunDetail id={openId} onClose={() => setOpenId(null)} />}
    </>
  );
}

function RunDetail({ id, onClose }: { id: number; onClose: () => void }) {
  const { baseUrl } = useSettings();
  const q = useQuery({
    queryKey: ["run", baseUrl, id],
    queryFn: () => api<IngestionRunDetail>(`/api/v1/ingestion/runs/${id}`),
    refetchInterval: (query) => (query.state.data?.status === "running" ? 3000 : false),
  });
  const r = q.data;
  return (
    <Modal open onClose={onClose} title={`Run #${id}`}>
      {q.isLoading ? (
        <Skeleton className="h-40" />
      ) : q.isError ? (
        <ErrorBox error={q.error} />
      ) : (
        r && (
          <div className="space-y-4">
            <div className="flex flex-wrap items-center gap-2">
              <Badge tone={statusTone(r.status)}>{r.status}</Badge>
              <span className="font-mono text-xs text-muted-foreground">
                {fmt(r.started_at)} · {duration(r.started_at, r.finished_at)}
              </span>
            </div>
            <dl className="grid grid-cols-4 gap-2 text-center font-mono text-xs">
              {[
                ["Employers", r.employers_attempted],
                ["Found", r.jobs_found],
                ["New", r.jobs_new],
                ["Closed", r.jobs_closed],
              ].map(([k, v]) => (
                <div key={k} className="rounded-lg border border-border bg-surface p-2">
                  <dt className="text-muted-foreground">{k}</dt>
                  <dd className="mt-1 text-base">{v}</dd>
                </div>
              ))}
            </dl>
            {r.status === "running" ? (
              <p className="text-sm text-muted-foreground">
                Scanning… results appear when each employer finishes.
              </p>
            ) : !r.employers.length ? (
              <p className="text-sm text-muted-foreground">
                No employers were scanned in this run.
              </p>
            ) : (
              <ul className="divide-y divide-border rounded-lg border border-border">
                {r.employers.map((e) => (
                  <li key={e.employer_id} className="px-3 py-2.5 text-sm">
                    <div className="flex items-center justify-between gap-3">
                      <span className="truncate font-medium">{e.employer_name}</span>
                      <span className="flex shrink-0 items-center gap-2 font-mono text-xs text-muted-foreground">
                        {e.status === "success" && <span>{e.jobs_found} jobs</span>}
                        <span>{(e.duration_ms / 1000).toFixed(1)}s</span>
                        <Badge tone={statusTone(e.status)}>{e.status}</Badge>
                      </span>
                    </div>
                    {e.error_message && (
                      <p className="mt-1 break-words font-mono text-xs text-destructive">
                        {e.error_message}
                      </p>
                    )}
                  </li>
                ))}
              </ul>
            )}
          </div>
        )
      )}
    </Modal>
  );
}
