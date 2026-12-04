import { cn } from "@/lib/format";

/** The legend and count inside an annunciator window. The window lights while the count is above zero. */
function Face({ label, count, lamp }: { label: string; count: number; lamp?: string }) {
  return (
    <>
      <span className="flex items-center justify-between gap-2 text-[13px] font-medium leading-tight">
        {label}
        {lamp && count > 0 && <span className="lamp lamp-sm" style={{ "--lamp": lamp } as React.CSSProperties} aria-hidden />}
      </span>
      <span className="annunciator-count">{count}</span>
    </>
  );
}

function lampStyle(lamp: string | undefined) {
  return lamp ? ({ "--lamp": lamp } as React.CSSProperties) : undefined;
}

export function Annunciator({ label, count, lamp, className }: { label: string; count: number; lamp?: string; className?: string }) {
  return (
    <div className={cn("annunciator", className)} data-lit={!!lamp && count > 0} style={lampStyle(lamp)}>
      <Face label={label} count={count} lamp={lamp} />
    </div>
  );
}

/** An annunciator window that also works as a toggle, for filters. */
export function AnnunciatorButton({
  label,
  count,
  lamp,
  pressed,
  onClick,
  className,
}: {
  label: string;
  count: number;
  lamp?: string;
  pressed: boolean;
  onClick: () => void;
  className?: string;
}) {
  return (
    <button
      type="button"
      aria-pressed={pressed}
      onClick={onClick}
      className={cn("annunciator", className)}
      data-lit={!!lamp && count > 0}
      style={lampStyle(lamp)}
    >
      <Face label={label} count={count} lamp={lamp} />
    </button>
  );
}
