import { useState } from "react";
import { ChevronDown, Plus, Trash2 } from "lucide-react";
import type { ChecklistItem, Contact, Interview, TrackedJob } from "@/lib/api";
import { Button, Input } from "@/components/kit";
import { fmt } from "@/lib/format";

export type DetailsPatch = Partial<Pick<TrackedJob, "contacts" | "interviews" | "checklist">>;

const SECTION = "mb-1.5 text-[11px] uppercase tracking-wider text-muted-foreground";

/** Contacts, interviews and the preparation checklist of one tracked job. */
export function TrackerDetails({
  job,
  onPatch,
}: {
  job: TrackedJob;
  onPatch: (p: DetailsPatch) => void;
}) {
  const done = job.checklist.filter((c) => c.done).length;
  const [contact, setContact] = useState<Contact>({
    name: "",
    role: null,
    email: null,
    phone: null,
  });
  const [when, setWhen] = useState("");
  const [kind, setKind] = useState("");
  const [item, setItem] = useState("");

  const addContact = () => {
    if (!contact.name.trim()) return;
    onPatch({ contacts: [...job.contacts, { ...contact, name: contact.name.trim() }] });
    setContact({ name: "", role: null, email: null, phone: null });
  };
  const addInterview = () => {
    if (!when || !kind.trim()) return;
    const next: Interview = { at: new Date(when).toISOString(), kind: kind.trim(), notes: null };
    onPatch({
      interviews: [...job.interviews, next].sort((a, b) => a.at.localeCompare(b.at)),
    });
    setWhen("");
    setKind("");
  };
  const addItem = () => {
    if (!item.trim()) return;
    onPatch({ checklist: [...job.checklist, { text: item.trim(), done: false }] });
    setItem("");
  };
  const setDone = (i: number, value: boolean) =>
    onPatch({
      checklist: job.checklist.map((c, k): ChecklistItem => (k === i ? { ...c, done: value } : c)),
    });

  return (
    <details className="group mt-3 rounded-md border border-border">
      <summary className="flex cursor-pointer list-none items-center justify-between px-3 py-2 text-xs font-medium">
        <span>
          Details
          <span className="ml-2 font-normal text-muted-foreground">
            {job.contacts.length} contact{job.contacts.length === 1 ? "" : "s"} ·{" "}
            {job.interviews.length} interview{job.interviews.length === 1 ? "" : "s"} · {done}/
            {job.checklist.length} done
          </span>
        </span>
        <ChevronDown className="size-3.5 transition-transform group-open:rotate-180" />
      </summary>
      <div className="space-y-4 border-t border-border p-3 text-xs">
        <div>
          <p className={SECTION}>Interviews</p>
          <ul className="space-y-1">
            {job.interviews.map((iv, i) => (
              <li key={`${iv.at}-${i}`} className="flex items-center justify-between gap-2">
                <span>
                  <span className="font-mono">{fmt(iv.at, "MMM d, HH:mm")}</span> · {iv.kind}
                </span>
                <button
                  type="button"
                  aria-label="Remove interview"
                  className="text-muted-foreground hover:text-destructive"
                  onClick={() => onPatch({ interviews: job.interviews.filter((_, k) => k !== i) })}
                >
                  <Trash2 className="size-3.5" />
                </button>
              </li>
            ))}
          </ul>
          <div className="mt-1.5 flex flex-wrap gap-1.5">
            <Input
              type="datetime-local"
              aria-label="Interview time"
              className="h-8 w-full text-xs"
              value={when}
              onChange={(e) => setWhen(e.target.value)}
            />
            <Input
              aria-label="Interview type"
              placeholder="Phone screen, panel…"
              className="h-8 min-w-0 flex-1 text-xs"
              value={kind}
              onChange={(e) => setKind(e.target.value)}
            />
            <Button size="icon" aria-label="Add interview" onClick={addInterview}>
              <Plus />
            </Button>
          </div>
        </div>

        <div>
          <p className={SECTION}>Contacts</p>
          <ul className="space-y-1">
            {job.contacts.map((c, i) => (
              <li key={`${c.name}-${i}`} className="flex items-center justify-between gap-2">
                <span className="min-w-0 truncate">
                  <span className="font-medium">{c.name}</span>
                  {c.role && <span className="text-muted-foreground"> · {c.role}</span>}
                  {c.email && (
                    <>
                      {" · "}
                      <a className="text-primary hover:underline" href={`mailto:${c.email}`}>
                        {c.email}
                      </a>
                    </>
                  )}
                  {c.phone && <span className="text-muted-foreground"> · {c.phone}</span>}
                </span>
                <button
                  type="button"
                  aria-label="Remove contact"
                  className="text-muted-foreground hover:text-destructive"
                  onClick={() => onPatch({ contacts: job.contacts.filter((_, k) => k !== i) })}
                >
                  <Trash2 className="size-3.5" />
                </button>
              </li>
            ))}
          </ul>
          <div className="mt-1.5 grid grid-cols-2 gap-1.5">
            <Input
              aria-label="Contact name"
              placeholder="Name"
              className="h-8 text-xs"
              value={contact.name}
              onChange={(e) => setContact({ ...contact, name: e.target.value })}
            />
            <Input
              aria-label="Contact role"
              placeholder="Role"
              className="h-8 text-xs"
              value={contact.role ?? ""}
              onChange={(e) => setContact({ ...contact, role: e.target.value || null })}
            />
            <Input
              aria-label="Contact e-mail"
              type="email"
              placeholder="E-mail"
              className="h-8 text-xs"
              value={contact.email ?? ""}
              onChange={(e) => setContact({ ...contact, email: e.target.value || null })}
            />
            <div className="flex gap-1.5">
              <Input
                aria-label="Contact phone"
                placeholder="Phone"
                className="h-8 min-w-0 flex-1 text-xs"
                value={contact.phone ?? ""}
                onChange={(e) => setContact({ ...contact, phone: e.target.value || null })}
              />
              <Button size="icon" aria-label="Add contact" onClick={addContact}>
                <Plus />
              </Button>
            </div>
          </div>
        </div>

        <div>
          <p className={SECTION}>Preparation checklist</p>
          <ul className="space-y-1">
            {job.checklist.map((c, i) => (
              <li key={`${c.text}-${i}`} className="flex items-center justify-between gap-2">
                <label className="flex min-w-0 items-center gap-2">
                  <input
                    type="checkbox"
                    className="accent-primary"
                    checked={c.done}
                    onChange={(e) => setDone(i, e.target.checked)}
                  />
                  <span className={c.done ? "text-muted-foreground line-through" : undefined}>
                    {c.text}
                  </span>
                </label>
                <button
                  type="button"
                  aria-label="Remove item"
                  className="text-muted-foreground hover:text-destructive"
                  onClick={() => onPatch({ checklist: job.checklist.filter((_, k) => k !== i) })}
                >
                  <Trash2 className="size-3.5" />
                </button>
              </li>
            ))}
          </ul>
          <div className="mt-1.5 flex gap-1.5">
            <Input
              aria-label="New checklist item"
              placeholder="Add a step…"
              className="h-8 flex-1 text-xs"
              value={item}
              onChange={(e) => setItem(e.target.value)}
              onKeyDown={(e) => e.key === "Enter" && addItem()}
            />
            <Button size="icon" aria-label="Add item" onClick={addItem}>
              <Plus />
            </Button>
          </div>
        </div>
      </div>
    </details>
  );
}
