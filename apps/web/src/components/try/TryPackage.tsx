"use client";

import { useState } from "react";
import { ButtonArrow } from "@/components/ui/ButtonArrow";
import { API_URL } from "@/lib/api";
import { DECISION, ROLE_LABEL, RULE_STATUS } from "@/lib/status";
import { cn } from "@/lib/format";
import type { Decision, Role } from "@/lib/releasegate/view";
import type { RuleStatus } from "@/lib/releasegate/envelope";

/*
  Upload a package's files to POST /v1/assess and show what the engine decided:
  the decision, each failing or unresolved rule with its verbatim citations, the
  hand-offs, the release window, the drafts and the files that could not be read.
  The API runs the same assess_package the MCP server serves.
*/

const PROJECTS = ["ALPHA", "BETA", "GAMMA", "DELTA", "EPSILON", "ZETA"];
const ACCEPT = ".pdf,.eml,.msg,.xlsx,.csv,.xer,.xml";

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
}
interface Assessment {
  synthetic_data: boolean;
  project_id: string;
  package_id: string;
  package_type: string;
  decision: Decision;
  summary: string;
  files: FileReport[];
  unknown: { file_name: string; reason: string }[];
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

function today(): string {
  return new Date().toISOString().slice(0, 10);
}

function where(e: Evidence, names: Map<string, string>): string {
  const doc = (e.doc_id && names.get(e.doc_id)) || e.doc_id || "source";
  if (e.page) return `${doc}, page ${e.page}`;
  if (e.row) return `${doc}, ${e.sheet ? `${e.sheet} ` : ""}row ${e.row}`;
  return doc;
}

export function TryPackage() {
  const [project, setProject] = useState("ALPHA");
  const [pkg, setPkg] = useState("");
  const [asOf, setAsOf] = useState("");
  const [files, setFiles] = useState<File[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<Assessment | null>(null);

  if (!API_URL) {
    return (
      <p className="rounded-xl border border-line bg-surface p-5 text-[14.5px] text-text-2">
        This build has no API address, so uploads are off. Set <code className="font-mono">NEXT_PUBLIC_RG_API_URL</code>, or run the whole stack with{" "}
        <code className="font-mono">docker compose -f deploy/docker-compose.yml up</code>, or call the MCP tool <code className="font-mono">assess_package</code>.
      </p>
    );
  }

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    setError(null);
    setResult(null);
    if (!pkg.trim() || files.length === 0) {
      setError("Give the package tag and at least one file.");
      return;
    }
    const form = new FormData();
    form.set("project_id", project);
    form.set("package_id", pkg.trim());
    form.set("as_of", asOf || today());
    for (const f of files) form.append("files", f, f.name);
    setBusy(true);
    try {
      const response = await fetch(`${API_URL}/v1/assess`, { method: "POST", body: form });
      const body = await response.json().catch(() => null);
      if (!response.ok) {
        const detail = body && typeof body === "object" && "detail" in body ? String(body.detail) : response.statusText;
        setError(`The API answered ${response.status}: ${detail}`);
        return;
      }
      setResult(body as Assessment);
    } catch {
      setError("The API did not answer. The hosted API may be starting up; try again in a minute.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-8">
      <form onSubmit={submit} className="grid gap-5 rounded-2xl border border-line bg-surface p-5 md:grid-cols-[repeat(3,minmax(0,1fr))]">
        <label className="grid gap-1.5 text-[13px] text-text-2">
          Project policy
          <select value={project} onChange={(e) => setProject(e.target.value)} className="h-10 rounded-lg border border-line bg-bg px-3 text-[14px] text-text">
            {PROJECTS.map((p) => (
              <option key={p} value={p}>
                {p}
              </option>
            ))}
          </select>
        </label>
        <label className="grid gap-1.5 text-[13px] text-text-2">
          Package tag
          <input value={pkg} onChange={(e) => setPkg(e.target.value)} placeholder="e.g. SWGR-A" className="h-10 rounded-lg border border-line bg-bg px-3 font-mono text-[14px] text-text" />
        </label>
        <label className="grid gap-1.5 text-[13px] text-text-2">
          Decide as of (today when empty)
          <input type="date" value={asOf} onChange={(e) => setAsOf(e.target.value)} className="h-10 rounded-lg border border-line bg-bg px-3 text-[14px] text-text" />
        </label>
        <label className="grid gap-1.5 text-[13px] text-text-2 md:col-span-3">
          Files: PDF, .eml or .msg, .xlsx or .csv, .xer or .xml. Up to 100 files, 60 MB together.
          <input
            type="file"
            multiple
            accept={ACCEPT}
            onChange={(e) => setFiles(Array.from(e.target.files ?? []))}
            className="rounded-lg border border-dashed border-line bg-bg p-4 text-[14px] text-text file:mr-4 file:rounded-full file:border-0 file:bg-surface file:px-4 file:py-1.5 file:text-text"
          />
        </label>
        <div className="flex flex-wrap items-center gap-4 md:col-span-3">
          <button type="submit" disabled={busy} className="btn btn-primary btn-lg disabled:opacity-60">
            {busy ? "Reading and deciding…" : "Decide release"}
            <ButtonArrow />
          </button>
          <p className="text-[12.5px] text-text-3">
            {files.length > 0 ? `${files.length} file${files.length === 1 ? "" : "s"} selected. ` : ""}The project&apos;s policy decides; a project without one is refused. Scans are read by OCR and can take longer.
          </p>
        </div>
      </form>

      {error && (
        <p role="alert" className="rounded-xl border p-4 text-[14px]" style={{ borderColor: "var(--st-blocked)", background: "var(--st-blocked-bg)" }}>
          {error}
        </p>
      )}

      {result && <AssessmentView result={result} />}
    </div>
  );
}

function AssessmentView({ result }: { result: Assessment }) {
  const style = DECISION[result.decision];
  const names = new Map(result.files.map((f) => [f.doc_id, f.file_name]));
  const open = result.readiness.findings.filter((f) => f.status !== "pass");
  const passed = result.readiness.findings.filter((f) => f.status === "pass");
  const window = result.window?.result as { latest_release?: string; optimistic_release?: string; slack_days?: number } | undefined;
  const drafts = ((result.drafts?.result?.drafts as Draft[] | undefined) ?? []);

  return (
    <section aria-live="polite" className="space-y-6">
      <div className="rounded-2xl border p-5" style={{ borderColor: style.color, background: style.tint }}>
        <p className="text-[12.5px] uppercase tracking-wide text-text-3">
          {result.project_id} / {result.package_id} · {result.package_type.replace(/_/g, " ")}
          {result.synthetic_data ? " · Synthetic" : ""}
        </p>
        <p className="type-display mt-1 text-[30px]" style={{ color: style.color }}>
          {style.label}
        </p>
        <p className="mt-2 max-w-[80ch] text-[15px] leading-relaxed">{result.summary}</p>
        <p className="mt-3 text-[12.5px] text-text-3">
          {result.files.length} files read in {(result.timing_ms / 1000).toFixed(1)} s · model cost ${result.model_cost_usd.toFixed(4)} · {passed.length} rule results pass
        </p>
      </div>

      {open.length > 0 && (
        <div>
          <h2 className="type-title mb-3 text-[20px] font-semibold">What holds it, with the pages that prove it</h2>
          <ul className="space-y-3">
            {open.map((f, i) => (
              <li key={`${f.rule}-${i}`} className="rounded-xl border border-line bg-surface p-4">
                <p className="text-[14.5px]">
                  <span className="mr-2 rounded-full px-2 py-0.5 font-mono text-[12px]" style={{ color: RULE_STATUS[f.status].color, background: RULE_STATUS[f.status].tint }}>
                    {f.rule} {RULE_STATUS[f.status].label}
                  </span>
                  {f.detail}
                </p>
                {f.evidence.length > 0 && (
                  <ul className="mt-2 space-y-1">
                    {f.evidence.map((e, j) => (
                      <li key={j} className="text-[13px] text-text-2">
                        <span className="text-text-3">{where(e, names)}:</span> <q className="font-mono text-text">{e.quote}</q>
                      </li>
                    ))}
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
              <li key={i} className="rounded-xl border border-line bg-surface p-4 text-[14px]">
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
        <div className="rounded-xl border border-line bg-surface p-4 text-[14px]">
          <h2 className="type-title mb-2 text-[17px] font-semibold">Release window</h2>
          {window?.latest_release ? (
            <p>
              Latest safe release <strong>{window.latest_release}</strong>
              {window.optimistic_release ? `, optimistic ${window.optimistic_release}` : ""}
              {typeof window.slack_days === "number" ? `, ${window.slack_days} days of slack.` : "."}
            </p>
          ) : (
            <p className="text-text-2">{result.window?.summary ?? result.window_error ?? "No window could be computed."}</p>
          )}
        </div>
        <div className="rounded-xl border border-line bg-surface p-4 text-[14px]">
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

      <details className="rounded-xl border border-line bg-surface p-4 text-[13.5px]">
        <summary className="cursor-pointer font-medium">
          Files read ({result.files.length}){result.unknown.length ? `, ${result.unknown.length} not recognised` : ""}
        </summary>
        <ul className="mt-3 space-y-1">
          {result.files.map((f) => (
            <li key={f.doc_id + f.file_name} className={cn("flex justify-between gap-4", f.duplicate_of && "text-text-3")}>
              <span className="truncate font-mono">{f.file_name}</span>
              <span className="text-text-2">{f.duplicate_of ? "duplicate" : f.doc_type.replace(/_/g, " ")}</span>
            </li>
          ))}
        </ul>
        {result.unknown.length > 0 && (
          <ul className="mt-3 space-y-1 text-text-2">
            {result.unknown.map((u) => (
              <li key={u.file_name}>
                <span className="font-mono">{u.file_name}</span>: {u.reason}
              </li>
            ))}
          </ul>
        )}
      </details>
    </section>
  );
}
