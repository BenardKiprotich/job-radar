import { useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { FileDown, Mail, Send } from "lucide-react";
import { toast } from "sonner";
import { api, ApiError } from "@/lib/api";
import { downloadPdf } from "@/lib/apply";
import { Button, Input, Label, Modal, Select } from "@/components/kit";

const errMsg = (e: unknown) => (e instanceof ApiError ? e.message : String(e));

const STAGES = [
  { value: "", label: "All applications" },
  { value: "applied", label: "Waiting for a reply" },
  { value: "interview", label: "Interview stage" },
  { value: "offer", label: "Offers" },
  { value: "rejected", label: "Rejected" },
];

interface EmailResult {
  sent_to: string;
  attachment: string;
  applications: number;
}

/** The jobs you applied for as a PDF: save it, or send it to an e-mail address as an attachment. */
export function ApplicationsExport() {
  const [stage, setStage] = useState("");
  const [open, setOpen] = useState(false);
  const [to, setTo] = useState("");
  const [message, setMessage] = useState("");
  const save = useMutation({
    mutationFn: () => downloadPdf("/api/v1/hunt/applications.pdf", "GET", stage ? { stage } : {}),
    onSuccess: (d) => toast.success(`Saved ${d.filename}`),
    onError: (e) => toast.error(errMsg(e)),
  });
  const send = useMutation({
    mutationFn: () =>
      api<EmailResult>("/api/v1/hunt/applications/email", {
        method: "POST",
        body: {
          to: to.trim() || null,
          message: message.trim() || null,
          stage: stage || null,
        },
      }),
    onSuccess: (r) => {
      toast.success(
        `Sent to ${r.sent_to}: ${r.applications} application${r.applications === 1 ? "" : "s"} (${r.attachment})`,
      );
      setOpen(false);
      setMessage("");
    },
    onError: (e) => toast.error(errMsg(e)),
  });
  return (
    <>
      <div className="flex flex-wrap items-center gap-2">
        <Select
          aria-label="Which applications to export"
          value={stage}
          onChange={(e) => setStage(e.target.value)}
          className="w-auto"
        >
          {STAGES.map((s) => (
            <option key={s.value} value={s.value}>
              {s.label}
            </option>
          ))}
        </Select>
        <Button variant="secondary" disabled={save.isPending} onClick={() => save.mutate()}>
          <FileDown /> {save.isPending ? "Building…" : "Export PDF"}
        </Button>
        <Button variant="secondary" onClick={() => setOpen(true)}>
          <Mail /> Email PDF
        </Button>
      </div>
      <Modal open={open} onClose={() => setOpen(false)} title="Email your applications">
        <form
          className="space-y-4"
          onSubmit={(e) => {
            e.preventDefault();
            send.mutate();
          }}
        >
          <p className="text-sm text-muted-foreground">
            Sends the PDF as an attachment (
            {STAGES.find((s) => s.value === stage)?.label.toLowerCase()}). It is sent from the mail
            account set up in the backend .env.
          </p>
          <div className="space-y-1.5">
            <Label hint="one address">Send to</Label>
            <Input
              type="email"
              placeholder="Leave empty to use your notification address"
              value={to}
              onChange={(e) => setTo(e.target.value)}
              autoFocus
            />
          </div>
          <div className="space-y-1.5">
            <Label hint="optional">Message</Label>
            <textarea
              value={message}
              onChange={(e) => setMessage(e.target.value)}
              maxLength={2000}
              rows={3}
              className="w-full rounded-md border border-input bg-surface px-3 py-2 text-sm text-foreground placeholder:text-muted-foreground focus:outline-none focus:ring-2 focus:ring-ring/60"
              placeholder="A few words to put above the attachment"
            />
          </div>
          <div className="flex justify-end gap-2">
            <Button type="button" variant="ghost" onClick={() => setOpen(false)}>
              Cancel
            </Button>
            <Button type="submit" disabled={send.isPending}>
              <Send /> {send.isPending ? "Sending…" : "Send"}
            </Button>
          </div>
        </form>
      </Modal>
    </>
  );
}
