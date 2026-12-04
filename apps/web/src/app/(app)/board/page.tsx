import type { Metadata } from "next";
import { BoardView } from "@/components/app/BoardView";
import { PageHeader, SectionTitle } from "@/components/app/Status";
import { SlackChart } from "@/components/ui/WindowRuler";
import { alpha, byPriority } from "@/preview/alpha";
import { longDate, shortDate } from "@/lib/format";

export const metadata: Metadata = { title: "Release board" };

export default function BoardPage() {
  const packages = byPriority();
  const late = packages.filter((p) => (p.window.result.slack_days ?? 0) < 0).length;

  return (
    <>
      <PageHeader
        title="Release board"
        lead={
          <>
            Six long-lead packages on Project Alpha, ranked by what must move first. Each decision cites the documents behind it. As of {longDate(alpha.as_of)}.
          </>
        }
      />

      <BoardView packages={packages} />

      <section aria-labelledby="windows-title" className="mt-14 rounded-xl border border-line bg-surface p-5 md:p-7">
        <SectionTitle
          id="windows-title"
          title="Release windows"
          lead={
            late
              ? `${late} ${late === 1 ? "package has" : "packages have"} already passed the conservative release date. Ranking puts holds first, then the tightest windows.`
              : "Ranking puts holds first, then the tightest windows."
          }
        />
        <SlackChart
          tone="light"
          rows={packages.map((p) => ({
            tag: p.tag,
            href: `/packages/${p.tag.toLowerCase()}#window`,
            slack: p.window.result.slack_days,
            latest: p.window.result.latest_release,
            note: p.window.result.latest_release ? `Release by ${shortDate(p.window.result.latest_release)}` : "Ask the supplier",
          }))}
        />
      </section>
    </>
  );
}
