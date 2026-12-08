import Link from "next/link";
import { Brand } from "@/components/ui/Brand";
import { AppBreadcrumb, AppNav, type NavGroup } from "@/components/app/AppNav";
import { ThemeToggle } from "@/components/app/ThemeToggle";
import { CommandMenu, CommandMenuTrigger } from "@/components/app/CommandMenu";
import { menuEntries } from "@/lib/commands";

const NAV: NavGroup[] = [
  {
    label: "Release",
    items: [
      { href: "/board", label: "Release board", icon: "board" },
      { href: "/review", label: "Review queue", icon: "review" },
      { href: "/priority", label: "Priority", icon: "priority" },
      { href: "/drafts", label: "Drafts", icon: "drafts" },
      { href: "/try", label: "Try your package", icon: "try" },
    ],
  },
  {
    label: "Plan",
    items: [
      { href: "/calendar", label: "Calendar", icon: "calendar" },
      { href: "/brief", label: "Weekly brief", icon: "brief" },
      { href: "/lead-times", label: "Lead times", icon: "leadtimes" },
    ],
  },
  {
    label: "Insight",
    items: [
      { href: "/analytics", label: "Analytics", icon: "analytics" },
      { href: "/graph", label: "Evidence graph", icon: "graph" },
      { href: "/vendors", label: "Vendors", icon: "vendors" },
    ],
  },
  {
    label: "Records",
    items: [
      { href: "/documents", label: "Evidence", icon: "documents" },
      { href: "/policy", label: "Policy", icon: "policy" },
    ],
  },
];

export default function AppLayout({ children }: { children: React.ReactNode }) {
  return (
    <div className="app min-h-screen bg-bg text-text lg:grid lg:grid-cols-[16.5rem_minmax(0,1fr)]">
      <aside className="sticky top-0 hidden h-screen flex-col border-r border-line bg-surface px-4 pb-4 pt-5 lg:flex">
        <Brand className="px-2" />
        <div className="mt-6">
          <CommandMenuTrigger variant="sidebar" />
        </div>
        <AppNav groups={NAV} variant="sidebar" className="-mx-1 mt-6 min-h-0 flex-1 overflow-y-auto px-1 pb-4" />
        <Link href="/try" className="group flex items-center gap-3 rounded-xl border border-line bg-surface-2/60 p-3 transition-colors hover:border-line-strong">
          <span className="min-w-0 flex-1">
            <span className="block text-[13.5px] font-semibold">Project Alpha</span>
            <span className="block text-[12.5px] leading-snug text-text-3">Synthetic data. Check your own package</span>
          </span>
          <svg width="16" height="16" viewBox="0 0 16 16" aria-hidden className="shrink-0 text-text-3 transition-transform group-hover:translate-x-0.5 group-hover:text-text">
            <path d="M6 3.5 10.5 8 6 12.5" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" />
          </svg>
        </Link>
      </aside>

      <div className="min-w-0">
        <header className="sticky top-0 z-30 border-b border-line bg-bg/85 backdrop-blur-xl">
          <div className="hidden h-16 items-center gap-4 px-8 lg:flex">
            <AppBreadcrumb groups={NAV} />
            <div className="ml-auto flex items-center gap-2">
              <span className="inline-flex h-7 items-center rounded-full border border-line bg-surface px-2.5 text-[12.5px] font-medium text-text-2">
                Synthetic data
              </span>
              <a
                href="https://github.com/PDGamerSG/releasegate"
                className="inline-grid h-9 w-9 place-items-center rounded-full text-text-2 transition-colors hover:bg-surface-2 hover:text-text"
                aria-label="Source on GitHub"
              >
                <svg width="16" height="16" viewBox="0 0 16 16" fill="currentColor" aria-hidden>
                  <path d="M8 0C3.58 0 0 3.58 0 8c0 3.54 2.29 6.53 5.47 7.59.4.07.55-.17.55-.38 0-.19-.01-.82-.01-1.49-2.01.37-2.53-.49-2.69-.94-.09-.23-.48-.94-.82-1.13-.28-.15-.68-.52-.01-.53.63-.01 1.08.58 1.23.82.72 1.21 1.87.87 2.33.66.07-.52.28-.87.51-1.07-1.78-.2-3.64-.89-3.64-3.95 0-.87.31-1.59.82-2.15-.08-.2-.36-1.02.08-2.12 0 0 .67-.21 2.2.82.64-.18 1.32-.27 2-.27.68 0 1.36.09 2 .27 1.53-1.04 2.2-.82 2.2-.82.44 1.1.16 1.92.08 2.12.51.56.82 1.27.82 2.15 0 3.07-1.87 3.75-3.65 3.95.29.25.54.73.54 1.48 0 1.07-.01 1.93-.01 2.2 0 .21.15.46.55.38A8.013 8.013 0 0 0 16 8c0-4.42-3.58-8-8-8Z" />
                </svg>
              </a>
              <ThemeToggle />
            </div>
          </div>
          <div className="flex h-14 items-center gap-3 px-4 md:px-8 lg:hidden">
            <Brand />
            <div className="ml-auto flex items-center gap-2">
              <span className="rounded-full border border-line bg-surface px-2.5 py-1 text-[12px] font-medium text-text-2">Synthetic data</span>
              <CommandMenuTrigger variant="icon" />
              <ThemeToggle />
            </div>
          </div>
          <AppNav groups={NAV} variant="strip" className="px-3 pb-2.5 md:px-7 lg:hidden" />
        </header>

        <CommandMenu entries={menuEntries()} />
        <main id="main" className="mx-auto max-w-[1360px] px-4 pb-24 pt-8 md:px-8">
          {children}
        </main>
      </div>
    </div>
  );
}
