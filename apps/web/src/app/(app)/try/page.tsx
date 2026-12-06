import type { Metadata } from "next";
import { PageHeader } from "@/components/app/Status";
import { TryPackage } from "@/components/try/TryPackage";

export const metadata: Metadata = { title: "Try your own package" };

export default function TryPage() {
  return (
    <>
      <PageHeader
        title="Try your own package"
        lead="Upload one package's documents (purchase orders, submittals, review stamps, transmittals, emails) and its project's documents (contract, authority matrix, schedule). The engine reads and cites every file, runs rules R1 to R10 and returns the decision, the pages that prove it, who must act, the release window and the drafted requests. Nothing is stored and nothing is sent."
      />
      <TryPackage />
    </>
  );
}
