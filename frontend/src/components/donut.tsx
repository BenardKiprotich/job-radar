import { useMemo, useState } from "react";
import { Cell, Pie, PieChart, Sector } from "recharts";
import { cn } from "@/lib/utils";

export interface DonutDatum {
  name: string;
  value: number;
}

// An ordered ramp built from the theme's own colours, so it follows light and dark.
const RAMP = [
  "var(--primary)",
  "var(--info)",
  "var(--warning)",
  "var(--success)",
  "color-mix(in oklab, var(--primary) 55%, var(--card))",
  "color-mix(in oklab, var(--info) 55%, var(--card))",
  "var(--muted-foreground)",
];
const MAX_SLICES = RAMP.length - 1; // the last colour is for "Other"

/** Share of a total, as a ring with a legend. Hover a slice or a row and the centre reads that value. */
export function Donut({
  data,
  totalLabel = "total",
  className,
}: {
  data: DonutDatum[];
  totalLabel?: string;
  className?: string;
}) {
  const [active, setActive] = useState<number | null>(null);
  const slices = useMemo(() => {
    const sorted = data.filter((d) => d.value > 0).sort((a, b) => b.value - a.value);
    const head = sorted.slice(0, MAX_SLICES);
    const rest = sorted.slice(MAX_SLICES);
    const other = rest.reduce((n, d) => n + d.value, 0);
    return other > 0 ? [...head, { name: `Other (${rest.length})`, value: other }] : head;
  }, [data]);
  const total = slices.reduce((n, d) => n + d.value, 0);
  const color = (i: number) => (i < MAX_SLICES ? RAMP[i] : RAMP[RAMP.length - 1]);
  const current = active !== null ? slices[active] : null;

  if (total === 0) return null;
  return (
    <div className={cn("flex flex-col items-center gap-6 p-5 sm:flex-row", className)}>
      <div className="relative size-[160px] shrink-0">
        <PieChart
          width={160}
          height={160}
          className="[&_*]:outline-none"
          onMouseLeave={() => setActive(null)}
        >
          <Pie
            data={slices}
            dataKey="value"
            nameKey="name"
            innerRadius={48}
            outerRadius={68}
            paddingAngle={2}
            stroke="var(--card)"
            strokeWidth={2}
            isAnimationActive={false}
            {...(active !== null ? { activeIndex: active } : {})}
            activeShape={(p: unknown) => {
              const props = p as { outerRadius: number } & Record<string, unknown>;
              return <Sector {...(props as object)} outerRadius={props.outerRadius + 5} />;
            }}
            onMouseEnter={(_, i) => setActive(i)}
          >
            {slices.map((s, i) => (
              <Cell key={s.name} fill={color(i)} />
            ))}
          </Pie>
        </PieChart>
        <div
          className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center text-center"
          aria-live="polite"
        >
          <p className="text-2xl font-semibold tabular-nums">{current ? current.value : total}</p>
          <p className="max-w-[88px] truncate text-[11px] text-muted-foreground">
            {current ? current.name : totalLabel}
          </p>
        </div>
      </div>
      <ul className="flex w-full min-w-0 flex-1 flex-col gap-1">
        {slices.map((s, i) => (
          <li
            key={s.name}
            onMouseEnter={() => setActive(i)}
            onMouseLeave={() => setActive(null)}
            className={cn(
              "flex items-center gap-3 rounded-md px-2 py-1.5 text-sm transition-colors",
              active === i && "bg-muted",
            )}
          >
            <span
              className="size-2.5 shrink-0 rounded-sm"
              style={{ backgroundColor: color(i) }}
              aria-hidden
            />
            <span className="min-w-0 flex-1 truncate" title={s.name}>
              {s.name}
            </span>
            <span className="tabular-nums text-muted-foreground">{s.value}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}
