import type { ReactNode } from "react";

/** Pretty-printed JSON with quiet syntax colors. Server-rendered, no runtime cost. */
export function JsonBlock({ value, className }: { value: unknown; className?: string }) {
  const text = JSON.stringify(value, null, 2);
  const out: ReactNode[] = [];
  const re = /("(?:\\.|[^"\\])*")(\s*:)?|\b(true|false|null)\b|(-?\d+(?:\.\d+)?)/g;
  let last = 0;
  let m: RegExpExecArray | null;
  let k = 0;
  while ((m = re.exec(text))) {
    if (m.index > last) out.push(text.slice(last, m.index));
    if (m[1] && m[2]) {
      out.push(
        <span key={k++} className="text-[#9aa6ff]">
          {m[1]}
        </span>,
        m[2],
      );
    } else if (m[1]) {
      out.push(
        <span key={k++} className="text-[#e7d7b0]">
          {m[1]}
        </span>,
      );
    } else if (m[3]) {
      out.push(
        <span key={k++} className="text-[#f2a93b]">
          {m[3]}
        </span>,
      );
    } else {
      out.push(
        <span key={k++} className="text-[#3fcf8e]">
          {m[4]}
        </span>,
      );
    }
    last = re.lastIndex;
  }
  out.push(text.slice(last));
  return (
    <pre className={className}>
      <code className="font-mono text-[12.5px] leading-[1.65] text-[#b8bec1]">{out}</code>
    </pre>
  );
}
