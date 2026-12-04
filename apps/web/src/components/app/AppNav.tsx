"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { cn } from "@/lib/format";

export interface NavItem {
  href: string;
  label: string;
  count?: number;
  /** Pilot-lamp color for the count, when it needs attention. */
  lamp?: string;
}

function isActive(pathname: string, href: string) {
  if (href === "/board") return pathname === "/board" || pathname.startsWith("/packages/");
  return pathname === href || pathname.startsWith(`${href}/`);
}

/** Section links: a rail on wide screens, a scrolling strip on narrow ones. */
export function AppNav({ items, variant }: { items: NavItem[]; variant: "rail" | "strip" }) {
  const pathname = usePathname();

  if (variant === "strip") {
    return (
      <nav aria-label="Sections" className="-mx-4 overflow-x-auto px-4">
        <ul className="flex gap-1">
          {items.map((item) => {
            const active = isActive(pathname, item.href);
            return (
              <li key={item.href}>
                <Link
                  href={item.href}
                  aria-current={active ? "page" : undefined}
                  className={cn(
                    "inline-flex h-9 items-center gap-2 whitespace-nowrap rounded-full px-3.5 text-[14px] transition-colors",
                    active ? "bg-text text-bg" : "text-text-2 hover:bg-surface-2 hover:text-text",
                  )}
                >
                  {item.label}
                  {item.count !== undefined && <span className="tabular text-[12px] opacity-70">{item.count}</span>}
                </Link>
              </li>
            );
          })}
        </ul>
      </nav>
    );
  }

  return (
    <nav aria-label="Sections">
      <ul className="space-y-0.5">
        {items.map((item) => {
          const active = isActive(pathname, item.href);
          return (
            <li key={item.href}>
              <Link
                href={item.href}
                aria-current={active ? "page" : undefined}
                className={cn(
                  "group relative flex h-10 items-center justify-between rounded-md pl-4 pr-3 text-[15px] transition-colors",
                  active ? "bg-surface-2 font-medium text-text" : "text-text-2 hover:bg-surface-2/60 hover:text-text",
                )}
              >
                <span
                  aria-hidden
                  className={cn(
                    "absolute left-0 top-1/2 h-5 w-[3px] -translate-y-1/2 rounded-r-full bg-accent transition-opacity",
                    active ? "opacity-100" : "opacity-0",
                  )}
                />
                {item.label}
                {item.count !== undefined && (
                  <span className="inline-flex items-center gap-1.5 text-[12px] tabular text-text-3">
                    {item.lamp && <span className="lamp lamp-sm" style={{ "--lamp": item.lamp } as React.CSSProperties} aria-hidden />}
                    {item.count}
                  </span>
                )}
              </Link>
            </li>
          );
        })}
      </ul>
    </nav>
  );
}
