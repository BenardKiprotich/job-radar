import {
  Activity,
  Bot,
  Briefcase,
  Building2,
  KanbanSquare,
  LayoutDashboard,
  HeartPulse,
  Settings2,
  Target,
  TrendingUp,
  type LucideIcon,
} from "lucide-react";

export interface NavItem {
  to:
    | "/"
    | "/hunt"
    | "/tracker"
    | "/assistant"
    | "/jobs"
    | "/employers"
    | "/trends"
    | "/ingestion"
    | "/system"
    | "/settings";
  label: string;
  icon: LucideIcon;
  /** Which counter (if any) is shown beside it. */
  badge?: "hunt" | "tracker" | "ingestion" | "system";
  hint?: string;
}

export const NAV_GROUPS: { title: string; items: NavItem[] }[] = [
  {
    title: "Hunt",
    items: [
      { to: "/", label: "Overview", icon: LayoutDashboard },
      { to: "/hunt", label: "My hunt", icon: Target, badge: "hunt", hint: "new matches this week" },
      {
        to: "/tracker",
        label: "Tracker",
        icon: KanbanSquare,
        badge: "tracker",
        hint: "follow-ups, waiting applications and interviews",
      },
      { to: "/assistant", label: "Assistant", icon: Bot, hint: "ask your local AI" },
    ],
  },
  {
    title: "Browse",
    items: [
      { to: "/jobs", label: "Jobs", icon: Briefcase },
      { to: "/employers", label: "Employers", icon: Building2 },
      { to: "/trends", label: "Trends", icon: TrendingUp },
    ],
  },
  {
    title: "System",
    items: [
      {
        to: "/ingestion",
        label: "Ingestion",
        icon: Activity,
        badge: "ingestion",
        hint: "sources failing",
      },
      {
        to: "/system",
        label: "System health",
        icon: HeartPulse,
        badge: "system",
        hint: "checks need attention",
      },
      { to: "/settings", label: "Settings", icon: Settings2 },
    ],
  },
];

export const NAV: NavItem[] = NAV_GROUPS.flatMap((g) => g.items);
