"use client";

import { useEffect, useState } from "react";
import { API_URL } from "@/lib/api";

/*
  Offers the repository's synthetic packages (GET /v1/samples) to a visitor who has
  no documents to hand. Loading one downloads its files into the upload list, where
  they can be removed or added to before the package is decided. The list carries no
  expected decision: the answer comes from POST /v1/assess on the files that are sent.
*/

export interface SampleFile {
  name: string;
  scope: "package" | "project";
  bytes: number;
  sha256: string;
  path: string;
}
export interface SamplePackage {
  project_id: string;
  package_id: string;
  files: SampleFile[];
}

const FIRST_CHOICE = "ALPHA/SWGR-A";

function keyOf(sample: SamplePackage): string {
  return `${sample.project_id}/${sample.package_id}`;
}

export function SamplePicker({ disabled, onLoad }: { disabled: boolean; onLoad: (sample: SamplePackage, files: File[]) => void }) {
  const [samples, setSamples] = useState<SamplePackage[]>([]);
  const [choice, setChoice] = useState("");
  const [loading, setLoading] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);

  useEffect(() => {
    const abort = new AbortController();
    fetch(`${API_URL}/v1/samples`, { signal: abort.signal })
      .then((response) => (response.ok ? response.json() : null))
      .then((body: { samples?: SamplePackage[] } | null) => {
        const listed = body?.samples ?? [];
        setSamples(listed);
        setChoice(listed.some((s) => keyOf(s) === FIRST_CHOICE) ? FIRST_CHOICE : listed[0] ? keyOf(listed[0]) : "");
      })
      .catch(() => undefined);
    return () => abort.abort();
  }, []);

  if (samples.length === 0) return null;

  const projects = Array.from(new Set(samples.map((s) => s.project_id)));
  const chosen = samples.find((s) => keyOf(s) === choice);

  async function load() {
    if (!chosen) return;
    setProblem(null);
    setLoading(true);
    try {
      const files = await Promise.all(
        chosen.files.map(async (file) => {
          const response = await fetch(`${API_URL}${file.path}`);
          if (!response.ok) throw new Error(file.name);
          return new File([await response.blob()], file.name);
        }),
      );
      onLoad(chosen, files);
    } catch {
      setProblem("The sample files could not be downloaded. Try again in a minute.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="rounded-xl border border-line bg-bg p-4 md:col-span-4">
      <p className="text-[13.5px] font-medium text-text">No documents to hand? Load a synthetic sample package.</p>
      <p className="mt-1 max-w-[84ch] text-[12.5px] leading-relaxed text-text-3">
        Each sample is a package from the repository&apos;s synthetic projects with its project&apos;s contract, authority matrix and schedule. Remove or add files afterwards and decide again to see what changes the answer. A sample with a scanned copy takes about half a minute, because OCR reads each scanned page twice.
      </p>
      <div className="mt-3 flex flex-wrap items-end gap-3">
        <label className="grid gap-1.5 text-[13px] text-text-2">
          Sample package
          <select value={choice} onChange={(e) => setChoice(e.target.value)} className="h-10 min-w-[220px] rounded-lg border border-line bg-surface px-3 font-mono text-[14px] text-text">
            {projects.map((project) => (
              <optgroup key={project} label={`Project ${project}`}>
                {samples
                  .filter((s) => s.project_id === project)
                  .map((s) => (
                    <option key={keyOf(s)} value={keyOf(s)}>
                      {s.package_id} ({s.files.length} files)
                    </option>
                  ))}
              </optgroup>
            ))}
          </select>
        </label>
        <button type="button" onClick={load} disabled={disabled || loading || !chosen} className="btn btn-secondary disabled:opacity-60">
          {loading ? "Loading files…" : "Load sample files"}
        </button>
      </div>
      {problem && (
        <p role="alert" className="mt-2 text-[12.5px]" style={{ color: "var(--st-blocked)" }}>
          {problem}
        </p>
      )}
    </div>
  );
}
