import { Check, Copy, Mail } from "lucide-react";
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { toast } from "sonner";
import { RotateCcw } from "lucide-react";
import type { PreviousApplication } from "@/lib/hunt";
import { api, useSettings } from "@/lib/api";
import { buttonVariants } from "@/components/kit";
import { fmtDay } from "@/lib/format";
import { cn } from "@/lib/utils";

const STAGE_TEXT: Record<PreviousApplication["stage"], string> = {
  applied: "applied, no answer yet",
  interview: "reached the interview stage",
  offer: "received an offer",
  rejected: "were rejected",
};

/** "You applied to this role before": a repost of a job you already went for. */
export function PreviousApplicationNote({ prior }: { prior: PreviousApplication }) {
  return (
    <p
      role="note"
      className="mt-3 flex items-start gap-2 rounded-lg border border-warning/25 bg-warning-tint px-3 py-2 text-[13px]"
    >
      <RotateCcw className="mt-0.5 size-4 shrink-0 text-warning" strokeWidth={1.75} />
      <span>
        <span className="font-medium">You applied to a similar role before:</span> “{prior.title}”
        {prior.applied_on && <> on {fmtDay(prior.applied_on, "MMM d")}</>}, you{" "}
        {STAGE_TEXT[prior.stage]}
        {prior.stage !== "applied" && prior.updated_on && (
          <> on {fmtDay(prior.updated_on, "MMM d")}</>
        )}
        . It may be the same opening posted again.
      </span>
    </p>
  );
}

function CopyButton({ text, label }: { text: string; label: string }) {
  const [done, setDone] = useState(false);
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(text);
      setDone(true);
      setTimeout(() => setDone(false), 1500);
    } catch {
      toast.error("Could not copy: select the text and copy it by hand");
    }
  };
  return (
    <button
      type="button"
      onClick={copy}
      className={cn(buttonVariants({ variant: "secondary", size: "sm" }), "gap-1.5")}
    >
      {done ? <Check /> : <Copy />}
      {done ? "Copied" : label}
    </button>
  );
}

/** The Gmail account to open the draft in: your alert address, when it is a Gmail one. */
function useGmailAccount(): string | null {
  const { baseUrl } = useSettings();
  const prefs = useQuery({
    queryKey: ["preferences", baseUrl],
    queryFn: () => api<{ notify_email_to?: string | null }>("/api/v1/preferences"),
    staleTime: 60_000,
  });
  const to = prefs.data?.notify_email_to ?? null;
  return to && /@(gmail|googlemail)\.com$/i.test(to) ? to : null;
}

/** E-mail applications: the address and the exact subject the posting asks for, ready to use. */
export function HowToApply({
  email,
  subject,
  title,
}: {
  email: string;
  subject: string | null;
  title: string;
}) {
  const su = subject ?? `Application: ${title}`;
  const account = useGmailAccount();
  // authuser picks the right Google account when several are signed in in this browser; without
  // it Google can open the account that has no Gmail and show its Gmail intro page instead.
  const gmail = `https://mail.google.com/mail/?${account ? `authuser=${encodeURIComponent(account)}&` : ""}view=cm&fs=1&to=${encodeURIComponent(email)}&su=${encodeURIComponent(su)}`;
  const mailto = `mailto:${email}?subject=${encodeURIComponent(su)}`;
  return (
    <section
      aria-label="How to apply by e-mail"
      className="mt-3 rounded-lg border border-border bg-surface p-3"
    >
      <p className="eyebrow">Apply by e-mail</p>
      <dl className="mt-1.5 grid grid-cols-[4.5rem_minmax(0,1fr)] gap-x-3 gap-y-1 text-[13px]">
        <dt className="text-muted-foreground">To</dt>
        <dd className="font-mono text-xs [overflow-wrap:anywhere]">{email}</dd>
        <dt className="text-muted-foreground">Subject</dt>
        <dd className="font-mono text-xs [overflow-wrap:anywhere]">
          {subject ?? (
            <span className="text-muted-foreground">not stated, so a plain one is used</span>
          )}
        </dd>
      </dl>
      <div className="mt-2.5 flex flex-wrap gap-2">
        <CopyButton text={email} label="Copy address" />
        {subject && <CopyButton text={subject} label="Copy subject" />}
        <a
          href={gmail}
          target="_blank"
          rel="noreferrer"
          className={buttonVariants({ variant: "primary", size: "sm" })}
        >
          <Mail /> Open in Gmail
        </a>
        <a href={mailto} className={buttonVariants({ variant: "ghost", size: "sm" })}>
          Default mail app
        </a>
      </div>
      <p className="mt-2 text-[12px] text-muted-foreground">
        {account ? `Opens Gmail as ${account}. ` : ""}Attach your CV yourself and check the subject
        matches the advert before you send.
      </p>
    </section>
  );
}
