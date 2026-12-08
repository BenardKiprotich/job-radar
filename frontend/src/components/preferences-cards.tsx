import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { Send } from "lucide-react";
import { api, ApiError, useSettings } from "@/lib/api";
import { Button, Card, CardHeader, Input, Label, Skeleton } from "@/components/kit";
import { useConfirm } from "@/components/confirm-dialog";
import { useSendBestMatches } from "@/lib/best-matches";

interface Preferences {
  max_undated_age_days: number;
  scan_stale_after_hours: number;
  default_scan_stale_after_hours: number;
  catch_up_on_start: boolean;
  role_keywords: string[];
  default_role_keywords: string[];
  role_keywords_is_default: boolean;
  hunt_profile_is_custom: boolean;
  muted_employer_ids: number[];
  muted_title_words: string[];
  notify_min_score: number;
  notify_email_to: string | null;
  source_alert_after_runs: number;
  notify_desktop: boolean;
  notify_email: boolean;
  notify_desktop_available: boolean;
  notify_email_configured: boolean;
}
interface HuntProfile {
  toml: string;
  is_custom: boolean;
}

const errMsg = (e: unknown) => (e instanceof ApiError ? e.message : String(e));

function usePreferences() {
  const { baseUrl } = useSettings();
  return useQuery({
    queryKey: ["preferences", baseUrl],
    queryFn: () => api<Preferences>("/api/v1/preferences"),
  });
}

function useSave() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: Record<string, unknown>) =>
      api<Preferences>("/api/v1/preferences", { method: "PUT", body }),
    onSuccess: () => {
      toast.success("Saved");
      qc.invalidateQueries();
    },
    onError: (e) => toast.error(errMsg(e)),
  });
}

/** Scan freshness: when to warn, and the optional catch-up scan at startup. */
export function ScanPreferencesCard() {
  const prefs = usePreferences();
  const save = useSave();
  const [hours, setHours] = useState("");
  useEffect(() => {
    if (prefs.data) setHours(String(prefs.data.scan_stale_after_hours));
  }, [prefs.data]);
  const parsed = Number(hours);
  const valid = Number.isInteger(parsed) && parsed >= 1 && parsed <= 8760;

  return (
    <Card>
      <CardHeader title="Scan freshness" sub="No scheduler: you decide when to scan" />
      <div className="grid gap-4 p-5">
        {prefs.isLoading || !prefs.data ? (
          <Skeleton className="h-24" />
        ) : (
          <>
            <form
              className="flex flex-wrap items-end gap-3"
              onSubmit={(e) => {
                e.preventDefault();
                if (valid) save.mutate({ scan_stale_after_hours: parsed });
              }}
            >
              <label className="w-64">
                <Label hint="hours">Warn if last scan is older</Label>
                <Input
                  type="number"
                  min={1}
                  max={8760}
                  value={hours}
                  onChange={(e) => setHours(e.target.value)}
                />
              </label>
              <Button
                type="submit"
                variant="primary"
                disabled={!valid || save.isPending || parsed === prefs.data.scan_stale_after_hours}
              >
                Save
              </Button>
            </form>
            <label className="flex items-start gap-2 text-sm">
              <input
                type="checkbox"
                className="mt-0.5 accent-primary"
                checked={prefs.data.catch_up_on_start}
                disabled={save.isPending}
                onChange={(e) => save.mutate({ catch_up_on_start: e.target.checked })}
              />
              <span>
                Run one scan automatically when the API starts, if the last scan is older than this.{" "}
                <span className="text-muted-foreground">(Handy on a laptop.)</span>
              </span>
            </label>
          </>
        )}
      </div>
    </Card>
  );
}

/** Role keywords (quick) and the full hunt profile (advanced TOML editor). */
export function RoleProfileCard() {
  const confirm = useConfirm();
  const { baseUrl } = useSettings();
  const qc = useQueryClient();
  const prefs = usePreferences();
  const save = useSave();
  const [words, setWords] = useState("");
  useEffect(() => {
    if (prefs.data) setWords(prefs.data.role_keywords.join(", "));
  }, [prefs.data]);

  const profile = useQuery({
    queryKey: ["hunt-profile", baseUrl],
    queryFn: () => api<HuntProfile>("/api/v1/preferences/hunt-profile"),
  });
  const [toml, setToml] = useState("");
  const [profileError, setProfileError] = useState<string | null>(null);
  useEffect(() => {
    if (profile.data) setToml(profile.data.toml);
  }, [profile.data]);

  const saveProfile = useMutation({
    mutationFn: (value: string | null) =>
      api<HuntProfile>("/api/v1/preferences/hunt-profile", {
        method: "PUT",
        body: { toml: value },
      }),
    onSuccess: () => {
      setProfileError(null);
      toast.success("Hunt profile saved");
      qc.invalidateQueries();
    },
    onError: (e) => setProfileError(errMsg(e)),
  });

  const parsedWords = words
    .split(/[,\n]/)
    .map((w) => w.trim())
    .filter(Boolean);

  return (
    <Card>
      <CardHeader
        title="Your role profile"
        sub="Decides what counts as 'your role' and how jobs are grouped"
      />
      <div className="grid gap-5 p-5">
        {prefs.isLoading || !prefs.data ? (
          <Skeleton className="h-24" />
        ) : (
          <div className="grid gap-2">
            <Label hint="comma or one per line">Role keywords</Label>
            <textarea
              rows={3}
              aria-label="Role keywords"
              value={words}
              onChange={(e) => setWords(e.target.value)}
              className="w-full rounded-md border border-input bg-surface p-3 font-mono text-xs focus:outline-none focus:ring-2 focus:ring-ring/60"
            />
            <p className="text-xs text-muted-foreground">
              Whole words or phrases found in a job title mark it “your role” and list it first.
            </p>
            <div className="flex flex-wrap gap-2">
              <Button
                variant="primary"
                disabled={save.isPending || parsedWords.length === 0}
                onClick={() => save.mutate({ role_keywords: parsedWords })}
              >
                Save keywords
              </Button>
              {!prefs.data.role_keywords_is_default && (
                <Button
                  variant="ghost"
                  disabled={save.isPending}
                  onClick={() => save.mutate({ role_keywords: null })}
                >
                  Reset to defaults
                </Button>
              )}
            </div>
          </div>
        )}

        <details className="rounded-lg border border-border">
          <summary className="cursor-pointer px-4 py-3 text-sm font-medium">
            Advanced: edit the hunt profile (TOML)
            {profile.data?.is_custom && (
              <span className="ml-2 rounded-full bg-primary/20 px-2 text-[11px]">customised</span>
            )}
          </summary>
          <div className="grid gap-3 border-t border-border p-4">
            <p className="text-xs text-muted-foreground">
              Defines the role groups, technologies and exclusions (contract, remote-only,
              frontend). It is validated before saving, including every regular expression.
            </p>
            <textarea
              rows={18}
              spellCheck={false}
              value={toml}
              onChange={(e) => setToml(e.target.value)}
              aria-label="Hunt profile TOML"
              className="w-full rounded-md border border-input bg-surface p-3 font-mono text-xs leading-relaxed focus:outline-none focus:ring-2 focus:ring-ring/60"
            />
            {profileError && (
              <p
                role="alert"
                className="rounded-lg border border-destructive/40 bg-destructive/10 px-3 py-2 text-sm"
              >
                {profileError}
              </p>
            )}
            <div className="flex flex-wrap gap-2">
              <Button
                variant="primary"
                disabled={saveProfile.isPending || toml === profile.data?.toml}
                onClick={() => saveProfile.mutate(toml)}
              >
                Validate &amp; save
              </Button>
              {profile.data?.is_custom && (
                <Button
                  variant="ghost"
                  disabled={saveProfile.isPending}
                  onClick={async () => {
                    const ok = await confirm({
                      title: "Restore the packaged hunt profile?",
                      description:
                        "Your edited role groups, technologies and exclusions are replaced by the packaged defaults.",
                      confirmLabel: "Restore default",
                      tone: "danger",
                    });
                    if (ok) saveProfile.mutate(null);
                  }}
                >
                  Restore packaged default
                </Button>
              )}
            </div>
          </div>
        </details>
      </div>
    </Card>
  );
}

/** Announce strong new matches after a scan (desktop notification and/or e-mail). */
export function NotificationsCard() {
  const qc = useQueryClient();
  const prefs = usePreferences();
  const save = useSave();
  const [score, setScore] = useState("");
  useEffect(() => {
    if (prefs.data) setScore(String(prefs.data.notify_min_score));
  }, [prefs.data]);
  const parsed = Number(score);
  const valid = score.trim() !== "" && Number.isInteger(parsed) && parsed >= 0 && parsed <= 100;
  const best = useSendBestMatches();
  const test = useMutation({
    mutationFn: () =>
      api<{ results: { channel: string; ok: boolean; detail: string }[] }>(
        "/api/v1/notifications/test",
        { method: "POST" },
      ),
    onSuccess: (r) => {
      qc.invalidateQueries({ queryKey: ["notifications"] });
      const extras = r.results.filter((x) => x.channel !== "app");
      const name = (c: string) => (c === "desktop" ? "System pop-up" : "E-mail");
      if (extras.length === 0) toast.message("Test added to the bell (no other channel is on)");
      extras.forEach((x) =>
        x.ok
          ? toast.success(`${name(x.channel)}: ${x.detail}`)
          : toast.error(`${name(x.channel)}: ${x.detail}`),
      );
    },
    onError: (e) => toast.error(errMsg(e)),
  });
  const p = prefs.data;

  return (
    <Card>
      <CardHeader
        title="Notifications"
        sub="Alerts always appear in the bell. Pop-ups and e-mail are optional extras"
      />
      <div className="grid gap-4 p-5">
        {prefs.isLoading || !p ? (
          <Skeleton className="h-24" />
        ) : (
          <>
            <form
              className="flex flex-wrap items-end gap-3"
              onSubmit={(e) => {
                e.preventDefault();
                if (valid) save.mutate({ notify_min_score: parsed });
              }}
            >
              <label className="w-64">
                <Label hint="0–100">Notify at score of</Label>
                <Input
                  type="number"
                  min={0}
                  max={100}
                  value={score}
                  onChange={(e) => setScore(e.target.value)}
                />
              </label>
              <Button
                type="submit"
                variant="primary"
                disabled={!valid || save.isPending || parsed === p.notify_min_score}
              >
                Save
              </Button>
            </form>
            <SourceAlertField
              value={p.source_alert_after_runs}
              busy={save.isPending}
              onSave={(n) => save.mutate({ source_alert_after_runs: n })}
            />
            <label className="flex items-start gap-2 text-sm">
              <input
                type="checkbox"
                className="mt-0.5 accent-primary"
                checked={p.notify_desktop}
                disabled={save.isPending}
                onChange={(e) => save.mutate({ notify_desktop: e.target.checked })}
              />
              <span>
                System pop-up (a desktop notification outside the browser)
                {!p.notify_desktop_available && (
                  <span className="text-muted-foreground">
                    {" "}
                    — <code>notify-send</code> was not found on the machine running the API
                  </span>
                )}
              </span>
            </label>
            <EmailRecipientField
              value={p.notify_email_to ?? ""}
              busy={save.isPending}
              onSave={(v) => save.mutate({ notify_email_to: v || null })}
            />
            <label className="flex items-start gap-2 text-sm">
              <input
                type="checkbox"
                className="mt-0.5 accent-primary"
                checked={p.notify_email}
                disabled={save.isPending}
                onChange={(e) => save.mutate({ notify_email: e.target.checked })}
              />
              <span>
                E-mail
                {!p.notify_email_configured && (
                  <span className="text-muted-foreground">
                    {" "}
                    — set <code>JOBRADAR_SMTP_HOST</code> and <code>JOBRADAR_NOTIFY_EMAIL_TO</code>{" "}
                    in the backend <code>.env</code>
                  </span>
                )}
              </span>
            </label>
            <div className="flex flex-wrap items-center gap-2">
              <Button disabled={test.isPending} onClick={() => test.mutate()}>
                Send a test notification
              </Button>
              <Button
                variant="primary"
                disabled={best.isPending}
                onClick={() => best.mutate()}
                title="Sends the top jobs right now, new or not, to every channel that is on"
              >
                <Send />
                {best.isPending ? "Sending…" : "Send me my current best matches"}
              </Button>
            </div>
            {!p.notify_email && (
              <p className="text-xs text-muted-foreground">
                E-mail is off, so “best matches” only reaches the bell. Tick E-mail above to get
                them by e-mail too.
              </p>
            )}
          </>
        )}
      </div>
    </Card>
  );
}

function SourceAlertField({
  value,
  busy,
  onSave,
}: {
  value: number;
  busy: boolean;
  onSave: (n: number) => void;
}) {
  const [text, setText] = useState(String(value));
  useEffect(() => setText(String(value)), [value]);
  const n = Number(text);
  const valid = text.trim() !== "" && Number.isInteger(n) && n >= 0 && n <= 20;
  return (
    <form
      className="flex flex-wrap items-end gap-3"
      onSubmit={(e) => {
        e.preventDefault();
        if (valid) onSave(n);
      }}
    >
      <label className="w-64">
        <Label hint="scans, 0 = off">Alert when a source is broken for</Label>
        <Input
          type="number"
          min={0}
          max={20}
          value={text}
          onChange={(e) => setText(e.target.value)}
        />
      </label>
      <Button type="submit" variant="primary" disabled={!valid || busy || n === value}>
        Save
      </Button>
    </form>
  );
}

interface CvInfo {
  text: string | null;
  is_custom: boolean;
  words: number;
  skills: string[];
}

/** Your CV as text, kept locally, to show each job's skill match. */
export function CvCard() {
  const confirm = useConfirm();
  const { baseUrl } = useSettings();
  const qc = useQueryClient();
  const q = useQuery({
    queryKey: ["cv", baseUrl],
    queryFn: () => api<CvInfo>("/api/v1/preferences/cv"),
  });
  const [text, setText] = useState("");
  useEffect(() => {
    if (q.data) setText(q.data.text ?? "");
  }, [q.data]);
  const save = useMutation({
    // null = back to the default CV; "" = no CV (matching off)
    mutationFn: (value: string | null) =>
      api<CvInfo>("/api/v1/preferences/cv", { method: "PUT", body: { text: value } }),
    onSuccess: (d) => {
      toast.success(
        !d.text
          ? "CV matching is off"
          : d.is_custom
            ? `CV saved (${d.skills.length} skills recognised)`
            : "Default CV restored",
      );
      qc.invalidateQueries();
    },
    onError: (e) => toast.error(errMsg(e)),
  });
  const saved = q.data?.text ?? "";
  return (
    <Card>
      <CardHeader
        title="Your CV"
        sub={
          q.data?.is_custom
            ? "Your own CV. It stays on this machine and only powers the “CV match” on jobs"
            : q.data?.text
              ? "Using the default CV. Edit it and save to make it yours"
              : "No CV: CV match is off"
        }
      />
      <div className="grid gap-3 p-5">
        {q.isLoading ? (
          <Skeleton className="h-32" />
        ) : (
          <>
            <textarea
              rows={7}
              aria-label="CV text"
              value={text}
              maxLength={60000}
              onChange={(e) => setText(e.target.value)}
              placeholder="Paste your CV here…"
              className="w-full rounded-md border border-input bg-surface p-3 font-mono text-xs focus:outline-none focus:ring-2 focus:ring-ring/60"
            />
            {q.data && q.data.skills.length > 0 && (
              <p className="text-xs text-muted-foreground">
                Skills recognised: {q.data.skills.join(", ")}
              </p>
            )}
            <div className="flex flex-wrap gap-2">
              <Button
                variant="primary"
                disabled={save.isPending || !text.trim() || text.trim() === saved.trim()}
                onClick={() => save.mutate(text)}
              >
                Save CV
              </Button>
              {q.data?.is_custom && (
                <Button
                  disabled={save.isPending}
                  onClick={async () => {
                    const ok = await confirm({
                      title: "Go back to the default CV?",
                      description:
                        "The CV you saved is replaced by the one that ships with the app.",
                      confirmLabel: "Use default CV",
                    });
                    if (ok) save.mutate(null);
                  }}
                >
                  Reset to default
                </Button>
              )}
              {saved && (
                <Button
                  variant="ghost"
                  disabled={save.isPending}
                  onClick={async () => {
                    const ok = await confirm({
                      title: "Turn CV match off?",
                      description:
                        "Jobs will stop showing a CV match until you save a CV or reset to the default one.",
                      confirmLabel: "Turn off",
                    });
                    if (ok) save.mutate("");
                  }}
                >
                  Turn CV match off
                </Button>
              )}
            </div>
          </>
        )}
      </div>
    </Card>
  );
}

/** Employers and title words hidden from My hunt. */
export function MutedCard() {
  const { baseUrl } = useSettings();
  const qc = useQueryClient();
  const prefs = usePreferences();
  const employers = useQuery({
    queryKey: ["employers-names", baseUrl],
    queryFn: () =>
      api<{ items: { id: number; name: string }[] }>("/api/v1/employers", {
        query: { limit: 100 },
      }),
  });
  const save = useMutation({
    mutationFn: (body: Record<string, unknown>) =>
      api("/api/v1/preferences", { method: "PUT", body }),
    onSuccess: () => {
      toast.success("Saved");
      qc.invalidateQueries();
    },
    onError: (e) => toast.error(errMsg(e)),
  });
  const [word, setWord] = useState("");
  const p = prefs.data;
  const nameOf = (id: number) =>
    employers.data?.items.find((e) => e.id === id)?.name ?? `Employer #${id}`;
  const ids = p?.muted_employer_ids ?? [];
  const words = p?.muted_title_words ?? [];
  return (
    <Card>
      <CardHeader
        title="Hidden from My hunt"
        sub="They move to the “filtered out” group; saving or applying to one brings it back"
      />
      <div className="grid gap-4 p-5">
        {!p ? (
          <Skeleton className="h-20" />
        ) : (
          <>
            <div>
              <Label>Employers</Label>
              {ids.length === 0 ? (
                <p className="text-xs text-muted-foreground">
                  None. Use the “hide” button on a job card on My hunt.
                </p>
              ) : (
                <ul className="flex flex-wrap gap-1.5">
                  {ids.map((id) => (
                    <li key={id}>
                      <button
                        type="button"
                        title="Show this employer again"
                        className="rounded-full border border-border bg-surface px-2.5 py-1 text-xs hover:border-primary/60"
                        onClick={() =>
                          save.mutate({ muted_employer_ids: ids.filter((x) => x !== id) })
                        }
                      >
                        {nameOf(id)} ✕
                      </button>
                    </li>
                  ))}
                </ul>
              )}
            </div>
            <div>
              <Label hint="whole words in the job title">Title words</Label>
              <ul className="mb-2 flex flex-wrap gap-1.5">
                {words.map((w) => (
                  <li key={w}>
                    <button
                      type="button"
                      title="Stop hiding this word"
                      className="rounded-full border border-border bg-surface px-2.5 py-1 text-xs hover:border-primary/60"
                      onClick={() =>
                        save.mutate({ muted_title_words: words.filter((x) => x !== w) })
                      }
                    >
                      {w} ✕
                    </button>
                  </li>
                ))}
              </ul>
              <form
                className="flex gap-2"
                onSubmit={(e) => {
                  e.preventDefault();
                  const w = word.trim();
                  if (!w || words.includes(w)) return;
                  save.mutate({ muted_title_words: [...words, w] });
                  setWord("");
                }}
              >
                <Input
                  aria-label="Title word to hide"
                  placeholder="e.g. sales, teller, intern"
                  value={word}
                  onChange={(e) => setWord(e.target.value)}
                />
                <Button type="submit" disabled={!word.trim() || save.isPending}>
                  Hide
                </Button>
              </form>
            </div>
          </>
        )}
      </div>
    </Card>
  );
}

const EMAIL = /^[^@\s]+@[^@\s]+\.[^@\s]+$/;

/** Where e-mail alerts are sent. Empty = the server's default address. */
function EmailRecipientField({
  value,
  busy,
  onSave,
}: {
  value: string;
  busy: boolean;
  onSave: (v: string) => void;
}) {
  const [text, setText] = useState(value);
  useEffect(() => setText(value), [value]);
  const trimmed = text.trim();
  const valid = trimmed === "" || EMAIL.test(trimmed);
  return (
    <form
      className="grid gap-1.5"
      onSubmit={(e) => {
        e.preventDefault();
        if (valid) onSave(trimmed);
      }}
    >
      <label>
        <Label hint="alerts go here">Send e-mail alerts to</Label>
        <div className="flex flex-wrap gap-2">
          <Input
            type="email"
            className="min-w-0 flex-1"
            placeholder="you@example.com"
            value={text}
            aria-invalid={!valid}
            onChange={(e) => setText(e.target.value)}
          />
          <Button type="submit" variant="primary" disabled={!valid || busy || trimmed === value}>
            Save
          </Button>
        </div>
      </label>
      {!valid && <p className="text-xs text-destructive">Enter a valid e-mail address.</p>}
    </form>
  );
}
