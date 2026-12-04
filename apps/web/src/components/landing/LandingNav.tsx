"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { Brand } from "@/components/ui/Brand";
import { cn } from "@/lib/format";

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
          "mx-auto flex h-14 max-w-[1400px] items-center justify-between rounded-full pl-3 pr-2 transition-[background-color,border-color,backdrop-filter] duration-500 ease-gate",
          scrolled ? "border border-white/10 bg-[#1c2024]/75 backdrop-blur-xl" : "border border-transparent",
        )}
      >
        <Brand tone="light" />
        <div className="flex items-center gap-1">
          <a
            href="https://github.com/PDGamerSG/releasegate"
            className="inline-grid h-10 w-10 place-items-center rounded-full text-paper/70 transition-colors hover:bg-white/[0.06] hover:text-paper"
            aria-label="Source on GitHub"
          >
            <svg width="18" height="18" viewBox="0 0 16 16" fill="currentColor" aria-hidden>
              <path d="M8 0C3.58 0 0 3.58 0 8c0 3.54 2.29 6.53 5.47 7.59.4.07.55-.17.55-.38 0-.19-.01-.82-.01-1.49-2.01.37-2.53-.49-2.69-.94-.09-.23-.48-.94-.82-1.13-.28-.15-.68-.52-.01-.53.63-.01 1.08.58 1.23.82.72 1.21 1.87.87 2.33.66.07-.52.28-.87.51-1.07-1.78-.2-3.64-.89-3.64-3.95 0-.87.31-1.59.82-2.15-.08-.2-.36-1.02.08-2.12 0 0 .67-.21 2.2.82.64-.18 1.32-.27 2-.27.68 0 1.36.09 2 .27 1.53-1.04 2.2-.82 2.2-.82.44 1.1.16 1.92.08 2.12.51.56.82 1.27.82 2.15 0 3.07-1.87 3.75-3.65 3.95.29.25.54.73.54 1.48 0 1.07-.01 1.93-.01 2.2 0 .21.15.46.55.38A8.013 8.013 0 0 0 16 8c0-4.42-3.58-8-8-8Z" />
            </svg>
          </a>
          <Link href="/board" className="inline-flex h-10 items-center rounded-full bg-paper px-4 text-[14px] font-semibold text-switchroom transition-colors hover:bg-white">
            Open the board
          </Link>
        </div>
      </nav>
    </header>
  );
}
