import { Brand } from "@/components/ui/Brand";
import { AppNav, type NavItem } from "@/components/app/AppNav";
import { ThemeToggle } from "@/components/app/ThemeToggle";
import { CommandMenu, CommandMenuTrigger } from "@/components/app/CommandMenu";
import { menuEntries } from "@/lib/commands";

const NAV: NavItem[] = [
  { href: "/try", label: "Try your package", icon: "try" },
  { href: "/board", label: "Board", icon: "board" },
  { href: "/review", label: "Review queue", icon: "review" },
  { href: "/drafts", label: "Drafts", icon: "drafts" },
  { href: "/priority", label: "Priority", icon: "priority" },
  { href: "/calendar", label: "Calendar", icon: "calendar" },
  { href: "/brief", label: "Weekly brief", icon: "brief" },
  { href: "/analytics", label: "Analytics", icon: "analytics" },
  { href: "/graph", label: "Evidence graph", icon: "graph" },
  { href: "/vendors", label: "Vendors", icon: "vendors" },
  { href: "/documents", label: "Evidence", icon: "documents" },
  { href: "/policy", label: "Policy", icon: "policy" },
];

export default function AppLayout({ children }: { children: React.ReactNode }) {
  return (
    <div className="min-h-screen bg-bg text-text lg:grid lg:grid-cols-[15rem_minmax(0,1fr)]">
      <aside className="sticky top-0 hidden h-screen flex-col border-r border-line bg-surface px-3 pb-4 pt-5 lg:flex">
        <Brand className="px-2" />
        <div className="mt-7">
          <CommandMenuTrigger variant="sidebar" />
        </div>
        <AppNav items={NAV} variant="sidebar" className="mt-4" />
        <div className="mt-auto flex items-center justify-between gap-2 rounded-xl border border-line bg-bg/50 py-2.5 pl-3 pr-1.5">
          <div className="min-w-0">
            <p className="truncate text-[13.5px] font-medium">Project Alpha</p>
            <p className="text-[12px] text-text-3" title="Every name and document in Project Alpha is fictional">
              Synthetic data
            </p>
          </div>
          <ThemeToggle />
        </div>
      </aside>

      <div className="min-w-0">
        <header className="sticky top-0 z-30 border-b border-line bg-bg/85 backdrop-blur-xl lg:hidden">
          <div className="flex h-14 items-center gap-3 px-4 md:px-8">
            <Brand />
            <div className="ml-auto flex items-center gap-2">
              <span className="rounded-full border border-line px-2.5 py-1 text-[12px] font-medium text-text-2">Synthetic data</span>
              <CommandMenuTrigger variant="icon" />
              <ThemeToggle />
            </div>
          </div>
          <AppNav items={NAV} variant="strip" className="px-3 pb-2.5 md:px-7" />
        </header>

        <PreviewNotice />
        <CommandMenu entries={menuEntries()} />
        <main id="main" className="mx-auto max-w-[1320px] px-4 pb-24 pt-8 md:px-8 lg:pt-10">
          {children}
        </main>
      </div>
    </div>
  );
}

function PreviewNotice() {
  return (
    <div role="note" className="border-b border-line bg-surface-2/50">
      <p className="mx-auto max-w-[1320px] px-4 py-2 text-[13px] leading-snug text-text-3 md:px-8">
        <span className="font-medium text-text-2">Synthetic data.</span> Every verdict, window and rank is the engine&apos;s own{" "}
        <code className="font-mono text-[12px]">releasegate/1.0</code> output for fictional Project Alpha, run over its documents as of 7 December 2026.
      </p>
    </div>
  );
}
