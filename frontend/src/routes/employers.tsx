import { EmployerInbox } from "@/components/employer-inbox";
import { createFileRoute } from "@tanstack/react-router";
import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState, type FormEvent } from "react";
import { toast } from "sonner";
import { ExternalLink, Pencil, Plus, Search, Trash2, Play, Wand2 } from "lucide-react";
import {
  api,
  ATS_TYPES,
  useSettings,
  type AtsType,
  type Employer,
  type EmployerInput,
  type Discovery,
  type Page,
  ApiError,
} from "@/lib/api";
import {
  Badge,
  Button,
  Card,
  Empty,
  ErrorBox,
  Input,
  Label,
  Modal,
  PageHeader,
  Pager,
  Select,
  Skeleton,
  TH,
  TR,
} from "@/components/kit";
import { useConfirm } from "@/components/confirm-dialog";
import { ago } from "@/lib/format";

export const Route = createFileRoute("/employers")({
  head: () => ({
    meta: [
      { title: "Employers — Job Radar" },
      { name: "description", content: "Manage the companies and ATS boards Job Radar tracks." },
      { property: "og:title", content: "Employers — Job Radar" },
      {
        property: "og:description",
        content: "Manage the companies and ATS boards Job Radar tracks.",
      },
    ],
  }),
  component: EmployersPage,
});

const LIMIT = 20;
/** Which source types read `selector_config`, with a hint and an example for each. */
const CONFIG_HELP: Partial<Record<AtsType, { hint: string; example: string }>> = {
  generic_html: {
    hint: "JSON · item_selector + title_selector required",
    example:
      '{"item_selector": ".job-card", "title_selector": ".job-title", "url_selector": "a", "location_selector": ".job-location"}',
  },
  smartrecruiters: {
    hint: "JSON · optional filters (country, region, city, q) and job_url_template",
    example:
      '{"country": "ke", "job_url_template": "https://example.com/careers/job-detail?jobID={id}"}',
  },
  wordpress: {
    hint: "JSON · visible_listing_url, job_manager_ajax or max_age_days",
    example: '{"visible_listing_url": "https://example.co.ke/careers/"}',
  },
  workday: { hint: "JSON · optional search_text", example: '{"search_text": "Kenya"}' },
  cornerstone: {
    hint: "JSON · optional country_codes (ISO codes sent as the search filter)",
    example: '{"country_codes": ["KE"]}',
  },
  successfactors: {
    hint: "JSON · optional cities (job URLs starting with these are kept)",
    example: '{"cities": ["Nairobi", "Mombasa"]}',
  },
};
const ID_PLACEHOLDER: Partial<Record<AtsType, string>> = {
  greenhouse: "board token, e.g. stripe",
  lever: "company slug, e.g. spotify",
  ashby: "job board name, e.g. ramp",
  workable: "account subdomain",
  smartrecruiters: "company identifier",
  oracle_cloud: "host/siteNumber, e.g. eoin.fa.em3.oraclecloud.com/CX_3001",
  wordpress: "RSS feed URL, e.g. https://careers.example.co.ke/?feed=job_feed",
  workday: "host/tenant/site, e.g. absa.wd3.myworkdayjobs.com/absa/ABSAcareersite",
  taleo: "host/careerSection, e.g. britam.taleo.net/ke",
  bamboohr: "subdomain, e.g. cellulant (from cellulant.bamboohr.com)",
  successfactors: "career site host, e.g. jobs.standardchartered.com",
  cornerstone: "host/careerSiteId, e.g. worldbankgroup.csod.com/1",
  postbank: "portal host, e.g. recruitment.postbank.co.ke",
  snapstar: "company slug on SnapStar, e.g. vcb",
  peopleshr: "portal host, e.g. apollogrouprec.peopleshr.com",
  wp_rest: "WordPress REST URL, e.g. https://example.com/wp-json/wp/v2/job_opportunity",
};
const errMsg = (e: unknown) => (e instanceof ApiError ? `${e.code}: ${e.message}` : String(e));

function EmployersPage() {
  const { baseUrl } = useSettings();
  const qc = useQueryClient();
  const [offset, setOffset] = useState(0);
  const [active, setActive] = useState("");
  const [ats, setAts] = useState("");
  const [text, setText] = useState("");
  const [search, setSearch] = useState("");
  useEffect(() => {
    const t = setTimeout(() => {
      setSearch(text.trim());
      setOffset(0);
    }, 350);
    return () => clearTimeout(t);
  }, [text]);
  const [editing, setEditing] = useState<Employer | "new" | null>(null);

  const q = useQuery({
    queryKey: ["employers", baseUrl, offset, active, ats, search],
    queryFn: () =>
      api<Page<Employer>>("/api/v1/employers", {
        query: { limit: LIMIT, offset, is_active: active, ats_type: ats, q: search || undefined },
      }),
    placeholderData: keepPreviousData,
  });
  const invalidate = () =>
    qc.invalidateQueries({ predicate: (x) => String(x.queryKey[0]).startsWith("employers") });

  const confirm = useConfirm();
  const del = useMutation({
    mutationFn: (e: Employer) => api(`/api/v1/employers/${e.id}`, { method: "DELETE" }),
    onSuccess: () => {
      toast.success("Employer removed");
      invalidate();
    },
    onError: (e) => toast.error(errMsg(e)),
  });
  const toggle = useMutation({
    mutationFn: (e: Employer) =>
      api(`/api/v1/employers/${e.id}`, { method: "PATCH", body: { is_active: !e.is_active } }),
    onSuccess: invalidate,
    onError: (e) => toast.error(errMsg(e)),
  });
  const scan = useMutation({
    mutationFn: (e: Employer) =>
      api("/api/v1/ingestion/runs", { method: "POST", query: { employer_slug: e.slug } }),
    onSuccess: (_, e) => {
      toast.success(`Scan queued for ${e.name}`);
      qc.invalidateQueries({ queryKey: ["runs"] });
    },
    onError: (e) => toast.error(errMsg(e)),
  });

  return (
    <>
      <PageHeader
        title="Employers"
        sub="Career pages and ATS boards being tracked"
        action={
          <Button variant="primary" onClick={() => setEditing("new")}>
            <Plus />
            Add employer
          </Button>
        }
      />
      <div className="mb-4 flex flex-wrap gap-2">
        <div className="relative w-full max-w-xs">
          <Search className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-muted-foreground" />
          <Input
            className="pl-9"
            placeholder="Search name, slug, URL or country…"
            aria-label="Search employers"
            value={text}
            onChange={(e) => setText(e.target.value)}
          />
        </div>
        <Select
          className="w-40"
          value={active}
          onChange={(e) => {
            setActive(e.target.value);
            setOffset(0);
          }}
        >
          <option value="">All statuses</option>
          <option value="true">Active</option>
          <option value="false">Paused</option>
        </Select>
        <Select
          className="w-48"
          value={ats}
          onChange={(e) => {
            setAts(e.target.value);
            setOffset(0);
          }}
        >
          <option value="">All ATS types</option>
          {ATS_TYPES.map((a) => (
            <option key={a} value={a}>
              {a}
            </option>
          ))}
        </Select>
      </div>
      <EmployerInbox />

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
          search || active || ats ? (
            <Empty title="No employers match">Try a different search or clear the filters.</Empty>
          ) : (
            <Empty title="No employers yet">Add one to start tracking jobs.</Empty>
          )
        ) : (
          <>
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr className="border-b border-border">
                    <th className={TH}>Employer</th>
                    <th className={TH}>ATS</th>
                    <th className={TH}>Country</th>
                    <th className={TH}>Status</th>
                    <th className={TH}>Updated</th>
                    <th />
                  </tr>
                </thead>
                <tbody>
                  {q.data.items.map((e) => (
                    <tr key={e.id} className={TR}>
                      <td className="px-5 py-3">
                        <a
                          href={e.careers_url}
                          target="_blank"
                          rel="noreferrer"
                          className="group inline-flex items-center gap-1.5 font-medium hover:text-primary"
                        >
                          {e.name}
                          <ExternalLink className="size-3 opacity-0 group-hover:opacity-100" />
                        </a>
                        <p className="font-mono text-[11px] text-muted-foreground">{e.slug}</p>
                      </td>
                      <td className="px-3 py-3">
                        <Badge>{e.ats_type}</Badge>
                      </td>
                      <td className="px-3 py-3 text-muted-foreground">
                        {e.country?.toLowerCase() === "kenya" ? (
                          <Badge tone="primary">Kenya</Badge>
                        ) : (
                          (e.country ?? "—")
                        )}
                      </td>
                      <td className="px-3 py-3">
                        <button onClick={() => toggle.mutate(e)} title="Toggle active">
                          <Badge tone={e.is_active ? "success" : "neutral"}>
                            {e.is_active ? "active" : "paused"}
                          </Badge>
                        </button>
                      </td>
                      <td className="px-3 py-3 font-mono text-xs text-muted-foreground">
                        {ago(e.updated_at)}
                      </td>
                      <td className="px-3 py-3">
                        <div className="flex justify-end gap-1">
                          <Button
                            size="icon"
                            variant="ghost"
                            aria-label="Scan now"
                            disabled={!e.is_active}
                            onClick={() => scan.mutate(e)}
                          >
                            <Play />
                          </Button>
                          <Button
                            size="icon"
                            variant="ghost"
                            aria-label="Edit"
                            onClick={() => setEditing(e)}
                          >
                            <Pencil />
                          </Button>
                          <Button
                            size="icon"
                            variant="ghost"
                            aria-label="Delete"
                            onClick={async () => {
                              const ok = await confirm({
                                title: `Delete ${e.name}?`,
                                description:
                                  "The employer and all of its jobs are removed. Your saved or applied marks for those jobs are kept only if you also keep the employer.",
                                confirmLabel: "Delete employer",
                                tone: "danger",
                              });
                              if (ok) del.mutate(e);
                            }}
                          >
                            <Trash2 />
                          </Button>
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <Pager total={q.data.total} limit={LIMIT} offset={offset} onChange={setOffset} />
          </>
        )}
      </Card>
      {editing && (
        <EmployerForm
          employer={editing === "new" ? null : editing}
          onClose={() => setEditing(null)}
          onSaved={() => {
            setEditing(null);
            invalidate();
          }}
        />
      )}
    </>
  );
}

function EmployerForm({
  employer,
  onClose,
  onSaved,
}: {
  employer: Employer | null;
  onClose: () => void;
  onSaved: () => void;
}) {
  const [f, setF] = useState<EmployerInput>(
    employer ?? {
      name: "",
      slug: "",
      careers_url: "",
      ats_type: "greenhouse",
      ats_identifier: "",
      selector_config: null,
      country: "",
      is_active: true,
    },
  );
  const [selector, setSelector] = useState(
    employer?.selector_config ? JSON.stringify(employer.selector_config, null, 2) : "",
  );
  const [found, setFound] = useState<Discovery | null>(null);
  const detect = useMutation({
    mutationFn: () =>
      api<Discovery>("/api/v1/employers/discover", {
        method: "POST",
        body: { url: f.careers_url },
      }),
    onSuccess: (d) => {
      setFound(d);
      if (!d.detected || !d.ats_type) return;
      setF((p) => ({
        ...p,
        ats_type: d.ats_type as AtsType,
        ats_identifier: d.ats_identifier,
        name: p.name || d.suggested_name,
        slug: p.slug || d.suggested_slug,
      }));
      if (d.selector_config) setSelector(JSON.stringify(d.selector_config, null, 2));
    },
    onError: (e) => toast.error(errMsg(e)),
  });
  const set = <K extends keyof EmployerInput>(k: K, v: EmployerInput[K]) =>
    setF((p) => ({ ...p, [k]: v }));

  const save = useMutation({
    mutationFn: (body: EmployerInput) =>
      employer
        ? api(`/api/v1/employers/${employer.id}`, { method: "PATCH", body })
        : api("/api/v1/employers", { method: "POST", body }),
    onSuccess: () => {
      toast.success(employer ? "Employer updated" : "Employer added");
      onSaved();
    },
    onError: (e) => toast.error(errMsg(e)),
  });

  const submit = (ev: FormEvent): void => {
    ev.preventDefault();
    // Keep whatever is in the box (it is pre-filled from the saved config), so editing an
    // employer never silently drops filters such as {"country": "ke"}.
    let selector_config: Record<string, unknown> | null = null;
    if (selector.trim()) {
      try {
        selector_config = JSON.parse(selector);
      } catch {
        toast.error("Config must be valid JSON");
        return;
      }
      if (
        f.ats_type === "generic_html" &&
        (!selector_config?.["item_selector"] || !selector_config?.["title_selector"])
      ) {
        toast.error("Selector config needs item_selector and title_selector");
        return;
      }
    }
    save.mutate({
      ...f,
      ats_identifier: f.ats_identifier || null,
      country: f.country || null,
      selector_config,
    });
  };

  return (
    <Modal open onClose={onClose} title={employer ? `Edit ${employer.name}` : "Add employer"}>
      <form onSubmit={submit} className="grid gap-4">
        <div className="grid grid-cols-2 gap-3">
          <label>
            <Label>Name</Label>
            <Input
              required
              maxLength={200}
              value={f.name}
              onChange={(e) => {
                const name = e.target.value;
                setF((p) => ({
                  ...p,
                  name,
                  slug: employer
                    ? p.slug
                    : name
                        .toLowerCase()
                        .replace(/[^a-z0-9]+/g, "-")
                        .replace(/^-|-$/g, ""),
                }));
              }}
            />
          </label>
          <label>
            <Label>Slug</Label>
            <Input
              required
              pattern="^[a-z0-9]+(?:-[a-z0-9]+)*$"
              maxLength={100}
              className="font-mono"
              value={f.slug}
              onChange={(e) => set("slug", e.target.value)}
            />
          </label>
        </div>
        <label>
          <Label>Careers URL</Label>
          <div className="flex gap-2">
            <Input
              required
              type="url"
              value={f.careers_url}
              onChange={(e) => set("careers_url", e.target.value)}
            />
            {!employer && (
              <Button
                type="button"
                disabled={!f.careers_url || detect.isPending}
                onClick={() => detect.mutate()}
              >
                <Wand2 />
                {detect.isPending ? "Checking…" : "Detect"}
              </Button>
            )}
          </div>
        </label>
        {found && (
          <div className="rounded-md border border-border bg-surface p-3 text-xs">
            {found.detected ? (
              <>
                <p className="font-medium">
                  {found.verified ? "Found and verified" : "Found, but not verified"}:{" "}
                  <span className="font-mono">
                    {found.ats_type} · {found.ats_identifier}
                  </span>
                  {found.jobs_found !== null && ` · ${found.jobs_found} jobs`}
                </p>
                {found.sample_titles.length > 0 && (
                  <p className="mt-1 text-muted-foreground">
                    e.g. {found.sample_titles.join(" · ")}
                  </p>
                )}
              </>
            ) : (
              <p className="font-medium">No known applicant-tracking system found</p>
            )}
            {found.notes.map((n) => (
              <p key={n} className="mt-1 text-muted-foreground">
                {n}
              </p>
            ))}
          </div>
        )}
        <div className="grid grid-cols-2 gap-3">
          <label>
            <Label>ATS type</Label>
            <Select value={f.ats_type} onChange={(e) => set("ats_type", e.target.value as AtsType)}>
              {ATS_TYPES.map((a) => (
                <option key={a}>{a}</option>
              ))}
            </Select>
          </label>
          <label>
            <Label hint={f.ats_type === "generic_html" ? "optional" : "required"}>
              ATS identifier
            </Label>
            <Input
              required={f.ats_type !== "generic_html"}
              placeholder={ID_PLACEHOLDER[f.ats_type]}
              className="font-mono"
              value={f.ats_identifier ?? ""}
              onChange={(e) => set("ats_identifier", e.target.value)}
            />
          </label>
        </div>
        {(CONFIG_HELP[f.ats_type] || selector.trim()) && (
          <label>
            <Label hint={CONFIG_HELP[f.ats_type]?.hint ?? "JSON"}>Source config</Label>
            <textarea
              rows={5}
              value={selector}
              onChange={(e) => setSelector(e.target.value)}
              placeholder={CONFIG_HELP[f.ats_type]?.example}
              className="w-full rounded-md border border-input bg-surface p-3 font-mono text-xs focus:outline-none focus:ring-2 focus:ring-ring/60"
            />
          </label>
        )}
        <label>
          <Label>Country</Label>
          <Input value={f.country ?? ""} onChange={(e) => set("country", e.target.value)} />
        </label>
        <label className="flex items-center gap-2 text-sm">
          <input
            type="checkbox"
            className="accent-primary"
            checked={f.is_active}
            onChange={(e) => set("is_active", e.target.checked)}
          />
          Active — include in scans
        </label>
        <div className="flex justify-end gap-2 pt-2">
          <Button type="button" variant="ghost" onClick={onClose}>
            Cancel
          </Button>
          <Button type="submit" variant="primary" disabled={save.isPending}>
            {save.isPending ? "Saving…" : "Save"}
          </Button>
        </div>
      </form>
    </Modal>
  );
}
