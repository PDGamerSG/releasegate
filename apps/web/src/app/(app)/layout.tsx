import { Brand } from "@/components/ui/Brand";
import { AppNav, type NavItem } from "@/components/app/AppNav";
import { ThemeToggle } from "@/components/app/ThemeToggle";
import { alpha } from "@/preview/alpha";
import { DECISION } from "@/lib/status";
import { longDate } from "@/lib/format";

const handoffs = alpha.packages.filter((p) => p.readiness.handoff).length;
const blocked = alpha.packages.filter((p) => p.readiness.status === "blocked").length;

const NAV: NavItem[] = [
  { href: "/board", label: "Release board", count: alpha.packages.length, lamp: blocked ? DECISION.blocked.lamp : undefined },
  { href: "/review", label: "Review queue", count: handoffs, lamp: handoffs ? DECISION.needs_human.lamp : undefined },
  { href: "/priority", label: "Priority" },
  { href: "/policy", label: "Policy and authority" },
];

const asOf = `${longDate(alpha.as_of)}, ${alpha.as_of.slice(11, 16)} IST`;

export default function AppLayout({ children }: { children: React.ReactNode }) {
  return (
    <div className="min-h-screen bg-bg text-text lg:grid lg:grid-cols-[17rem_1fr]">
      {/* Rail */}
      <aside className="sticky top-0 hidden h-screen flex-col border-r border-line bg-surface px-4 py-5 lg:flex">
        <Brand className="px-2" />
        <div className="mt-8 rounded-lg border border-line bg-bg/60 p-3.5">
          <p className="text-[15px] font-semibold">Project Alpha</p>
          <p className="mt-0.5 text-[13px] leading-snug text-text-3">96 MW data center campus</p>
          <p className="mt-3 text-[12px] leading-snug text-text-3">
            <span className="mb-1.5 inline-block rounded-sm border border-line-strong px-1.5 py-px font-medium text-text-2">Synthetic</span>
            <span className="block">As of {asOf}</span>
          </p>
        </div>
        <div className="mt-6">
          <AppNav items={NAV} variant="rail" />
        </div>
        <div className="mt-auto space-y-3 px-1">
          <ThemeToggle />
          <p className="text-[12px] leading-relaxed text-text-3">
            Every name and document here is fictional. Verdicts are preview envelopes until the decision endpoints ship.
          </p>
        </div>
      </aside>

      <div className="min-w-0">
        {/* Top bar for narrow screens */}
        <header className="sticky top-0 z-30 border-b border-line bg-bg/85 px-4 pb-3 pt-3 backdrop-blur-xl lg:hidden">
          <div className="mb-3 flex items-center justify-between">
            <Brand />
            <ThemeToggle />
          </div>
          <AppNav items={NAV} variant="strip" />
        </header>

        <PreviewNotice />
        <main id="main" className="mx-auto max-w-[1320px] px-4 pb-24 pt-8 md:px-8 lg:pt-10">
          {children}
        </main>
      </div>
    </div>
  );
}

function PreviewNotice() {
  return (
    <div role="note" className="border-b border-line bg-surface-2/60 px-4 py-2.5 text-[13px] leading-snug text-text-2 md:px-8">
      <span className="font-semibold text-text">Preview data.</span> These verdicts are hand-written <code className="font-mono text-[12px]">releasegate/1.0</code>{" "}
      envelopes for synthetic Project Alpha. Each quote and box comes from the generated documents, but the rules engine did not produce them.
    </div>
  );
}
