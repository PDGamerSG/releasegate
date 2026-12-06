import type { Metadata } from "next";
import { PageHeader } from "@/components/app/Status";
import { TryPackage } from "@/components/try/TryPackage";

export const metadata: Metadata = { title: "Try your own package" };

export default function TryPage() {
  return (
    <>
      <PageHeader
        title="Try your own package"
        lead="Upload documents for one package and its project, or enter notes, emails and tables by hand. The engine reads and cites the evidence, runs rules R1 to R10 and returns the decision, who must act, the release window and the drafted requests. Nothing is stored and nothing is sent."
      />
      <TryPackage />
    </>
  );
}
