import { API_URL } from "@/lib/api";
import type { Draft, DraftActionsResult, DraftKind } from "@/lib/releasegate/drafts";
import type { Envelope } from "@/lib/releasegate/view";
import snapshot from "@/preview/drafts.json";

/*
  Drafts written by `draft_actions` (packages/actions) for a person to review, edit,
  approve and send. ReleaseGate never sends them, and nothing on this page can: a person
  approves the text, then copies it or downloads it as an email draft and sends it from
  their own mail client.

  The snapshot is the engine's own output for the preview packages (`just
  drafts-export`). When the API is configured, a package can be redrafted live through
  `POST /v1/drafts`.
*/

export type { Draft, DraftKind };

/** One package's `draft_actions` envelope, as the snapshot and the API return it. */
export interface PackageDrafts {
  project_id: string;
  package_id: string;
  envelope: Envelope & { result: DraftActionsResult };
  /** Where these drafts came from: the committed snapshot or a live API call. */
  origin: "snapshot" | "live";
}

interface SnapshotFile {
  packages: { project_id: string; package_id: string; drafts: Envelope & { result: DraftActionsResult } }[];
}

export function snapshotDrafts(): PackageDrafts[] {
  return (snapshot as unknown as SnapshotFile).packages.map((p) => ({
    project_id: p.project_id,
    package_id: p.package_id,
    envelope: p.drafts,
    origin: "snapshot",
  }));
}

export function draftsOf(pkg: PackageDrafts): Draft[] {
  return pkg.envelope.result.drafts ?? [];
}

export const KIND_LABEL: Record<DraftKind, string> = {
  release_letter: "Release letter",
  resubmittal_request: "Resubmittal request",
  approval_request: "Approval request",
  rfi: "Request for information",
};

/** Short labels for list rows. */
export const KIND_SHORT: Record<DraftKind, string> = {
  release_letter: "Release",
  resubmittal_request: "Resubmittal",
  approval_request: "Approval",
  rfi: "RFI",
};

/** What a person has done with one draft. Kept in this browser only. */
export interface DraftWork {
  subject: string;
  body: string;
  /** The exact subject and body the approver approved, so any later edit voids it. */
  approved?: { by: string; at: string; subject: string; body: string };
}

export type DraftState = "draft" | "edited" | "approved" | "changed_after_approval";

export function stateOf(draft: Draft, work: DraftWork | undefined): DraftState {
  if (!work) return "draft";
  if (work.approved) {
    const same = work.approved.subject === work.subject && work.approved.body === work.body;
    return same ? "approved" : "changed_after_approval";
  }
  return work.subject !== draft.subject || work.body !== draft.body ? "edited" : "draft";
}

export const STATE_LABEL: Record<DraftState, string> = {
  draft: "Not reviewed",
  edited: "Edited, not approved",
  approved: "Approved",
  changed_after_approval: "Changed after approval",
};

const STORAGE_KEY = "releasegate.drafts.v1";

export function loadWork(): Record<string, DraftWork> {
  try {
    const raw = window.localStorage.getItem(STORAGE_KEY);
    return raw ? (JSON.parse(raw) as Record<string, DraftWork>) : {};
  } catch {
    return {};
  }
}

export function saveWork(work: Record<string, DraftWork>): void {
  try {
    window.localStorage.setItem(STORAGE_KEY, JSON.stringify(work));
  } catch {
    // Storage can be full or disabled; the page still works for this visit.
  }
}

/** `releasegate-alpha-swgr-a-resubmittal-request` */
export function fileStem(draft: Draft): string {
  const parts = ["releasegate", draft.project_id ?? "project", draft.package_id ?? "package", draft.kind, draft.to_role];
  return parts.join("-").toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
}

/** RFC 2047 encoding for a header value that is not plain ASCII. */
function headerValue(text: string): string {
  if (/^[\x20-\x7e]*$/.test(text)) return text;
  const bytes = new TextEncoder().encode(text);
  let binary = "";
  bytes.forEach((b) => (binary += String.fromCharCode(b)));
  return `=?UTF-8?B?${btoa(binary)}?=`;
}

/**
  An unsent email draft (RFC 5322) of the approved text. `X-Unsent: 1` makes mail
  clients open it as a draft to finish and send; the `To` line is left for the person,
  because drafts name a role, never an address.
*/
export function emlFor(draft: Draft, subject: string, body: string, approvedBy: string): string {
  const headers = [
    "X-Unsent: 1",
    "To: ",
    `Subject: ${headerValue(subject)}`,
    "MIME-Version: 1.0",
    "Content-Type: text/plain; charset=utf-8",
    "Content-Transfer-Encoding: 8bit",
    `X-ReleaseGate-Draft: ${draft.draft_id}`,
    `X-ReleaseGate-Approved-By: ${headerValue(approvedBy)}`,
  ];
  const text = body.replace(/\r?\n/g, "\r\n");
  return `${headers.join("\r\n")}\r\n\r\n${text}${text.endsWith("\r\n") ? "" : "\r\n"}`;
}

export function download(name: string, text: string, type: string): void {
  const url = URL.createObjectURL(new Blob([text], { type }));
  const link = document.createElement("a");
  link.href = url;
  link.download = name;
  link.click();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}

/** True when the build knows an API to ask, so packages can be redrafted live. */
export const LIVE_DRAFTING = API_URL !== "";

export type RedraftOutcome = { kind: "ok"; envelope: PackageDrafts["envelope"] } | { kind: "error"; detail: string };

/** Ask `POST /v1/drafts` to draft again from a package's envelopes. Nothing is sent. */
export async function redraft(envelopes: Envelope[]): Promise<RedraftOutcome> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 30_000);
  try {
    const response = await fetch(`${API_URL}/v1/drafts`, {
      method: "POST",
      signal: controller.signal,
      headers: { "content-type": "application/json", accept: "application/json" },
      body: JSON.stringify({ envelopes }),
    });
    if (response.ok) return { kind: "ok", envelope: (await response.json()) as PackageDrafts["envelope"] };
    const problem = (await response.json().catch(() => null)) as { detail?: string } | null;
    return { kind: "error", detail: problem?.detail ?? `The API answered ${response.status}.` };
  } catch {
    return { kind: "error", detail: "The API did not answer." };
  } finally {
    clearTimeout(timer);
  }
}
