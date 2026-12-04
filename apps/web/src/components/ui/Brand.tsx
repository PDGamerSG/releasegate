import Link from "next/link";
import { cn } from "@/lib/format";

/**
 * The ReleaseGate mark: a barrier gate with its striped arm raised and a green pilot
 * lamp lit in the housing. `src/app/icon.svg` is the same drawing.
 */
export function LogoMark({ size = 28, className }: { size?: number; className?: string }) {
  return (
    <svg width={size} height={size} viewBox="0 0 32 32" className={className} aria-hidden>
      <rect width="32" height="32" rx="8" fill="#15181b" />
      <rect x="0.5" y="0.5" width="31" height="31" rx="7.5" fill="none" stroke="#fff" strokeOpacity="0.14" />
      <g transform="rotate(-38 10 17.5)">
        <rect x="8.5" y="15.8" width="18.5" height="3.4" rx="1.7" fill="#eef0ee" />
        <rect x="15.2" y="15.8" width="2.6" height="3.4" fill="#f0524f" />
        <rect x="20.4" y="15.8" width="2.6" height="3.4" fill="#f0524f" />
      </g>
      <rect x="6" y="17" width="8" height="9.5" rx="2" fill="#eef0ee" />
      <circle cx="10" cy="21.75" r="2" fill="#3fcf8e" />
    </svg>
  );
}

export function Brand({
  href = "/",
  className,
  tone = "auto",
  size = "md",
}: {
  href?: string;
  className?: string;
  tone?: "auto" | "light";
  size?: "sm" | "md";
}) {
  return (
    <Link href={href} className={cn("inline-flex items-center", size === "sm" ? "gap-2" : "gap-2.5", className)} aria-label="ReleaseGate home">
      <LogoMark size={size === "sm" ? 24 : 28} />
      <span className={cn("font-semibold tracking-[-0.03em]", size === "sm" ? "text-[15px]" : "text-[17px]", tone === "light" ? "text-paper" : "text-text")}>
        ReleaseGate
      </span>
    </Link>
  );
}
