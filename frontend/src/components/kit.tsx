import { cva, type VariantProps } from "class-variance-authority";
import { AlertTriangle, ChevronLeft, ChevronRight, Inbox, X } from "lucide-react";
import {
  forwardRef,
  useEffect,
  type ReactNode,
  type ButtonHTMLAttributes,
  type InputHTMLAttributes,
  type SelectHTMLAttributes,
} from "react";
import { cn } from "@/lib/utils";
import { ApiError } from "@/lib/api";

export const buttonVariants = cva(
  "inline-flex items-center justify-center gap-2 whitespace-nowrap rounded-lg text-sm font-medium transition-colors duration-150 ease-in-out focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring/50 disabled:pointer-events-none disabled:opacity-50 [&_svg]:size-4",
  {
    variants: {
      variant: {
        primary: "bg-primary text-primary-foreground shadow-sm hover:brightness-110",
        secondary:
          "border border-border bg-secondary text-secondary-foreground shadow-sm hover:bg-accent",
        ghost: "text-muted-foreground hover:text-foreground hover:bg-secondary",
        destructive: "bg-destructive text-destructive-foreground hover:brightness-110",
      },
      size: { sm: "h-8 px-3", md: "h-9 px-4", icon: "h-8 w-8" },
    },
    defaultVariants: { variant: "secondary", size: "md" },
  },
);

export const Button = forwardRef<
  HTMLButtonElement,
  ButtonHTMLAttributes<HTMLButtonElement> & VariantProps<typeof buttonVariants>
>(({ className, variant, size, ...p }, ref) => (
  <button ref={ref} className={cn(buttonVariants({ variant, size }), className)} {...p} />
));

const field =
  "h-9 w-full rounded-md border border-input bg-surface px-3 text-sm text-foreground placeholder:text-muted-foreground focus:outline-none focus:ring-2 focus:ring-ring/60";
export const Input = forwardRef<HTMLInputElement, InputHTMLAttributes<HTMLInputElement>>(
  ({ className, ...p }, ref) => <input ref={ref} className={cn(field, className)} {...p} />,
);
export const Select = forwardRef<HTMLSelectElement, SelectHTMLAttributes<HTMLSelectElement>>(
  ({ className, ...p }, ref) => (
    <select ref={ref} className={cn(field, "pr-8", className)} {...p} />
  ),
);

export function Label({ children, hint }: { children: ReactNode; hint?: string }) {
  return (
    <span className="eyebrow mb-1.5 flex items-baseline justify-between">
      {children}
      {hint && <span className="normal-case tracking-normal opacity-70">{hint}</span>}
    </span>
  );
}

export function Card({ className, children }: { className?: string; children: ReactNode }) {
  return (
    <div className={cn("rounded-xl border border-border bg-card shadow-sm", className)}>
      {children}
    </div>
  );
}
export function CardHeader({
  title,
  action,
  sub,
}: {
  title: ReactNode;
  sub?: ReactNode;
  action?: ReactNode;
}) {
  return (
    <div className="flex items-center justify-between gap-4 border-b border-border px-6 py-4">
      <div className="min-w-0">
        <h3 className="truncate text-[15px] font-semibold">{title}</h3>
        {sub && <p className="text-[12px] text-muted-foreground">{sub}</p>}
      </div>
      {action}
    </div>
  );
}

const badgeV = cva(
  "inline-flex items-center gap-1.5 rounded-full px-2 py-0.5 font-mono text-[11px] uppercase tracking-wide ring-1 ring-inset",
  {
    variants: {
      tone: {
        neutral: "bg-secondary text-muted-foreground ring-border",
        success: "bg-success-tint text-success ring-success/25",
        warning: "bg-warning-tint text-warning ring-warning/25",
        danger: "bg-danger-tint text-destructive ring-destructive/25",
        info: "bg-info-tint text-info ring-info/25",
        primary: "bg-primary-tint text-primary ring-primary/25",
      },
    },
    defaultVariants: { tone: "neutral" },
  },
);
const dotV: Record<string, string> = {
  neutral: "bg-muted-foreground",
  success: "bg-success",
  warning: "bg-warning",
  danger: "bg-destructive",
  info: "bg-info",
  primary: "bg-primary",
};
/** A pill; with `dot` it carries a status dot, so the state is not told by colour alone. */
export function Badge({
  tone,
  dot,
  children,
}: VariantProps<typeof badgeV> & { dot?: boolean; children: ReactNode }) {
  return (
    <span className={badgeV({ tone })}>
      {dot && <span className={cn("size-1.5 rounded-full", dotV[tone ?? "neutral"])} />}
      {children}
    </span>
  );
}
export function statusTone(s: string): "success" | "warning" | "danger" | "primary" | "neutral" {
  if (s === "success" || s === "open") return "success";
  if (s === "partial" || s === "running" || s === "pending") return "warning";
  if (s === "failed" || s === "error") return "danger";
  return "neutral";
}

export function Skeleton({ className }: { className?: string }) {
  return <div className={cn("animate-pulse rounded-md bg-muted", className)} />;
}

export function PageHeader({
  title,
  sub,
  action,
}: {
  title: string;
  sub?: string;
  action?: ReactNode;
}) {
  return (
    <div className="mb-8 flex flex-wrap items-end justify-between gap-4">
      <div>
        <h1 className="text-xl font-semibold tracking-tight sm:text-2xl md:text-3xl">{title}</h1>
        {sub && <p className="mt-1 text-[13px] text-muted-foreground sm:text-sm">{sub}</p>}
      </div>
      {action}
    </div>
  );
}

export function Empty({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="flex flex-col items-center justify-center px-6 py-14 text-center">
      <span className="grid size-11 place-items-center rounded-full bg-muted text-muted-foreground">
        <Inbox className="size-5" strokeWidth={1.75} />
      </span>
      <p className="mt-3 text-base font-semibold">{title}</p>
      {children && <div className="mt-1 text-sm text-muted-foreground">{children}</div>}
    </div>
  );
}

export function ErrorBox({ error, onRetry }: { error: unknown; onRetry?: () => void }) {
  const e = error instanceof ApiError ? error : null;
  return (
    <div
      role="alert"
      className="m-4 flex items-start gap-3 rounded-xl border border-destructive/25 bg-danger-tint p-4 text-sm"
    >
      <AlertTriangle className="mt-0.5 size-[18px] shrink-0 text-destructive" strokeWidth={1.75} />
      <div className="flex-1">
        <p className="font-medium text-destructive">{e?.code ?? "Error"}</p>
        <p className="text-foreground/90">{(error as Error)?.message}</p>
        {e?.details?.map((d) => (
          <p key={d.loc} className="font-mono text-xs text-muted-foreground">
            {d.loc}: {d.message}
          </p>
        ))}
        {e?.requestId && (
          <p className="mt-1 font-mono text-[11px] text-muted-foreground">request {e.requestId}</p>
        )}
      </div>
      {onRetry && (
        <Button size="sm" onClick={onRetry}>
          Retry
        </Button>
      )}
    </div>
  );
}

export function Pager({
  total,
  limit,
  offset,
  onChange,
}: {
  total: number;
  limit: number;
  offset: number;
  onChange: (o: number) => void;
}) {
  const from = total === 0 ? 0 : offset + 1;
  const to = Math.min(offset + limit, total);
  const pages = Math.max(1, Math.ceil(total / limit));
  const page = Math.floor(offset / limit) + 1;
  return (
    <div className="flex flex-wrap items-center justify-between gap-3 border-t border-border px-6 py-3.5 text-[12px] text-muted-foreground">
      <span className="tabular-nums">
        {from}–{to} of {total.toLocaleString()}
      </span>
      <div className="flex items-center gap-2">
        <span className="tabular-nums">
          Page {page} of {pages}
        </span>
        <Button
          size="sm"
          aria-label="Previous page"
          disabled={offset === 0}
          onClick={() => onChange(Math.max(0, offset - limit))}
        >
          <ChevronLeft />
          <span className="max-sm:sr-only">Previous</span>
        </Button>
        <Button
          size="sm"
          aria-label="Next page"
          disabled={to >= total}
          onClick={() => onChange(offset + limit)}
        >
          <span className="max-sm:sr-only">Next</span>
          <ChevronRight />
        </Button>
      </div>
    </div>
  );
}

export function Modal({
  open,
  onClose,
  title,
  children,
}: {
  open: boolean;
  onClose: () => void;
  title: string;
  children: ReactNode;
}) {
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onClose]);
  if (!open) return null;
  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4 animate-in fade-in"
      onMouseDown={onClose}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-label={title}
        className="relative max-h-[calc(100vh-2rem)] w-full max-w-lg overflow-y-auto rounded-xl border border-border bg-popover shadow-lg animate-in zoom-in-95"
        onMouseDown={(e) => e.stopPropagation()}
      >
        <button
          type="button"
          aria-label="Close"
          onClick={onClose}
          className="absolute right-4 top-4 rounded-md p-1 text-muted-foreground opacity-70 transition-opacity hover:opacity-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring/50"
        >
          <X className="size-4" />
        </button>
        <div className="border-b border-border px-5 py-4 pr-12">
          <h2 className="text-lg font-semibold leading-none tracking-tight">{title}</h2>
        </div>
        <div className="p-5">{children}</div>
      </div>
    </div>
  );
}

/** "Kenya" (primary) vs "Outside Kenya" (secondary): shown wherever a job is listed. */
export function RegionBadge({ isKenya }: { isKenya: boolean }) {
  return isKenya ? (
    <Badge tone="primary">Kenya</Badge>
  ) : (
    <Badge tone="neutral">Outside Kenya</Badge>
  );
}

export function Segmented<T extends string>({
  value,
  options,
  onChange,
  label,
}: {
  value: T;
  options: { value: T; label: string }[];
  onChange: (v: T) => void;
  label: string;
}) {
  return (
    <div
      role="group"
      aria-label={label}
      className="inline-flex rounded-lg border border-border bg-surface p-0.5"
    >
      {options.map((o) => (
        <button
          key={o.value}
          type="button"
          aria-pressed={o.value === value}
          onClick={() => onChange(o.value)}
          className={cn(
            "whitespace-nowrap rounded-md px-3 py-1.5 text-sm font-medium transition-colors",
            o.value === value
              ? "bg-primary text-primary-foreground shadow-sm"
              : "text-muted-foreground hover:text-foreground",
          )}
        >
          {o.label}
        </button>
      ))}
    </div>
  );
}

/** Flags a posting whose employer publishes no closing date: apply promptly or verify on their site. */
export function NoDeadlineBadge({
  className,
  compact,
}: {
  className?: string;
  /** Icon only: for lists where nearly every row lacks a closing date. */
  compact?: boolean;
}) {
  if (compact)
    return (
      <span
        role="img"
        aria-label="No closing date published"
        title="No closing date published: we can't tell when this ends. Verify on the employer's site."
        className={cn("inline-flex text-warning", className)}
      >
        <AlertTriangle className="size-4" />
      </span>
    );
  return (
    <span
      title="This posting has no published closing date, so we can't tell when it ends. Verify on the employer's site."
      className={cn(
        "inline-flex items-center gap-1 rounded-full border border-warning/50 bg-warning/15 px-2 py-0.5 font-mono text-[11px] uppercase tracking-wide text-warning",
        className,
      )}
    >
      <AlertTriangle className="size-3" />
      no closing date
    </span>
  );
}

/** Table header cell style: the eyebrow label. */
export const TH = "px-4 py-3 text-left align-middle eyebrow first:pl-6";

/** A table row that follows the house style: zebra stripe, hover tint. */
export const TR =
  "border-b border-border transition-colors last:border-0 even:bg-muted/40 hover:bg-muted/60 [&>td]:py-3";

const statBar = {
  primary: "border-l-primary",
  success: "border-l-success",
  warning: "border-l-warning",
  danger: "border-l-destructive",
  info: "border-l-info",
  neutral: "border-l-border",
} as const;

/** A headline number with a coloured left bar. The value only turns colour when it is a warning. */
export function StatCard({
  label,
  value,
  hint,
  tone = "neutral",
  loading,
}: {
  label: string;
  value: ReactNode;
  hint?: ReactNode;
  tone?: keyof typeof statBar;
  loading?: boolean;
}) {
  return (
    <div
      className={cn(
        "rounded-lg border border-l-4 border-border bg-card px-5 py-4 shadow-sm",
        statBar[tone],
      )}
    >
      <p className="eyebrow">{label}</p>
      {loading ? (
        <Skeleton className="mt-3 h-8 w-20" />
      ) : (
        <p
          className={cn(
            "mt-2 text-3xl font-semibold leading-none tabular-nums",
            tone === "warning" && "text-warning",
            tone === "danger" && "text-destructive",
          )}
        >
          {value}
        </p>
      )}
      {hint && <p className="mt-2 text-[12px] leading-snug text-muted-foreground">{hint}</p>}
    </div>
  );
}
