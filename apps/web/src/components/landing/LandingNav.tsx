"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { Brand } from "@/components/ui/Brand";
import { cn } from "@/lib/format";

const LINKS = [
  { href: "#board", label: "Board" },
  { href: "#proof", label: "Proof" },
  { href: "#window", label: "Release window" },
  { href: "#handoffs", label: "Hand-offs" },
  { href: "#amber", label: "For Amber" },
];

export function LandingNav() {
  const [scrolled, setScrolled] = useState(false);

  useEffect(() => {
    const onScroll = () => setScrolled(window.scrollY > 40);
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, []);

  return (
    <header className="fixed inset-x-0 top-0 z-50 px-3 pt-3 md:px-6">
      <nav
        aria-label="Main"
        className={cn(
          "mx-auto flex h-14 max-w-[1400px] items-center justify-between rounded-full pl-4 pr-2 transition-[background-color,border-color,backdrop-filter] duration-500 ease-gate",
          scrolled ? "border border-white/10 bg-[#1c2024]/75 backdrop-blur-xl" : "border border-transparent",
        )}
      >
        <Brand tone="light" />
        <ul className="hidden items-center gap-1 lg:flex">
          {LINKS.map((l) => (
            <li key={l.href}>
              <a href={l.href} className="rounded-full px-3.5 py-2 text-[14px] text-paper/70 transition-colors hover:bg-white/[0.06] hover:text-paper">
                {l.label}
              </a>
            </li>
          ))}
        </ul>
        <div className="flex items-center gap-2">
          <a
            href="https://github.com/PDGamerSG/releasegate"
            className="hidden h-10 items-center rounded-full px-4 text-[14px] text-paper/70 transition-colors hover:text-paper sm:inline-flex"
          >
            GitHub
          </a>
          <Link href="/board" className="inline-flex h-10 items-center rounded-full bg-paper px-4 text-[14px] font-semibold text-switchroom transition-colors hover:bg-white">
            Open the board
          </Link>
        </div>
      </nav>
    </header>
  );
}
