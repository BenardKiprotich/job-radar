import { formatDistanceToNowStrict, format } from "date-fns";

export const ago = (iso?: string | null) =>
  iso ? formatDistanceToNowStrict(new Date(iso), { addSuffix: true }) : "—";
export const fmt = (iso?: string | null, f = "MMM d, yyyy HH:mm") =>
  iso ? format(new Date(iso), f) : "—";
export const num = (n?: number | null) => (n == null ? "—" : n.toLocaleString());
export const duration = (a: string, b?: string | null) => {
  if (!b) return "running";
  const s = Math.round((new Date(b).getTime() - new Date(a).getTime()) / 1000);
  return s < 60 ? `${s}s` : `${Math.floor(s / 60)}m ${s % 60}s`;
};
export const isoDaysAgo = (d: number) =>
  new Date(Date.now() - d * 864e5).toISOString().slice(0, 19) + "Z";

/** Calendar day of a UTC-midnight date such as `expires_at`, without local-timezone drift. */
export const fmtDay = (iso?: string | null, f = "MMM d, yyyy") => {
  if (!iso) return "—";
  const [y, m, d] = iso.slice(0, 10).split("-").map(Number);
  return format(new Date(y!, m! - 1, d), f);
};

/** Whole days from today until the (date-precision) deadline; negative once past. */
export const daysUntil = (iso?: string | null) => {
  if (!iso) return null;
  const [y, m, d] = iso.slice(0, 10).split("-").map(Number);
  const target = new Date(y!, m! - 1, d).getTime();
  const today = new Date();
  const start = new Date(today.getFullYear(), today.getMonth(), today.getDate()).getTime();
  return Math.round((target - start) / 864e5);
};
