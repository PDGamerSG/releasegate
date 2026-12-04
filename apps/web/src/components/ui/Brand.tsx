import Link from "next/link";
import { cn } from "@/lib/format";

/** The ReleaseGate mark: a phenolic equipment tag with a gate cut through it. */
export function Brand({ href = "/", className, tone = "auto" }: { href?: string; className?: string; tone?: "auto" | "light" }) {
  return (
    <Link href={href} className={cn("group inline-flex items-center gap-2.5", className)} aria-label="ReleaseGate home">
      <span className="nameplate h-7 px-2 text-[13px]" aria-hidden>
        <svg width="16" height="14" viewBox="0 0 16 14" className="mr-1.5">
          <rect x="0.5" y="0.5" width="3" height="13" rx="0.5" fill="currentColor" />
          <rect x="12.5" y="0.5" width="3" height="13" rx="0.5" fill="currentColor" />
          <rect x="3.5" y="5.5" width="9" height="3" rx="0.5" fill="#3fcf8e" className="transition-transform duration-500 ease-gate group-hover:translate-x-[2px]" />
        </svg>
        RG
      </span>
      <span className={cn("type-title text-[17px] font-semibold", tone === "light" ? "text-paper" : "text-text")}>ReleaseGate</span>
    </Link>
  );
}
