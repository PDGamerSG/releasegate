import type { Metadata } from "next";
import { PageHeader } from "@/components/app/Status";
import { LeadTimeRanges } from "@/components/leadtimes/LeadTimeRanges";
import { snapshotLeadTimes } from "@/lib/leadTimes";

export const metadata: Metadata = { title: "Lead-time ranges" };

export default function LeadTimesPage() {
  return (
    <>
      <PageHeader
        title="Lead-time ranges"
        lead="What suppliers quoted for each kind of equipment across the six synthetic projects. Every number is a value one cited quote prints: nothing is averaged or predicted. Quotes are pooled only when they count the same weeks from the same event, and fewer than five give a hand-off, not a number."
      />
      <LeadTimeRanges result={snapshotLeadTimes()} />
    </>
  );
}
