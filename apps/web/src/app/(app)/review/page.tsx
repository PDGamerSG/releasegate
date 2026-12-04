import type { Metadata } from "next";
import { PageHeader } from "@/components/app/Status";
import { ReviewQueue, type QueueItem } from "@/components/app/ReviewQueue";
import { alpha } from "@/preview/alpha";
import { citationsOf, evidenceHref } from "@/lib/evidence";

export const metadata: Metadata = { title: "Review queue" };

function itemFor(pkg: (typeof alpha.packages)[number]): QueueItem {
  const h = pkg.readiness.handoff!;
  const cited = citationsOf(pkg).filter((c) => c.evidence.doc_id);
  const pick = cited.find((c) => c.rule === h.rule && c.status !== "pass") ?? cited.find((c) => c.status !== "pass") ?? cited[0];
  const href = pick ? evidenceHref(pkg.tag, pick.evidence) : null;
  return { pkg, evidenceHref: href ?? `/packages/${pkg.tag.toLowerCase()}` };
}

export default function ReviewPage() {
  const items = alpha.packages
    .filter((p) => p.readiness.handoff)
    .map(itemFor)
    .sort((a, b) => (a.pkg.readiness.handoff!.due_date ?? "9999").localeCompare(b.pkg.readiness.handoff!.due_date ?? "9999"));

  return (
    <>
      <PageHeader
        title="Review queue"
        lead="Every hold and every open question names who must act, why, and the exact evidence that would settle it. Soonest first. To resolve one, add that evidence to the package and the gate checks it again."
      />
      <ReviewQueue items={items} asOf={alpha.as_of} />
    </>
  );
}
