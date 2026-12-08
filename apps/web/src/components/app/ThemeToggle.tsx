"use client";

import { useSyncExternalStore } from "react";
import { cn } from "@/lib/format";

type Theme = "light" | "dark";

function subscribe(onChange: () => void) {
  const observer = new MutationObserver(onChange);
  observer.observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });
  return () => observer.disconnect();
}

const read = (): Theme => (document.documentElement.dataset.theme === "dark" ? "dark" : "light");

/** Switches between the light and dark themes, and remembers the choice. */
export function ThemeToggle({ className }: { className?: string }) {
  const theme = useSyncExternalStore(subscribe, read, () => "light" as Theme);
  const next: Theme = theme === "dark" ? "light" : "dark";

  return (
    <button
      type="button"
      onClick={() => {
        // Switch every color at once: hover and state transitions would otherwise fade
        // some surfaces a beat behind the rest.
        const root = document.documentElement;
        root.classList.add("theme-switching");
        root.dataset.theme = next;
        window.requestAnimationFrame(() => window.requestAnimationFrame(() => root.classList.remove("theme-switching")));
        try {
          localStorage.setItem("rg-theme-2", next);
        } catch {
          // Storage can be unavailable in private windows; the switch still applies.
        }
      }}
      className={cn(
        "inline-grid h-9 w-9 place-items-center rounded-full text-text-2 transition-colors hover:bg-surface-2 hover:text-text",
        className,
      )}
      aria-label={`Switch to ${next} theme`}
      title={`Switch to ${next} theme`}
    >
      <svg width="16" height="16" viewBox="0 0 14 14" aria-hidden>
        <circle cx="7" cy="7" r="6" fill="none" stroke="currentColor" strokeWidth="1.3" />
        <path d="M7 1a6 6 0 0 1 0 12z" fill="currentColor" />
      </svg>
    </button>
  );
}
