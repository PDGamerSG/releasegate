import Image from "next/image";
import type { PdfDocument } from "@/lib/releasegate/view";
import { cn } from "@/lib/format";

export type Box = [number, number, number, number];

export interface Mark {
  bbox: Box;
  tone?: "cite" | "fail" | "warn";
  label?: string;
}

interface Props {
  doc: PdfDocument;
  page: number;
  marks?: Mark[];
  /** Region to frame. Without it the whole page shows. */
  frame?: Box;
  /** Fraction of the viewport width the framed region should fill. */
  fill?: number;
  maxZoom?: number;
  className?: string;
  /** Height of the viewport as a fraction of its width. */
  aspect?: number;
  priority?: boolean;
}

const TONE: Record<NonNullable<Mark["tone"]>, string> = {
  cite: "bg-[var(--highlight)] shadow-[inset_0_-2px_0_var(--highlight-line)] ring-1 ring-[var(--highlight-line)]/60",
  fail: "bg-[rgb(240_82_79/0.16)] ring-2 ring-[#f0524f]",
  warn: "bg-[rgb(242_169_59/0.2)] ring-2 ring-[#f2a93b]",
};

/**
 * One rendered PDF page in a fixed viewport, framed on a region and with cited
 * regions marked. Boxes use PDF points with the origin at the top left, as the
 * extraction layer reports them.
 */
export function DocumentPage({ doc, page, marks = [], frame, fill = 0.82, maxZoom = 3, className, aspect = 0.72, priority }: Props) {
  const src = doc.images[page];
  const W = doc.width;
  const H = doc.height;

  let zoom = 1;
  let left = 0;
  let top = 0;
  if (frame) {
    const fw = frame[2] - frame[0];
    const fh = frame[3] - frame[1];
    zoom = Math.min(maxZoom, Math.max(1, Math.min(fill / (fw / W), (aspect * fill) / ((fh / W) * 1))));
    const cx = (frame[0] + fw / 2) / W;
    const cy = (frame[1] + fh / 2) / W;
    left = 0.5 - cx * zoom;
    top = aspect / 2 - cy * zoom;
    // Keep the page edges inside the viewport where possible.
    const imgH = (H / W) * zoom;
    left = Math.min(0, Math.max(1 - zoom, left));
    top = Math.min(0, Math.max(aspect - imgH, top));
  } else {
    const imgH = H / W;
    if (imgH > aspect) {
      zoom = aspect / imgH;
      left = (1 - zoom) / 2;
    } else {
      top = (aspect - imgH) / 2;
    }
  }

  return (
    <div
      className={cn("relative w-full overflow-hidden rounded-md bg-[#d9dcda] [container-type:inline-size]", className)}
      style={{ aspectRatio: `1 / ${aspect}` }}
    >
      {src ? (
        <div
          className="absolute transition-[left,top,width] duration-[900ms] ease-gate will-change-[left,top,width]"
          style={{ width: `${zoom * 100}cqw`, left: `${left * 100}cqw`, top: `${top * 100}cqw`, aspectRatio: `${W} / ${H}` }}
        >
          <Image src={src} alt={`${doc.title}, page ${page}`} fill sizes="(min-width: 1024px) 60vw, 100vw" className="select-none bg-white" priority={priority} unoptimized />
          {marks.map((m, i) => (
            <span
              key={`${m.bbox.join(",")}-${i}`}
              className={cn("absolute rounded-[2px] transition-opacity duration-500", TONE[m.tone ?? "cite"])}
              style={{
                left: `${(m.bbox[0] / W) * 100 - 0.4}%`,
                top: `${(m.bbox[1] / H) * 100 - 0.3}%`,
                width: `${((m.bbox[2] - m.bbox[0]) / W) * 100 + 0.8}%`,
                height: `${((m.bbox[3] - m.bbox[1]) / H) * 100 + 0.6}%`,
              }}
            >
              {m.label && (
                <span className="absolute -top-[1.6em] left-0 whitespace-nowrap rounded-sm bg-[#17150f] px-1.5 py-0.5 text-[10px] font-medium text-white">{m.label}</span>
              )}
            </span>
          ))}
        </div>
      ) : (
        <div className="absolute inset-0 grid place-items-center p-6 text-center text-sm text-[#57524a]">
          Page {page} of {doc.file} is not rendered in this preview. The quote and its location are listed with the finding.
        </div>
      )}
    </div>
  );
}
