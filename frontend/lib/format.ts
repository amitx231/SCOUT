export const label = (value: string | null | undefined) =>
  value ? value.toLowerCase().replace(/[_-]/g, " ").replace(/^./, (letter) => letter.toUpperCase()) : "Not started";
export const initials = (name: string) => name.split(/\s+/).filter(Boolean).slice(0, 2).map((word) => word[0]).join("").toUpperCase();
export const date = (value: string | null | undefined) => value ? new Intl.DateTimeFormat("en", { month: "short", day: "numeric" }).format(new Date(value)) : "—";
export function duration(seconds: number | null | undefined) {
  return seconds == null ? "—" : `${Math.floor(seconds / 60)}m ${seconds % 60}s`;
}
export const dollars = (value: number | null | undefined) => value == null ? "—" : `$${Number(value).toFixed(2)}`;
export function statusTone(value: string | null | undefined) {
  const key = value?.toLowerCase();
  if (["active", "report_ready", "ready", "approved", "reviewed", "available"].includes(key ?? "")) return "green";
  if (["queued", "paused", "not_started", "draft", "awaiting review"].includes(key ?? "")) return "amber";
  if (["failed", "incomplete", "quota_exhausted", "submission_unknown", "busy", "no_answer"].includes(key ?? "")) return "red";
  return "neutral";
}
