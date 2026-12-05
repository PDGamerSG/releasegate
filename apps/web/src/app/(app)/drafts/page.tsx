import type { Metadata } from "next";
import { PageHeader } from "@/components/app/Status";
import { DraftDesk, type DeskPackage } from "@/components/drafts/DraftDesk";
import { snapshotDrafts } from "@/lib/drafts";
import { byPriority } from "@/preview/alpha";

export const metadata: Metadata = { title: "Drafts" };

export default function DraftsPage() {
  const packages: DeskPackage[] = byPriority().map((pkg) => ({
    tag: pkg.tag,
    decision: pkg.readiness.status,
    envelopes: [pkg.readiness, pkg.window],
  }));
  const order = new Map(packages.map((p, i) => [p.tag, i]));
  const initial = snapshotDrafts().sort((a, b) => (order.get(a.package_id) ?? 99) - (order.get(b.package_id) ?? 99));

  return (
    <>
      <PageHeader
        title="Drafts"
        lead="Release letters, resubmittal requests, approval requests and RFIs, written by draft_actions from each package's findings. Every point cites its source. Nothing here is ever sent: review the text, approve it, then send it yourself."
      />
      <DraftDesk packages={packages} initial={initial} />
    </>
  );
}
