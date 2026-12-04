import { Brand } from "@/components/ui/Brand";
import { AppNav, type NavItem } from "@/components/app/AppNav";
import { ThemeToggle } from "@/components/app/ThemeToggle";

const NAV: NavItem[] = [
  { href: "/board", label: "Board" },
  { href: "/review", label: "Review queue" },
  { href: "/priority", label: "Priority" },
  { href: "/policy", label: "Policy" },
];

export default function AppLayout({ children }: { children: React.ReactNode }) {
  return (
    <div className="min-h-screen bg-bg text-text">
      <header className="sticky top-0 z-30 border-b border-line bg-bg/85 backdrop-blur-xl">
        <div className="mx-auto flex h-14 max-w-[1320px] items-center gap-6 px-4 md:px-8">
          <Brand />
          <AppNav items={NAV} className="hidden md:block" />
          <div className="ml-auto flex items-center gap-2">
            <span className="rounded-full border border-line px-2.5 py-1 text-[12px] font-medium text-text-2" title="Every name and document in Project Alpha is fictional">
              Synthetic data
            </span>
            <ThemeToggle />
          </div>
        </div>
        <AppNav items={NAV} className="px-3 pb-2.5 md:hidden" />
      </header>

      <PreviewNotice />
      <main id="main" className="mx-auto max-w-[1320px] px-4 pb-24 pt-8 md:px-8 lg:pt-10">
        {children}
      </main>
    </div>
  );
}

function PreviewNotice() {
  return (
    <div role="note" className="border-b border-line bg-surface-2/50">
      <p className="mx-auto max-w-[1320px] px-4 py-2 text-[13px] leading-snug text-text-3 md:px-8">
        <span className="font-medium text-text-2">Preview data.</span> Hand-written <code className="font-mono text-[12px]">releasegate/1.0</code> envelopes for
        synthetic Project Alpha. Quotes and boxes come from its documents; the rules engine did not produce these verdicts.
      </p>
    </div>
  );
}
