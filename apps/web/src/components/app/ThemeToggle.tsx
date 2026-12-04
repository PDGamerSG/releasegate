"use client";

import { useSyncExternalStore } from "react";
import { cn } from "@/lib/format";

type Theme = "light" | "dark";

function subscribe(onChange: () => void) {
  const observer = new MutationObserver(onChange);
  observer.observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });
  return () => observer.disconnect();
}

const read = (): Theme => (document.documentElement.dataset.theme === "light" ? "light" : "dark");

/** Switches between drawing paper (light) and switch room (dark), and remembers the choice. */
export function ThemeToggle({ className }: { className?: string }) {
  const theme = useSyncExternalStore(subscribe, read, () => "dark" as Theme);
  const next: Theme = theme === "dark" ? "light" : "dark";

  return (
    <button
      type="button"
      onClick={() => {
        document.documentElement.dataset.theme = next;
        try {
          localStorage.setItem("rg-theme", next);
        } catch {
          // Storage can be unavailable in private windows; the switch still applies.
        }
      }}
      className={cn(
        "inline-flex h-9 items-center gap-2 rounded-full border border-line px-3 text-[13px] text-text-2 transition-colors hover:border-line-strong hover:text-text",
        className,
      )}
      aria-label={`Switch to ${next} theme`}
    >
      <svg width="14" height="14" viewBox="0 0 14 14" aria-hidden>
        <circle cx="7" cy="7" r="6" fill="none" stroke="currentColor" strokeWidth="1.3" />
        <path d="M7 1a6 6 0 0 1 0 12z" fill="currentColor" />
      </svg>
      {theme === "dark" ? "Paper" : "Switch room"}
    </button>
  );
}
