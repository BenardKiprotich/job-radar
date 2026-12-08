import type { JobSkill } from "@/lib/hunt";
import { cn } from "@/lib/utils";

const MAX_COMPACT = 5;

function Chip({ name, tone }: { name: string; tone: "yours" | "gap" | "nice" }) {
  return (
    <span
      className={cn(
        "rounded border px-1.5 py-0.5 font-mono text-[11px]",
        tone === "yours" && "border-primary/40 bg-primary/10 text-primary",
        tone === "gap" && "border-warning/50 bg-warning/10 text-warning",
        tone === "nice" && "border-border bg-surface text-muted-foreground",
      )}
    >
      {name}
    </span>
  );
}

/** Which of the posting's skills are on your list, which it also requires, and the nice-to-haves. */
export function SkillFit({ skills, compact = false }: { skills: JobSkill[]; compact?: boolean }) {
  const yours = skills.filter((s) => s.yours);
  const gap = skills.filter((s) => !s.yours && s.level === "required");
  const nice = skills.filter((s) => !s.yours && s.level === "advantage");
  if (gap.length === 0 && (compact || (yours.length === 0 && nice.length === 0))) return null;

  if (compact) {
    return (
      <p className="mt-2 flex flex-wrap items-center gap-1.5 text-xs text-muted-foreground">
        <span>Also asks for:</span>
        {gap.slice(0, MAX_COMPACT).map((s) => (
          <Chip key={s.name} name={s.name} tone="gap" />
        ))}
        {gap.length > MAX_COMPACT && <span>+{gap.length - MAX_COMPACT} more</span>}
      </p>
    );
  }
  const rows: [string, JobSkill[], "yours" | "gap" | "nice"][] = [
    ["On your list", yours, "yours"],
    ["Also required", gap, "gap"],
    ["Nice to have", nice, "nice"],
  ];
  return (
    <dl className="grid gap-3 text-sm">
      {rows
        .filter(([, list]) => list.length > 0)
        .map(([label, list, tone]) => (
          <div key={label}>
            <dt className="mb-1.5 text-xs uppercase tracking-wider text-muted-foreground">
              {label}
            </dt>
            <dd className="flex flex-wrap gap-1.5">
              {list.map((s) => (
                <Chip key={s.name} name={s.name} tone={tone} />
              ))}
            </dd>
          </div>
        ))}
    </dl>
  );
}
