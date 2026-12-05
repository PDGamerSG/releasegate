import type { Metadata } from "next";
import { PageHeader } from "@/components/app/Status";
import { VendorScorecardView } from "@/components/vendors/VendorScorecardView";

export const metadata: Metadata = { title: "Vendor scorecard" };

export default function VendorsPage() {
  return (
    <>
      <PageHeader
        title="Vendor scorecard"
        lead="Delivery-risk signals for every vendor across the six synthetic projects: purchase orders reissued, held, cancelled or unsigned, and the review comments and submittals on its packages. Each count lists the documents it rests on. There is no score and no prediction."
      />
      <VendorScorecardView />
    </>
  );
}
