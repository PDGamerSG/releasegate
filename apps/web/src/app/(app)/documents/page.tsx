import type { Metadata } from "next";
import { EvidenceRegister } from "@/components/app/EvidenceRegister";
import { PageHeader } from "@/components/app/Status";
import { buildEvidenceRegister } from "@/lib/evidence-register";
import { alpha } from "@/preview/alpha";
import { documents } from "@/preview/documents";

export const metadata: Metadata = { title: "Evidence register" };

export default function DocumentsPage() {
  const entries = buildEvidenceRegister(alpha.packages, documents);
  return (
    <>
      <PageHeader
        title="Evidence register"
        lead="Find a document by filename, package, rule or quoted text. Open a citation to see the source in its package’s proof trace."
      />
      <EvidenceRegister entries={entries} />
    </>
  );
}
