import type { PackageView } from "@/lib/releasegate/view";

/** One line saying what holds a package back, for boards and queues. */
export function blockerFor(p: PackageView): string {
  const failing = p.readiness.findings?.find((f) => f.status === "fail") ?? p.readiness.findings?.find((f) => f.status === "unresolved");
  if (p.readiness.status === "ready_partial") return "Sections 3–5 wait for Rev B review";
  if (failing) return p.readiness.handoff?.reason ?? failing.detail;
  if ((p.window.result.slack_days ?? 0) < 0) return "Conservative window already closed";
  return "Nothing blocks release";
}
