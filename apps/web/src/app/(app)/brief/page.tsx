import type { Metadata } from "next";
import { PageHeader } from "@/components/app/Status";
import { WeeklyBrief } from "@/components/brief/WeeklyBrief";
import { snapshotBrief } from "@/lib/brief";

export const metadata: Metadata = { title: "Weekly brief" };

export default function BriefPage() {
  return (
    <>
      <PageHeader
        title="Weekly release brief"
        lead="Every package's latest decision, who must act and by when, and its latest safe release date for the next seven days. Each package links to a printable evidence packet: the verdict, its SHA-256 digest and every citation by document version."
      />
      <WeeklyBrief snapshot={snapshotBrief()} />
    </>
  );
}
