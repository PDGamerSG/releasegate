import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { Suspense } from "react";
import { PackageWorkspace, PackageWorkspaceFromUrl } from "@/components/app/PackageWorkspace";
import { ConfigDiff, EnvelopeBlock, HandoffPanel, PackageHeader, Timeline, WindowPanel } from "@/components/app/PackageSections";
import { alpha, getPackage } from "@/preview/alpha";
import { defaultLocation } from "@/lib/evidence";

export function generateStaticParams() {
  return alpha.packages.map((p) => ({ tag: p.tag.toLowerCase() }));
}

export async function generateMetadata({ params }: PageProps<"/packages/[tag]">): Promise<Metadata> {
  const { tag } = await params;
  const pkg = getPackage(tag);
  return pkg ? { title: `${pkg.tag}, ${pkg.description}` } : {};
}

export default function PackagePage({ params }: PageProps<"/packages/[tag]">) {
  // Every tag is prerendered; the boundary keeps the shared navigation shell free of URL data.
  return (
    <Suspense fallback={<PackageSkeleton />}>
      <PackageContent params={params} />
    </Suspense>
  );
}

function PackageSkeleton() {
  return (
    <div aria-busy="true" aria-label="Loading package" className="animate-pulse space-y-6">
      <div className="h-4 w-40 rounded bg-surface-2" />
      <div className="h-11 w-28 rounded bg-surface-2" />
      <div className="h-24 max-w-2xl rounded bg-surface-2" />
      <div className="grid gap-6 lg:grid-cols-2">
        <div className="h-96 rounded-xl bg-surface-2" />
        <div className="h-96 rounded-xl bg-surface-2" />
      </div>
    </div>
  );
}

async function PackageContent({ params }: { params: PageProps<"/packages/[tag]">["params"] }) {
  const { tag } = await params;
  const pkg = getPackage(tag);
  if (!pkg) notFound();
  const fallback = defaultLocation(pkg);

  return (
    <>
      <PackageHeader pkg={pkg} />
      <HandoffPanel pkg={pkg} asOf={alpha.as_of} />
      <div className="mb-14">
        <Suspense fallback={<PackageWorkspace pkg={pkg} selection={fallback} />}>
          <PackageWorkspaceFromUrl pkg={pkg} fallback={fallback} />
        </Suspense>
      </div>
      <WindowPanel pkg={pkg} asOf={alpha.as_of} />
      <ConfigDiff pkg={pkg} />
      <Timeline pkg={pkg} />
      <EnvelopeBlock pkg={pkg} />
    </>
  );
}
