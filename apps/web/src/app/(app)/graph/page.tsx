import type { Metadata } from "next";
import { GraphExplorer } from "@/components/graph/GraphExplorer";
import { PageHeader } from "@/components/app/Status";
import { previewOverlay } from "@/lib/graph-overlay";

export const metadata: Metadata = { title: "Evidence graph" };

export default function GraphPage() {
  return (
    <>
      <PageHeader
        title="Evidence graph"
        lead={
          <>
            Every document of the six synthetic projects and what product code read from it: purchase order revisions and their supersession, the vendor on each
            order, and who emailed whom. The graph lives in Neo4j; select a node to see what a change to it would reach. Alpha packages carry their preview decisions.
          </>
        }
      />
      <GraphExplorer overlay={previewOverlay()} />
    </>
  );
}
