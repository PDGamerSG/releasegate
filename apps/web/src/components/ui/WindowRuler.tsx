import { leadRange, longestLead, type WindowResult } from "@/lib/releasegate/view";
import { addDays, daysBetween, dayMonth, shortDate } from "@/lib/format";
import { cn } from "@/lib/format";

/**
 * The release window of one package on a true-to-scale day axis, from the as-of date
 * to the required-on-site date: slack, factory lead time, transit and site buffer.
 * SPEC §7.1, conservative case (longest quoted lead time).
 */
export function WindowRuler({ result, asOf, tone = "dark" }: { result: WindowResult; asOf: string; tone?: "dark" | "light" }) {
  const lead = longestLead(result);
  const ros = result.ros_date;
  if (!result.latest_release || result.slack_days === null || lead === null || ros === null) {
    const range = leadRange(result);
    return (
      <div className={cn("rounded-lg border border-dashed p-5 text-[15px]", tone === "dark" ? "border-white/25 text-paper/80" : "border-line-strong text-text-2")}>
        No window yet.{" "}
        {range === null
          ? "No quote states a lead time, so the latest release date cannot be computed."
          : `The lead time of ${range} weeks has no stated clock basis or week type, so the latest release date cannot be computed.`}{" "}
        {ros ? `Required on site ${shortDate(ros)}.` : "No required-on-site date is known."}
      </div>
    );
  }

  const start = result.slack_days < 0 ? result.latest_release : asOf.slice(0, 10);
  const total = daysBetween(start, ros);
  const leadDays = lead * 7;
  const factoryEnd = addDays(result.latest_release, leadDays);
  const transitEnd = addDays(factoryEnd, result.transit_days ?? 0);
  const pct = (iso: string) => (daysBetween(start, iso) / total) * 100;

  const segments = [
    { key: "slack", from: asOf.slice(0, 10), to: result.latest_release, label: result.slack_days < 0 ? `${-result.slack_days} days late` : `${result.slack_days} days to release`, cls: result.slack_days < 0 ? "bg-[#f0524f]" : "bg-[#3fcf8e]" },
    { key: "factory", from: result.latest_release, to: factoryEnd, label: `${lead} weeks in the factory`, cls: tone === "dark" ? "bg-[#59626a]" : "bg-line-strong" },
    { key: "transit", from: factoryEnd, to: transitEnd, label: `${result.transit_days} days transit`, cls: "bg-[#6cb8f5]" },
    { key: "site", from: transitEnd, to: ros, label: `${result.site_buffer_days} days on site`, cls: "bg-[#f2a93b]" },
  ];
  const ink = tone === "dark" ? "text-paper" : "text-text";
  const muted = tone === "dark" ? "text-ansi61" : "text-text-3";

  return (
    <figure className="w-full">
      <div className="relative h-[92px]">
        {/* Bars */}
        <div className="absolute inset-x-0 top-[38px] h-3">
          {segments.map((s) => {
            const a = Math.min(pct(s.from), pct(s.to));
            const b = Math.max(pct(s.from), pct(s.to));
            return (
              <div
                key={s.key}
                title={`${s.label}: ${shortDate(s.from)} to ${shortDate(s.to)}`}
                className={cn("absolute top-0 h-3 rounded-[4px]", s.cls)}
                style={{ left: `calc(${a}% + 1px)`, width: `max(4px, calc(${b - a}% - 2px))` }}
              />
            );
          })}
        </div>
        {/* Ticks */}
        <Tick at={pct(asOf.slice(0, 10))} label="Today" date={dayMonth(asOf)} align="start" ink={ink} muted={muted} top />
        <Tick at={pct(result.latest_release)} label="Latest release" date={shortDate(result.latest_release)} align={result.slack_days < 0 ? "start" : "start"} ink={ink} muted={muted} offset={result.slack_days >= 0 && result.slack_days < 30 ? 1 : 0} />
        <Tick at={100} label="Required on site" date={shortDate(ros)} align="end" ink={ink} muted={muted} />
      </div>
      <figcaption className={cn("mt-3 flex flex-wrap gap-x-5 gap-y-1.5 text-[13px]", muted)}>
        {segments.map((s) => (
          <span key={s.key} className="inline-flex items-center gap-2">
            <span className={cn("h-2 w-4 rounded-[3px]", s.cls)} aria-hidden />
            <span className={ink}>{s.label}</span>
          </span>
        ))}
      </figcaption>
    </figure>
  );
}

function Tick({
  at,
  label,
  date,
  align,
  ink,
  muted,
  top = false,
  offset = 0,
}: {
  at: number;
  label: string;
  date: string;
  align: "start" | "end";
  ink: string;
  muted: string;
  top?: boolean;
  offset?: number;
}) {
  return (
    <div className="absolute" style={{ left: `${at}%`, top: top ? 0 : 54 + offset * 0 }}>
      <span className={cn("absolute w-px", top ? "top-[20px] h-[30px]" : "-top-[16px] h-[18px]", "bg-current opacity-40", ink)} />
      <span
        className={cn("absolute whitespace-nowrap text-[12px] leading-tight", align === "end" ? "right-0 text-right" : "left-0", offset ? "left-2" : "")}
        style={{ top: top ? 0 : 6 }}
      >
        <span className={cn("font-semibold", ink)}>{label}</span> <span className={muted}>{date}</span>
      </span>
    </div>
  );
}

/** Slack in days for every package, around a zero line. One series, so no legend. */
export function SlackChart({
  rows,
  tone = "dark",
}: {
  rows: { tag: string; href: string; slack: number | null; latest: string | null; note: string }[];
  tone?: "dark" | "light";
}) {
  const known = rows.map((r) => r.slack).filter((s): s is number => s !== null);
  const min = Math.min(-10, ...known);
  const max = Math.max(40, ...known);
  const span = max - min;
  const zero = (-min / span) * 100;
  const ink = tone === "dark" ? "text-paper" : "text-text";
  const muted = tone === "dark" ? "text-ansi61" : "text-text-3";
  const grid = tone === "dark" ? "bg-white/10" : "bg-line";
  const ticks = [-10, 0, 10, 20, 30, 40].filter((t) => t >= min && t <= max);

  return (
    <figure>
      <div className="relative">
        <div className="pointer-events-none absolute inset-y-0 left-[6.5rem] right-[9rem] sm:right-[12rem]">
          {ticks.map((t) => (
            <span key={t} className={cn("absolute inset-y-0 w-px", t === 0 ? (tone === "dark" ? "bg-white/45" : "bg-line-strong") : grid)} style={{ left: `${((t - min) / span) * 100}%` }} />
          ))}
        </div>
        <ul className="relative space-y-1">
          {rows.map((r) => (
            <li key={r.tag}>
              <a href={r.href} className="group grid h-9 grid-cols-[6.5rem_1fr_9rem] items-center rounded-md sm:grid-cols-[6.5rem_1fr_12rem]">
                <span className={cn("type-index text-[15px] font-semibold", ink)}>{r.tag}</span>
                <span className="relative h-full">
                  {r.slack === null ? (
                    <span className={cn("absolute top-1/2 h-3 -translate-y-1/2 rounded-[4px] border border-dashed", tone === "dark" ? "border-[#f2a93b]" : "border-st-human")} style={{ left: `${zero}%`, width: "18%" }} />
                  ) : (
                    <span
                      className={cn(
                        "absolute top-1/2 h-3 -translate-y-1/2 transition-[filter] group-hover:brightness-125",
                        r.slack < 0 ? "rounded-l-[4px] bg-[#f0524f]" : cn("rounded-r-[4px]", tone === "dark" ? "bg-paper/80" : "bg-text-2"),
                      )}
                      style={
                        r.slack < 0
                          ? { right: `${100 - zero}%`, width: `${(-r.slack / span) * 100}%` }
                          : { left: `${zero}%`, width: `max(3px, ${(r.slack / span) * 100}%)` }
                      }
                    />
                  )}
                </span>
                <span className="pl-4 text-[13px] leading-tight">
                  <span className={cn("block font-medium tabular", r.slack !== null && r.slack < 0 ? (tone === "dark" ? "text-[#ff8a87]" : "text-st-blocked") : ink)}>
                    {r.slack === null ? "Unknown" : r.slack < 0 ? `${-r.slack} days late` : `${r.slack} days left`}
                  </span>
                  <span className={muted}>{r.note}</span>
                </span>
              </a>
            </li>
          ))}
        </ul>
      </div>
      <div className={cn("relative ml-[6.5rem] mr-[9rem] mt-2 h-4 text-[11px] tabular sm:mr-[12rem]", muted)} aria-hidden>
        {ticks.map((t) => (
          <span key={t} className="absolute -translate-x-1/2" style={{ left: `${((t - min) / span) * 100}%` }}>
            {t > 0 ? `+${t}` : t}
          </span>
        ))}
      </div>
      <figcaption className={cn("mt-2 text-[13px]", muted)}>Days between today and the latest safe release date, longest quoted lead time.</figcaption>
    </figure>
  );
}
