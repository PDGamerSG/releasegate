import type { ReactNode } from "react";
import { cn } from "@/lib/format";

/** A chart panel: title, one line on how to read it, the chart, and its numbers as a table. */
export function Panel({
  id,
  title,
  lead,
  source,
  table,
  className,
  children,
}: {
  id: string;
  title: string;
  lead?: ReactNode;
  /** Where the numbers come from. */
  source: ReactNode;
  /** The same numbers as an accessible table. */
  table?: ReactNode;
  className?: string;
  children: ReactNode;
}) {
  return (
    <section aria-labelledby={id} className={cn("flex flex-col rounded-xl border border-line bg-surface p-5 md:p-6", className)}>
      <h2 id={id} className="type-title text-[18px] font-semibold">
        {title}
      </h2>
      {lead && <p className="mt-1 max-w-[68ch] text-[14px] leading-relaxed text-text-2">{lead}</p>}
      <div className="mt-5 flex-1">{children}</div>
      <div className="mt-5 flex flex-wrap items-start justify-between gap-x-6 gap-y-2 border-t border-line pt-3 text-[12px] text-text-3">
        <p className="max-w-[60ch] leading-relaxed">{source}</p>
        {table && (
          <details className="group w-full">
            <summary className="cursor-pointer select-none font-medium text-text-2 hover:text-text">Show the numbers</summary>
            <div className="mt-3 overflow-x-auto">{table}</div>
          </details>
        )}
      </div>
    </section>
  );
}

export function DataTable({ caption, head, rows }: { caption: string; head: string[]; rows: (string | number)[][] }) {
  return (
    <table className="w-full min-w-[360px] text-left text-[12.5px]">
      <caption className="sr-only">{caption}</caption>
      <thead>
        <tr className="border-b border-line text-text-3">
          {head.map((h, i) => (
            <th key={`${i}-${h}`} scope="col" className="py-1.5 pr-4 font-medium">
              {h}
            </th>
          ))}
        </tr>
      </thead>
      <tbody className="divide-y divide-line text-text-2">
        {rows.map((r, i) => (
          <tr key={i}>
            {r.map((c, j) => (
              <td key={j} className="py-1.5 pr-4 tabular">
                {c}
              </td>
            ))}
          </tr>
        ))}
      </tbody>
    </table>
  );
}

/** A legend entry: the colored key carries identity, the text stays in text ink. */
export function Key({ color, label, shape = "square" }: { color: string; label: ReactNode; shape?: "square" | "dot" | "line" }) {
  return (
    <span className="inline-flex items-center gap-1.5 text-[12.5px] text-text-2">
      <span
        aria-hidden
        className={cn("inline-block shrink-0", shape === "square" && "h-2.5 w-2.5 rounded-[3px]", shape === "dot" && "h-2.5 w-2.5 rounded-full", shape === "line" && "h-0.5 w-3.5 rounded-full")}
        style={{ background: color }}
      />
      {label}
    </span>
  );
}
