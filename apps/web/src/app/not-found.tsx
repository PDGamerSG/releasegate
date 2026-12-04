import Link from "next/link";
import { Brand } from "@/components/ui/Brand";

export default function NotFound() {
  return (
    <main className="grid min-h-screen place-items-center bg-bg px-5 text-text">
      <div className="max-w-md">
        <Brand />
        <h1 className="type-display mt-10 text-[clamp(2.2rem,5vw,3.4rem)]">No such page.</h1>
        <p className="mt-4 text-[16px] leading-relaxed text-text-2">
          This address does not match a page or a package on the board. Project Alpha has six packages: SWGR-A, SWBD-1, XFMR-2, SWGR-B, GEN-1 and UPS-1.
        </p>
        <div className="mt-8 flex flex-wrap gap-3">
          <Link href="/board" className="inline-flex h-11 items-center rounded-full bg-text px-5 text-[14px] font-semibold text-bg">
            Open the release board
          </Link>
          <Link href="/" className="inline-flex h-11 items-center rounded-full border border-line px-5 text-[14px] font-medium text-text-2 hover:text-text">
            Back to the overview
          </Link>
        </div>
      </div>
    </main>
  );
}
