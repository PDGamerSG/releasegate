"use client";

import { useEffect, useRef, useState } from "react";
import { ManualEntries, type EditableEntry } from "@/components/try/ManualEntries";
import { SamplePicker, type SamplePackage } from "@/components/try/SamplePicker";
import { ButtonArrow } from "@/components/ui/ButtonArrow";
import { API_URL } from "@/lib/api";
import { manualDocument } from "@/lib/manualEntry";
import { DECISION, ROLE_LABEL, RULE_STATUS } from "@/lib/status";
import { cn } from "@/lib/format";
import type { Decision, Role } from "@/lib/releasegate/view";
import type { RuleStatus } from "@/lib/releasegate/envelope";

/*
  Upload a package's files to POST /v1/assess and show what the engine decided:
  the decision, each failing or unresolved rule with its verbatim citations, the
  hand-offs, the release window, the drafts and the files that could not be read.
  The API runs the same assess_package the MCP server serves. A visitor with no
  documents can load a synthetic sample package into the same file list.
*/

const PROJECTS = ["ALPHA", "BETA", "GAMMA", "DELTA", "EPSILON", "ZETA"];
const ACCEPT = ".pdf,.eml,.msg,.xlsx,.csv,.xer,.xml";
const PACKAGE_TYPES = [
  ["switchgear", "Switchgear"],
  ["switchboard", "Switchboard"],
  ["transformer", "Transformer"],
  ["generator", "Generator"],
  ["ups", "UPS"],
  ["pdu", "PDU"],
  ["ats", "ATS"],
  ["other", "Other (no attribute catalog)"],
] as const;

interface Evidence {
  doc_id?: string | null;
  page?: number | null;
  row?: number | null;
  sheet?: string | null;
  quote: string;
}
interface Finding {
  rule: string;
  status: RuleStatus;
  detail: string;
  evidence: Evidence[];
}
interface Handoff {
  role: Role;
  reason: string;
  evidence_needed: string;
  question?: string | null;
  due_date?: string | null;
}
interface Envelope {
  tool: string;
  status: string;
  summary: string;
  confidence: number;
  findings: Finding[];
  handoffs: Handoff[];
  result: Record<string, unknown>;
}
interface FileReport {
  file_name: string;
  doc_id: string;
  doc_type: string;
  duplicate_of?: string | null;
  parent_doc_id?: string | null;
}
interface Assessment {
  synthetic_data: boolean;
  project_id: string;
  package_id: string;
  package_type: string;
  decision: Decision;
  summary: string;
  files: FileReport[];
  unknown: { doc_id: string; file_name: string; reason: string }[];
  issues: { doc_id?: string | null; field?: string | null; reason?: string | null }[];
  readiness: Envelope;
  window: Envelope | null;
  window_error: string | null;
  drafts: Envelope | null;
  timing_ms: number;
  model_cost_usd: number;
}
interface Draft {
  kind: string;
  to_role: Role;
  subject: string;
}
interface AssessmentRun {
  result: Assessment;
  manualNames: Set<string>;
}

function today(): string {
  return new Date().toISOString().slice(0, 10);
}

function where(e: Evidence, file: FileReport | undefined): string {
  const doc = file?.file_name ?? e.doc_id ?? "source";
  if (e.page) return `${doc}, page ${e.page}`;
  if (e.row) return `${doc}, ${e.sheet ? `${e.sheet} ` : ""}row ${e.row}`;
  return doc;
}

function size(bytes: number): string {
  return bytes < 1024 * 1024 ? `${Math.max(1, Math.round(bytes / 1024))} KB` : `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}

/* Later picks replace an earlier file of the same name, so a corrected revision can be swapped in. */
/** True when the engine reads files of this name's type. */
function readable(file: File): boolean {
  const name = file.name.toLowerCase();
  return ACCEPT.split(",").some((ext) => name.endsWith(ext));
}

function mergeFiles(current: File[], added: File[]): File[] {
  const names = new Set(added.map((file) => file.name));
  return [...current.filter((file) => !names.has(file.name)), ...added];
}

function ManualTag() {
  return (
    <span className="whitespace-nowrap rounded-full border border-line bg-bg px-2 py-0.5 text-[12px] font-medium text-text-2">
      Entered by hand
    </span>
  );
}

export function TryPackage() {
  const [project, setProject] = useState("ALPHA");
  const [pkg, setPkg] = useState("");
  const [packageType, setPackageType] = useState("");
  const [asOf, setAsOf] = useState("");
  const [files, setFiles] = useState<File[]>([]);
  const [dragging, setDragging] = useState(false);
  const resultRef = useRef<HTMLDivElement>(null);
  const [sample, setSample] = useState<{ label: string; names: Set<string> } | null>(null);
  const [entries, setEntries] = useState<EditableEntry[]>([]);
  const [busy, setBusy] = useState(false);
  const [elapsed, setElapsed] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [run, setRun] = useState<AssessmentRun | null>(null);

  useEffect(() => {
    if (!busy) return;
    const started = Date.now();
    const timer = setInterval(() => setElapsed(Math.round((Date.now() - started) / 1000)), 1000);
    return () => clearInterval(timer);
  }, [busy]);

  if (!API_URL) {
    return (
      <p className="card p-5 text-[14.5px] text-text-2">
        This build has no API address, so package assessments are off. Set <code className="font-mono">NEXT_PUBLIC_RG_API_URL</code>, or run the whole stack with{" "}
        <code className="font-mono">docker compose -f deploy/docker-compose.yml up</code>, or call the MCP tool <code className="font-mono">assess_package</code>.
      </p>
    );
  }

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    setError(null);
    setRun(null);
    const inputError = "Give the package tag and add at least one file or non-empty manual entry.";
    if (!pkg.trim()) {
      setError(inputError);
      return;
    }
    const form = new FormData();
    form.set("project_id", project);
    form.set("package_id", pkg.trim());
    form.set("as_of", asOf || today());
    if (packageType) form.set("package_type", packageType);
    for (const f of files) form.append("files", f, f.name);
    if (sample && files.some((f) => sample.names.has(f.name))) form.set("synthetic_data", "true");

    const uploadedNames = new Set(files.map((file) => file.name));
    const manualNames = new Set<string>();
    let number = 1;
    for (const [index, entry] of entries.entries()) {
      try {
        const document = manualDocument(entry);
        if (!document) continue;
        let name = `manual-${number++}.${document.extension}`;
        while (uploadedNames.has(name)) name = `manual-${number++}.${document.extension}`;
        form.append("files", new File([document.text], name, { type: document.mediaType }));
        manualNames.add(name);
      } catch (error) {
        setError(`Entry ${index + 1}. ${error instanceof Error ? error.message : "This entry could not be read."}`);
        return;
      }
    }
    if (!form.has("files")) {
      setError(inputError);
      return;
    }

    setElapsed(0);
    setBusy(true);
    try {
      const response = await fetch(`${API_URL}/v1/assess`, { method: "POST", body: form });
      const body = await response.json().catch(() => null);
      if (!response.ok) {
        const detail = body && typeof body === "object" && "detail" in body ? String(body.detail) : response.statusText;
        const problem = body && typeof body === "object" && "type" in body ? String(body.type) : "";
        if (problem.endsWith("/package-type-unknown")) {
          setError(`The package type could not be told from the tag ${pkg.trim()} or its files. Choose it under Package type and decide again.`);
          return;
        }
        setError(`The API answered ${response.status}: ${detail}`);
        return;
      }
      setRun({ result: body as Assessment, manualNames });
      window.requestAnimationFrame(() => resultRef.current?.scrollIntoView({ behavior: window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth", block: "start" }));
    } catch {
      setError("The API did not answer. The hosted API may be starting up; try again in a minute.");
    } finally {
      setBusy(false);
    }
  }

  function loadSample(loaded: SamplePackage, sampleFiles: File[]) {
    setProject(loaded.project_id);
    setPkg(loaded.package_id);
    setPackageType("");
    setFiles(sampleFiles);
    setSample({ label: `${loaded.project_id} / ${loaded.package_id}`, names: new Set(sampleFiles.map((f) => f.name)) });
    setError(null);
    setRun(null);
  }

  return (
    <div className="space-y-8">
      <form onSubmit={submit} className="grid gap-5 card p-5 md:grid-cols-[repeat(4,minmax(0,1fr))]">
        <label className="field-label">
          Project policy
          <select value={project} onChange={(e) => setProject(e.target.value)} className="field">
            {PROJECTS.map((p) => (
              <option key={p} value={p}>
                {p}
              </option>
            ))}
          </select>
        </label>
        <label className="field-label">
          Package tag
          <input value={pkg} onChange={(e) => setPkg(e.target.value)} placeholder="e.g. SWGR-A" className="field font-mono" />
        </label>
        <label className="field-label">
          Package type
          <select value={packageType} onChange={(e) => setPackageType(e.target.value)} className="field">
            <option value="">From the tag or files</option>
            {PACKAGE_TYPES.map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
        </label>
        <label className="field-label">
          Decide as of (today when empty)
          <input type="date" value={asOf} onChange={(e) => setAsOf(e.target.value)} className="field" />
        </label>
        <SamplePicker disabled={busy} onLoad={loadSample} />
        <label
          onDragOver={(e) => {
            e.preventDefault();
            setDragging(true);
          }}
          onDragLeave={() => setDragging(false)}
          onDrop={(e) => {
            e.preventDefault();
            setDragging(false);
            const dropped = Array.from(e.dataTransfer.files);
            const kept = dropped.filter(readable);
            const skipped = dropped.filter((f) => !readable(f)).map((f) => f.name);
            setFiles((current) => mergeFiles(current, kept));
            setError(skipped.length ? `Left out ${skipped.join(", ")}: the engine reads PDF, .eml, .msg, .xlsx, .csv, .xer and .xml files.` : null);
          }}
          className={cn(
            "group flex cursor-pointer flex-col items-center justify-center gap-1.5 rounded-xl border border-dashed px-6 py-8 text-center transition-colors duration-150 has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-offset-2 has-[:focus-visible]:outline-accent md:col-span-4",
            dragging ? "border-text bg-surface-2" : "border-line-strong bg-surface-2/40 hover:border-text-3 hover:bg-surface-2/70",
          )}
        >
          <span className="mb-1 grid h-10 w-10 place-items-center rounded-full border border-line bg-surface text-text-2 shadow-[var(--shadow-card)]" aria-hidden>
            <svg width="18" height="18" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round">
              <path d="M8 10.5V2.5m-3 3 3-3 3 3M2.5 10.5v3h11v-3" />
            </svg>
          </span>
          <span className="text-[14.5px] font-medium text-text">
            {dragging ? "Drop to add these files" : <>Drop files here, or <span className="underline decoration-line-strong underline-offset-4 group-hover:decoration-text">browse</span></>}
          </span>
          <span className="text-[12.5px] text-text-3">PDF, .eml or .msg, .xlsx or .csv, .xer or .xml. More files add to the list.</span>
          <input
            type="file"
            multiple
            accept={ACCEPT}
            onChange={(e) => {
              const picked = Array.from(e.target.files ?? []);
              setFiles((current) => mergeFiles(current, picked));
              e.target.value = "";
            }}
            className="sr-only"
          />
        </label>
        {files.length > 0 && (
          <div className="md:col-span-4">
            <div className="flex flex-wrap items-baseline justify-between gap-3">
              <p className="text-[13px] text-text-2">
                {files.length} file{files.length === 1 ? "" : "s"} to send
                {sample && files.some((f) => sample.names.has(f.name)) ? ` · synthetic sample ${sample.label}` : ""}
              </p>
              <button
                type="button"
                onClick={() => {
                  setFiles([]);
                  setSample(null);
                }}
                className="text-[12.5px] text-text-3 underline underline-offset-2 hover:text-text"
              >
                Clear all
              </button>
            </div>
            <ul className="mt-2 grid gap-1.5 sm:grid-cols-2">
              {files.map((file) => (
                <li key={file.name} className="flex items-center justify-between gap-3 rounded-lg border border-line bg-bg px-3 py-1.5 text-[13px]">
                  <span className="min-w-0 truncate font-mono text-text" title={file.name}>
                    {file.name}
                  </span>
                  <span className="flex shrink-0 items-center gap-3 text-text-3">
                    {size(file.size)}
                    <button
                      type="button"
                      aria-label={`Remove ${file.name}`}
                      onClick={() => setFiles((current) => current.filter((f) => f.name !== file.name))}
                      className="rounded px-1.5 py-0.5 text-text-2 hover:bg-surface hover:text-text"
                    >
                      Remove
                    </button>
                  </span>
                </li>
              ))}
            </ul>
          </div>
        )}
        <ManualEntries entries={entries} onChange={setEntries} />
        <div className="flex flex-wrap items-center gap-4 md:col-span-4">
          <button type="submit" disabled={busy} className="btn btn-primary btn-lg disabled:opacity-60">
            {busy ? `Reading and deciding… ${elapsed} s` : "Decide release"}
            <ButtonArrow />
          </button>
          <p className="text-[12.5px] text-text-3">
            Uploads and manual entries share a 100-file, 60 MB limit. Scans are read by OCR and can take longer.
          </p>
        </div>
      </form>

      {error && (
        <p role="alert" className="rounded-xl border p-4 text-[14px]" style={{ borderColor: "var(--st-blocked)", background: "var(--st-blocked-bg)" }}>
          {error}
        </p>
      )}

      <div ref={resultRef} className="scroll-mt-24">
        {run && <AssessmentView {...run} />}
      </div>
    </div>
  );
}

function AssessmentView({ result, manualNames }: AssessmentRun) {
  const style = DECISION[result.decision];
  const sources = new Map(result.files.filter((file) => !file.duplicate_of).map((file) => [file.doc_id, file]));
  const isManual = (file: FileReport | undefined) => file && !file.parent_doc_id && manualNames.has(file.file_name);
  const open = result.readiness.findings.filter((f) => f.status !== "pass");
  const passed = result.readiness.findings.filter((f) => f.status === "pass");
  const window = result.window?.result as { latest_release?: string; optimistic_release?: string; slack_days?: number } | undefined;
  const drafts = ((result.drafts?.result?.drafts as Draft[] | undefined) ?? []);

  return (
    <section aria-live="polite" className="space-y-6">
      <div className="rounded-2xl border p-5 md:p-6" style={{ borderColor: `var(--st-${style.tone}-edge)`, background: style.tint }}>
        <p className="text-[12.5px] uppercase tracking-wide text-text-3">
          {result.project_id} / {result.package_id} · {result.package_type.replace(/_/g, " ")}
          {result.synthetic_data ? " · Synthetic" : ""}
        </p>
        <p className="type-display mt-1 text-[30px]" style={{ color: style.color }}>
          {style.label}
        </p>
        <p className="mt-2 max-w-[80ch] text-[15px] leading-relaxed">{result.summary}</p>
        <p className="mt-3 text-[12.5px] text-text-3">
          {result.files.length} file{result.files.length === 1 ? "" : "s"} read in {(result.timing_ms / 1000).toFixed(1)} s · model cost ${result.model_cost_usd.toFixed(4)} · {passed.length} rule results pass
        </p>
      </div>

      {open.length > 0 && (
        <div>
          <h2 className="type-title mb-3 text-[20px] font-semibold">What holds it, with cited evidence</h2>
          <ul className="space-y-3">
            {open.map((f, i) => (
              <li key={`${f.rule}-${i}`} className="card p-4">
                <p className="text-[14.5px]">
                  <span className="mr-2 rounded-full px-2 py-0.5 font-mono text-[12px]" style={{ color: RULE_STATUS[f.status].color, background: RULE_STATUS[f.status].tint }}>
                    {f.rule} {RULE_STATUS[f.status].label}
                  </span>
                  {f.detail}
                </p>
                {f.evidence.length > 0 && (
                  <ul className="mt-2 space-y-1">
                    {f.evidence.map((e, j) => {
                      const source = e.doc_id ? sources.get(e.doc_id) : undefined;
                      return (
                        <li key={j} className="text-[13px] text-text-2">
                          <span className="text-text-3">{where(e, source)}</span>{" "}
                          {isManual(source) && <><ManualTag />{" "}</>}
                          <q className="font-mono text-text">{e.quote}</q>
                        </li>
                      );
                    })}
                  </ul>
                )}
              </li>
            ))}
          </ul>
        </div>
      )}

      {result.readiness.handoffs.length > 0 && (
        <div>
          <h2 className="type-title mb-3 text-[20px] font-semibold">Who must act</h2>
          <ul className="space-y-2">
            {result.readiness.handoffs.map((h, i) => (
              <li key={i} className="card p-4 text-[14px]">
                <p className="font-medium">{ROLE_LABEL[h.role] ?? h.role}{h.due_date ? ` · due ${h.due_date}` : ""}</p>
                <p className="mt-1 text-text-2">{h.reason}</p>
                <p className="mt-1 text-text-2">
                  <span className="text-text-3">Evidence needed:</span> {h.evidence_needed}
                </p>
              </li>
            ))}
          </ul>
        </div>
      )}

      <div className="grid gap-4 md:grid-cols-2">
        <div className="card p-4 text-[14px]">
          <h2 className="type-title mb-2 text-[17px] font-semibold">Release window</h2>
          {result.window?.status === "ok" && window?.latest_release ? (
            <p>
              Latest safe release <strong>{window.latest_release}</strong>
              {window.optimistic_release ? `, optimistic ${window.optimistic_release}` : ""}
              {typeof window.slack_days === "number" ? `, ${window.slack_days} days of slack.` : "."}
            </p>
          ) : (
            <p className="text-text-2">{result.window?.summary ?? result.window_error ?? "No window could be computed."}</p>
          )}
        </div>
        <div className="card p-4 text-[14px]">
          <h2 className="type-title mb-2 text-[17px] font-semibold">Drafted for review (not sent)</h2>
          {drafts.length ? (
            <ul className="space-y-1 text-text-2">
              {drafts.map((d, i) => (
                <li key={i}>
                  {d.kind.replace(/_/g, " ")} to {ROLE_LABEL[d.to_role] ?? d.to_role}: {d.subject}
                </li>
              ))}
            </ul>
          ) : (
            <p className="text-text-2">Nothing to draft.</p>
          )}
        </div>
      </div>

      <details className="card p-4 text-[13.5px]">
        <summary className="cursor-pointer font-medium">
          Files read ({result.files.length}){result.unknown.length ? `, ${result.unknown.length} not recognised` : ""}
        </summary>
        <ul className="mt-3 space-y-1">
          {result.files.map((f) => (
            <li key={f.doc_id + f.file_name} className={cn("flex justify-between gap-4", f.duplicate_of && "text-text-3")}>
              <span className="flex min-w-0 flex-wrap items-center gap-2">
                <span className="truncate font-mono">{f.file_name}</span>
                {isManual(f) && <ManualTag />}
              </span>
              <span className="shrink-0 text-text-2">{f.duplicate_of ? "duplicate" : f.doc_type.replace(/_/g, " ")}</span>
            </li>
          ))}
        </ul>
        {result.unknown.length > 0 && (
          <ul className="mt-3 space-y-1 text-text-2">
            {result.unknown.map((u) => (
              <li key={u.doc_id}>
                <span className="font-mono">{u.file_name}</span>{" "}
                {manualNames.has(u.file_name) && <><ManualTag />{" "}</>}
                <span>{u.reason}</span>
              </li>
            ))}
          </ul>
        )}
      </details>
    </section>
  );
}
