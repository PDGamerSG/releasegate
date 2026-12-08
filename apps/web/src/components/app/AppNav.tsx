"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { cn } from "@/lib/format";

export type NavIcon = "try" | "board" | "review" | "drafts" | "priority" | "calendar" | "brief" | "analytics" | "graph" | "vendors" | "leadtimes" | "documents" | "policy";

export interface NavItem {
  href: string;
  label: string;
  icon: NavIcon;
}

function isActive(pathname: string, href: string) {
  if (href === "/board") return pathname === "/board" || pathname.startsWith("/packages/");
  return pathname === href || pathname.startsWith(`${href}/`);
}

/** Section icons, drawn on one 16 px grid with a 1.5 px stroke. */
function Icon({ name }: { name: NavIcon }) {
  return (
    <svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
      {name === "try" && (
        <>
          <path d="M8 10.75V2.25M4.75 5.5 8 2.25l3.25 3.25" />
          <path d="M2.25 9.75v2.5a1.5 1.5 0 0 0 1.5 1.5h8.5a1.5 1.5 0 0 0 1.5-1.5v-2.5" />
        </>
      )}
      {name === "board" && (
        <>
          <rect x="1.75" y="2.25" width="12.5" height="11.5" rx="2" />
          <path d="M1.75 6.25h12.5M1.75 10h12.5M5.5 2.25v11.5" />
        </>
      )}
      {name === "review" && (
        <>
          <path d="M1.75 9.25h3.5l1 1.75h3.5l1-1.75h3.5" />
          <path d="M3.4 3.25h9.2l1.65 6v4.5H1.75v-4.5z" />
        </>
      )}
      {name === "drafts" && (
        <>
          <rect x="1.75" y="3.25" width="12.5" height="9.5" rx="1.5" />
          <path d="m2.25 4 5.75 4.5L13.75 4" />
        </>
      )}
      {name === "priority" && <path d="M3 13.5v-4M8 13.5V6M13 13.5V2.5" />}
      {name === "calendar" && (
        <>
          <rect x="1.75" y="2.75" width="12.5" height="11" rx="1.5" />
          <path d="M1.75 6.25h12.5M5 1.5v2.5M11 1.5v2.5M4.75 9h1.5M7.25 9h1.5M9.75 9h1.5M4.75 11.5h1.5" />
        </>
      )}
      {name === "brief" && (
        <>
          <rect x="2.25" y="1.75" width="11.5" height="12.5" rx="1.5" />
          <path d="M5 5.25h6M5 8h6M5 10.75h3.5" />
        </>
      )}
      {name === "analytics" && (
        <>
          <path d="M1.75 13.75h12.5" />
          <path d="m2.75 10 3.5-3.75 3 2.5 4.25-5" />
          <circle cx="13.5" cy="3.75" r="0.9" fill="currentColor" stroke="none" />
        </>
      )}
      {name === "graph" && (
        <>
          <circle cx="3.5" cy="4" r="1.75" />
          <circle cx="12.5" cy="3.5" r="1.75" />
          <circle cx="8" cy="12" r="1.75" />
          <path d="M5.2 4.1 10.75 3.6M4.4 5.6l2.75 4.8M11.7 5.1 8.9 10.4" />
        </>
      )}
      {name === "vendors" && (
        <>
          <path d="M1.75 13.75V6.5l3.5-2.25V6.5l3.5-2.25V6.5l3.5-2.25v9.5z" />
          <path d="M1.75 13.75h12.5M5 10.5h1.5M9.5 10.5H11" />
        </>
      )}
      {name === "leadtimes" && (
        <>
          <path d="M1.75 8h12.5M1.75 5.75v4.5M14.25 5.75v4.5" />
          <path d="M5.5 8h4" strokeWidth="3.5" strokeLinecap="butt" />
          <path d="M11.75 5v6" />
        </>
      )}
      {name === "documents" && (
        <>
          <path d="M4 1.75h5l3 3v8.75H4zM9 1.75v3h3" />
          <path d="M6.25 7.5h3.5M6.25 10h3.5" />
        </>
      )}
      {name === "policy" && (
        <>
          <path d="M8 1.75 13.25 3.6v4.1c0 3-2.2 5.3-5.25 6.55C4.95 13 2.75 10.7 2.75 7.7V3.6z" />
          <path d="m5.75 7.9 1.6 1.6 2.9-3.1" />
        </>
      )}
    </svg>
  );
}

export interface NavGroup {
  label: string;
  items: NavItem[];
}

/** Section links: grouped in the sidebar, one sideways-scrolling row on narrow screens. */
export function AppNav({ groups, variant, className }: { groups: NavGroup[]; variant: "sidebar" | "strip"; className?: string }) {
  const pathname = usePathname();

  if (variant === "strip") {
    return (
      <nav aria-label="Sections" className={cn("overflow-x-auto", className)}>
        <ul className="flex gap-1">
          {groups.flatMap((g) => g.items).map((item) => {
            const active = isActive(pathname, item.href);
            return (
              <li key={item.href}>
                <Link
                  href={item.href}
                  aria-current={active ? "page" : undefined}
                  className={cn(
                    "flex h-8 items-center whitespace-nowrap rounded-lg px-3 text-[14px] transition-colors",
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

  return (
    <nav aria-label="Sections" className={cn("space-y-5", className)}>
      {groups.map((group) => (
        <div key={group.label}>
          <p className="mb-1.5 px-3 text-[12.5px] font-medium text-text-3">{group.label}</p>
          <ul className="space-y-0.5">
            {group.items.map((item) => {
              const active = isActive(pathname, item.href);
              return (
                <li key={item.href}>
                  <Link
                    href={item.href}
                    aria-current={active ? "page" : undefined}
                    className={cn(
                      "flex h-8 items-center gap-3 whitespace-nowrap rounded-lg px-3 text-[14px] transition-colors duration-150",
                      active ? "bg-surface-2 font-medium text-text" : "text-text-2 hover:bg-surface-2/70 hover:text-text",
                    )}
                  >
                    <span className={cn("shrink-0", active ? "text-text" : "text-text-3")}>
                      <Icon name={item.icon} />
                    </span>
                    {item.label}
                  </Link>
                </li>
              );
            })}
          </ul>
        </div>
      ))}
    </nav>
  );
}

/** The page's place in the app, for the top bar: "Release board", or "Release board / SWGR-A" on a package. */
export function AppBreadcrumb({ groups }: { groups: NavGroup[] }) {
  const pathname = usePathname();
  const items = groups.flatMap((g) => g.items);
  const pkg = pathname.match(/^\/packages\/([^/]+)/)?.[1];
  const here = items.find((i) => isActive(pathname, i.href));
  const group = groups.find((g) => g.items.some((i) => i === here));
  return (
    <nav aria-label="Breadcrumb" className="flex min-w-0 items-center gap-2 text-[14px]">
      {group && <span className="text-text-3">{group.label}</span>}
      {group && <Chevron />}
      {here && (pkg ? (
        <Link href={here.href} className="text-text-3 transition-colors hover:text-text">
          {here.label}
        </Link>
      ) : (
        <span className="font-medium text-text">{here.label}</span>
      ))}
      {pkg && (
        <>
          <Chevron />
          <span className="truncate font-mono text-[13.5px] font-medium text-text">{decodeURIComponent(pkg).toUpperCase()}</span>
        </>
      )}
    </nav>
  );
}

function Chevron() {
  return (
    <svg width="14" height="14" viewBox="0 0 16 16" aria-hidden className="shrink-0 text-line-strong">
      <path d="M6 3.5 10.5 8 6 12.5" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}
