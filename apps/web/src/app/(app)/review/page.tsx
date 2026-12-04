import type { Metadata } from "next";
import { PageHeader } from "@/components/app/Status";
import { ReviewQueue } from "@/components/app/ReviewQueue";
import type { QueueItem } from "@/lib/review";
import { alpha } from "@/preview/alpha";
import { citationsOf, evidenceHref } from "@/lib/evidence";

export const metadata: Metadata = { title: "Review queue" };

function itemFor(pkg: (typeof alpha.packages)[number]): QueueItem[] {
  const h = pkg.readiness.handoff;
  if (!h) return [];
  const cited = citationsOf(pkg).filter((c) => c.evidence.doc_id);
  const relevant = h.rule
    ? cited.filter((c) => c.rule === h.rule)
    : cited.filter((c) => c.tool === "window");
  const pick = relevant.find((c) => c.status !== "pass") ?? relevant[0];
  const href = pick ? evidenceHref(pkg.tag, pick.evidence) : null;
  return [{
    tag: pkg.tag,
    decision: pkg.readiness.status,
    handoff: h,
    releasedScope: pkg.released_scope,
    evidenceHref: href ?? `/packages/${pkg.tag.toLowerCase()}`,
  }];
}

export default function ReviewPage() {
  const items = alpha.packages
    .flatMap(itemFor)
    .sort((a, b) => (a.handoff.due_date ?? "9999").localeCompare(b.handoff.due_date ?? "9999"));

  return (
    <>
      <PageHeader
        title="Review queue"
        lead="See who needs to act, when each follow-up is due, and what evidence would settle it. Filter the queue to download a review brief for your meeting."
      />
      <ReviewQueue items={items} asOf={alpha.as_of} />
    </>
  );
}
