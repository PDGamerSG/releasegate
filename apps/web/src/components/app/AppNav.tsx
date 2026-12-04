"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { cn } from "@/lib/format";

export interface NavItem {
  href: string;
  label: string;
}

function isActive(pathname: string, href: string) {
  if (href === "/board") return pathname === "/board" || pathname.startsWith("/packages/");
  return pathname === href || pathname.startsWith(`${href}/`);
}

/** Section links for the top bar. On narrow screens the row scrolls sideways. */
export function AppNav({ items, className }: { items: NavItem[]; className?: string }) {
  const pathname = usePathname();

  return (
    <nav aria-label="Sections" className={cn("overflow-x-auto", className)}>
      <ul className="flex gap-1">
        {items.map((item) => {
          const active = isActive(pathname, item.href);
          return (
            <li key={item.href}>
              <Link
                href={item.href}
                aria-current={active ? "page" : undefined}
                className={cn(
                  "inline-flex h-8 items-center whitespace-nowrap rounded-full px-3 text-[14px] transition-colors",
                  active ? "bg-surface-2 font-medium text-text" : "text-text-2 hover:text-text",
                )}
              >
                {item.label}
              </Link>
            </li>
          );
        })}
      </ul>
    </nav>
  );
}
