"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import type { Decision, Envelope, Evidence } from "@/lib/releasegate/view";
import { DecisionBadge, Nameplate, RulePill } from "@/components/app/Status";
import { evidenceHref } from "@/lib/evidence";
import { cn, shortDate, shortHash } from "@/lib/format";
import { ROLE_LABEL } from "@/lib/status";
import {
  KIND_LABEL,
  KIND_SHORT,
  LIVE_DRAFTING,
  STATE_LABEL,
  download,
  draftsOf,
  emlFor,
  fileStem,
  loadWork,
  redraft,
  saveWork,
  stateOf,
  type Draft,
  type DraftState,
  type DraftWork,
  type PackageDrafts,
} from "@/lib/drafts";
import { documents } from "@/preview/documents";

export interface DeskPackage {
  tag: string;
  decision: Decision;
  /** The package's envelopes, sent to the API for a live redraft. */
  envelopes: Envelope[];
}

const STATE_TONE: Record<DraftState, string> = {
  draft: "border-line text-text-3",
  edited: "border-line-strong text-text-2",
  approved: "border-transparent bg-[var(--st-ready-bg)] text-st-ready",
  changed_after_approval: "border-transparent bg-[var(--st-human-bg)] text-st-human",
};

/** Drafts by package: pick one on the left, read and edit it on the right. */
export function DraftDesk({ packages, initial }: { packages: DeskPackage[]; initial: PackageDrafts[] }) {
  const [sets, setSets] = useState<PackageDrafts[]>(initial);
  const [work, setWork] = useState<Record<string, DraftWork>>({});
  const [selectedId, setSelectedId] = useState<string | null>(draftsOf(initial[0])[0]?.draft_id ?? null);
  const [busy, setBusy] = useState<string | null>(null);
  const [notice, setNotice] = useState<{ tag: string; text: string; error: boolean } | null>(null);

  // Edits live in this browser only. Load them after the first render, so the server
  // and the client render the same page.
  useEffect(() => {
    const stored = loadWork();
    const wanted = new URLSearchParams(window.location.search).get("package")?.toUpperCase();
    const first = wanted ? initial.find((p) => p.package_id === wanted) : undefined;
    // eslint-disable-next-line react-hooks/set-state-in-effect -- browser-only state, read once after hydration
    setWork(stored);
    if (first) setSelectedId(draftsOf(first)[0]?.draft_id ?? null);
  }, [initial]);

  const all = useMemo(() => sets.flatMap((set) => draftsOf(set).map((draft) => ({ set, draft }))), [sets]);
  const selected = all.find(({ draft }) => draft.draft_id === selectedId) ?? all[0];

  function update(draftId: string, next: DraftWork | undefined) {
    setWork((current) => {
      const copy = { ...current };
      if (next) copy[draftId] = next;
      else delete copy[draftId];
      saveWork(copy);
      return copy;
    });
  }

  /** Select a draft. On narrow screens the editor sits below the list, so scroll to it. */
  function pick(draftId: string) {
    setSelectedId(draftId);
    if (!window.matchMedia("(min-width: 1024px)").matches) {
      requestAnimationFrame(() => document.getElementById("draft-editor")?.scrollIntoView({ behavior: "smooth", block: "start" }));
    }
  }

  async function redraftPackage(pkg: DeskPackage) {
    setBusy(pkg.tag);
    setNotice(null);
    const outcome = await redraft(pkg.envelopes);
    setBusy(null);
    if (outcome.kind === "error") {
      setNotice({ tag: pkg.tag, text: outcome.detail, error: true });
      return;
    }
    const fresh: PackageDrafts = { project_id: "ALPHA", package_id: pkg.tag, envelope: outcome.envelope, origin: "live" };
    setSets((current) => current.map((set) => (set.package_id === pkg.tag ? fresh : set)));
    setSelectedId(draftsOf(fresh)[0]?.draft_id ?? null);
    setNotice({ tag: pkg.tag, text: `Drafted again by the API: ${outcome.envelope.summary}`, error: false });
  }

  return (
    <div className="grid gap-6 lg:grid-cols-[19rem_minmax(0,1fr)] lg:items-start">
      <nav aria-label="Drafts" className="space-y-4 lg:sticky lg:top-6">
        {packages.map((pkg) => {
          const set = sets.find((s) => s.package_id === pkg.tag);
          const drafts = set ? draftsOf(set) : [];
          return (
            <section key={pkg.tag} className="rounded-xl border border-line bg-surface">
              <header className="flex flex-wrap items-center gap-2 border-b border-line px-4 py-3">
                <Nameplate tag={pkg.tag} size="sm" />
                <DecisionBadge decision={pkg.decision} size="sm" />
                {LIVE_DRAFTING && (
                  <button
                    type="button"
                    onClick={() => redraftPackage(pkg)}
                    disabled={busy !== null}
                    className="ml-auto text-[12.5px] font-medium text-text-2 underline underline-offset-4 hover:text-text disabled:opacity-40"
                  >
                    {busy === pkg.tag ? "Drafting…" : "Redraft live"}
                  </button>
                )}
              </header>
              {notice?.tag === pkg.tag && (
                <p role="status" className={cn("border-b border-line px-4 py-2 text-[12.5px] leading-snug", notice.error ? "text-st-blocked" : "text-text-2")}>
                  {notice.text}
                </p>
              )}
              {drafts.length === 0 ? (
                <p className="px-4 py-3 text-[13px] text-text-3">Nothing to draft for this package.</p>
              ) : (
                <ul className="p-1.5">
                  {drafts.map((draft) => {
                    const state = stateOf(draft, work[draft.draft_id]);
                    const active = selected?.draft.draft_id === draft.draft_id;
                    return (
                      <li key={draft.draft_id}>
                        <button
                          type="button"
                          onClick={() => pick(draft.draft_id)}
                          aria-current={active ? "true" : undefined}
                          className={cn(
                            "flex w-full items-start justify-between gap-3 rounded-lg px-2.5 py-2 text-left transition-colors",
                            active ? "bg-bg text-text" : "text-text-2 hover:bg-bg/60 hover:text-text",
                          )}
                        >
                          <span className="min-w-0">
                            <span className="block text-[14px] font-medium">{KIND_SHORT[draft.kind]}</span>
                            <span className="block text-[12.5px] text-text-3">
                              To the {ROLE_LABEL[draft.to_role]} · {draft.points.length} point{draft.points.length === 1 ? "" : "s"}
                            </span>
                          </span>
                          <span className={cn("mt-0.5 shrink-0 rounded-full border px-2 py-0.5 text-[11px] font-medium", STATE_TONE[state])}>
                            {STATE_LABEL[state]}
                          </span>
                        </button>
                      </li>
                    );
                  })}
                </ul>
              )}
            </section>
          );
        })}
      </nav>

      {selected ? (
        <DraftEditor
          key={selected.draft.draft_id}
          draft={selected.draft}
          set={selected.set}
          work={work[selected.draft.draft_id]}
          onChange={(next) => update(selected.draft.draft_id, next)}
        />
      ) : (
        <p className="rounded-xl border border-dashed border-line-strong p-10 text-center text-[15px] text-text-2">No drafts yet.</p>
      )}
    </div>
  );
}

function DraftEditor({
  draft,
  set,
  work,
  onChange,
}: {
  draft: Draft;
  set: PackageDrafts;
  work: DraftWork | undefined;
  onChange: (next: DraftWork | undefined) => void;
}) {
  const subject = work?.subject ?? draft.subject;
  const body = work?.body ?? draft.body;
  const state = stateOf(draft, work);
  const tag = draft.package_id ?? set.package_id;
  const withheld = set.envelope.result.withheld ?? [];

  function edit(next: { subject?: string; body?: string }) {
    onChange({ ...work, subject: next.subject ?? subject, body: next.body ?? body });
  }

  return (
    <article id="draft-editor" className="min-w-0 scroll-mt-20 rounded-xl border border-line bg-surface" aria-labelledby="draft-title">
      <div className="border-b border-line px-5 py-4 md:px-6">
        <p className="inline-flex items-center gap-2 rounded-md border border-line-strong px-2.5 py-1 text-[12px] font-semibold uppercase tracking-wide text-text-2">
          Draft · not sent
        </p>
        <h2 id="draft-title" className="type-title mt-3 text-[22px] font-semibold">
          {KIND_LABEL[draft.kind]} <span className="text-text-3">for {tag}</span>
        </h2>
        <dl className="mt-2 flex flex-wrap gap-x-6 gap-y-1 text-[13.5px] text-text-2">
          <div><dt className="inline text-text-3">To </dt><dd className="inline">{ROLE_LABEL[draft.to_role]}</dd></div>
          <div><dt className="inline text-text-3">Reviewed and sent by </dt><dd className="inline">{ROLE_LABEL[draft.from_role]}</dd></div>
          <div><dt className="inline text-text-3">Source </dt><dd className="inline">{set.origin === "live" ? "Drafted live by the API" : "draft_actions snapshot"}</dd></div>
          <div><dt className="inline text-text-3">State </dt><dd className="inline">{STATE_LABEL[state]}</dd></div>
        </dl>
        <p className="mt-3 max-w-[70ch] text-[13.5px] leading-relaxed text-text-3">
          ReleaseGate cannot send this. A person reads it, edits it if needed, approves it, then sends it from their own mail. The addressee is a role: fill in the person.
        </p>
      </div>

      <div className="space-y-4 px-5 py-5 md:px-6">
        <label className="block text-[13px] font-medium text-text-2">
          Subject
          <input
            value={subject}
            onChange={(event) => edit({ subject: event.target.value })}
            className="mt-1.5 block h-11 w-full rounded-lg border border-line bg-bg px-3 text-[14.5px] text-text"
          />
        </label>
        <label className="block text-[13px] font-medium text-text-2">
          Text
          <textarea
            value={body}
            onChange={(event) => edit({ body: event.target.value })}
            rows={20}
            spellCheck
            className="mt-1.5 block w-full resize-y rounded-lg border border-line bg-bg px-3 py-2.5 font-mono text-[13px] leading-relaxed text-text"
          />
        </label>
        {state !== "draft" && (
          <button
            type="button"
            onClick={() => onChange(undefined)}
            className="text-[13px] font-medium text-text-2 underline underline-offset-4 hover:text-text"
          >
            Discard changes and approval
          </button>
        )}
      </div>

      <Approval
        draft={draft}
        subject={subject}
        body={body}
        work={work}
        state={state}
        onApprove={(by) => onChange({ subject, body, approved: { by, at: new Date().toISOString(), subject, body } })}
        onWithdraw={() => onChange({ subject, body })}
      />

      <section aria-labelledby="draft-points" className="border-t border-line px-5 py-5 md:px-6">
        <h3 id="draft-points" className="text-[15px] font-semibold">What each point rests on</h3>
        <p className="mt-1 text-[13px] text-text-3">Every point comes from a finding or a hand-off. Open a citation to see the quote on its page.</p>
        <ol className="mt-4 space-y-4">
          {draft.points.map((point, index) => (
            <li key={index} className="grid grid-cols-[2rem_minmax(0,1fr)] gap-x-2">
              <span className="tabular pt-0.5 text-[13px] font-semibold text-text-3">{index + 1}.</span>
              <div className="min-w-0">
                <p className="text-[14.5px] leading-relaxed">{point.text}</p>
                <div className="mt-2 flex flex-wrap items-center gap-1.5 text-[12px] text-text-3">
                  {point.sources.map((source, i) => (
                    <span key={i} className="inline-flex items-center gap-1.5">
                      {source.status && <RulePill status={source.status} className="h-5 min-w-0 px-2 text-[11px]" />}
                      <span className="font-mono">{source.rule}</span>
                      <span>from {source.tool}</span>
                    </span>
                  ))}
                </div>
                {(point.cites ?? []).length > 0 ? (
                  <div className="mt-2 flex flex-wrap gap-1.5">
                    {(point.cites ?? []).map((n) => {
                      const evidence = (draft.citations ?? [])[n - 1];
                      return evidence ? <Citation key={n} number={n} tag={tag} evidence={evidence as Evidence} /> : null;
                    })}
                  </div>
                ) : (
                  <p className="mt-2 text-[12.5px] text-st-human">No document on file yet: this point asks for it.</p>
                )}
              </div>
            </li>
          ))}
        </ol>
        {withheld.length > 0 && (
          <div className="mt-5 rounded-lg border border-line-strong px-4 py-3 text-[13px] leading-relaxed text-text-2">
            {withheld.map((reason) => <p key={reason}>{reason}</p>)}
          </div>
        )}
      </section>
    </article>
  );
}

/**
  A person approves the exact text before it can leave the page. Copy and download stay
  off until then, and any edit after approval voids it. Nothing here sends anything:
  the .eml file opens in the person's own mail client as an unsent draft.
*/
function Approval({
  draft,
  subject,
  body,
  work,
  state,
  onApprove,
  onWithdraw,
}: {
  draft: Draft;
  subject: string;
  body: string;
  work: DraftWork | undefined;
  state: DraftState;
  onApprove: (by: string) => void;
  onWithdraw: () => void;
}) {
  const [name, setName] = useState(work?.approved?.by ?? "");
  const [copied, setCopied] = useState<"idle" | "done" | "failed">("idle");
  const approved = state === "approved" && work?.approved ? work.approved : null;
  const stem = fileStem(draft);

  async function copy() {
    try {
      await navigator.clipboard.writeText(`Subject: ${subject}\n\n${body}`);
      setCopied("done");
    } catch {
      setCopied("failed");
    }
    window.setTimeout(() => setCopied("idle"), 2500);
  }

  const action =
    "inline-flex h-10 items-center gap-2 rounded-lg border border-line px-3.5 text-[13.5px] font-medium text-text-2 transition-colors hover:border-line-strong hover:text-text disabled:cursor-not-allowed disabled:opacity-40";

  return (
    <section aria-labelledby="draft-approval" className="border-t border-line px-5 py-5 md:px-6">
      <h3 id="draft-approval" className="text-[15px] font-semibold">Approve, then send it yourself</h3>
      {approved ? (
        <p role="status" className="mt-2 text-[13.5px] leading-relaxed text-st-ready">
          Approved by {approved.by} on {shortDate(approved.at)} at {approved.at.slice(11, 16)} UTC. Any edit voids the approval.
        </p>
      ) : (
        <>
          {state === "changed_after_approval" && work?.approved && (
            <p role="status" className="mt-2 text-[13.5px] leading-relaxed text-st-human">
              The text changed after {work.approved.by} approved it. Approve it again before copying or downloading it.
            </p>
          )}
          <form
            className="mt-3 flex flex-wrap items-end gap-3"
            onSubmit={(event) => {
              event.preventDefault();
              if (name.trim()) onApprove(name.trim());
            }}
          >
            <label className="min-w-0 flex-1 text-[13px] font-medium text-text-2 sm:max-w-xs">
              Your name
              <input
                value={name}
                onChange={(event) => setName(event.target.value)}
                autoComplete="name"
                placeholder="The person approving this text"
                className="mt-1.5 block h-10 w-full rounded-lg border border-line bg-bg px-3 text-[14px] text-text"
              />
            </label>
            <button
              type="submit"
              disabled={!name.trim()}
              className="inline-flex h-10 items-center rounded-lg bg-text px-4 text-[13.5px] font-semibold text-bg hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-40"
            >
              Approve this text
            </button>
          </form>
          <p className="mt-2 text-[12.5px] text-text-3">Approval is recorded in this browser only. Copy and download open once the text is approved.</p>
        </>
      )}
      <div className="mt-4 flex flex-wrap items-center gap-2">
        <button type="button" onClick={copy} disabled={!approved} className={action}>
          {copied === "done" ? "Copied" : copied === "failed" ? "Copy failed" : "Copy text"}
        </button>
        <button
          type="button"
          disabled={!approved}
          onClick={() => approved && download(`${stem}.eml`, emlFor(draft, subject, body, approved.by), "message/rfc822")}
          className={action}
        >
          Download email draft (.eml)
        </button>
        <button
          type="button"
          disabled={!approved}
          onClick={() => download(`${stem}.txt`, `Subject: ${subject}\n\n${body}`, "text/plain;charset=utf-8")}
          className={action}
        >
          Download text (.txt)
        </button>
        {approved && (
          <button type="button" onClick={onWithdraw} className="ml-auto text-[13px] font-medium text-text-2 underline underline-offset-4 hover:text-text">
            Withdraw approval
          </button>
        )}
      </div>
    </section>
  );
}

function Citation({ number, tag, evidence: e }: { number: number; tag: string; evidence: Evidence }) {
  const href = e.doc_id ? evidenceHref(tag, e) : null;
  const where = typeof e.page === "number" ? `page ${e.page}` : typeof e.row === "number" ? `row ${e.row}` : e.locator ?? "";
  const label = e.doc_id ? (documents[e.doc_id]?.file ?? e.doc_id) : e.kind === "policy" ? "Policy" : e.kind === "assumption" ? "Assumption" : "Input";
  const content = (
    <>
      <span className="tabular shrink-0 font-semibold text-text">[{number}]</span>
      <span className="min-w-0">
        <span className="block font-mono text-[12px] text-text">&ldquo;{e.quote}&rdquo;</span>
        <span className="block text-[11.5px] text-text-3">
          {label}
          {where && `, ${where}`}
          {e.sha256 && ` · sha256 ${shortHash(e.sha256)}`}
          {!e.doc_id && e.source && ` · ${e.source}`}
        </span>
      </span>
    </>
  );
  const box = "inline-flex max-w-full items-start gap-2 rounded-md border px-2.5 py-1.5 text-left text-[12.5px] leading-snug";
  return href ? (
    <Link href={href} className={cn(box, "border-line bg-bg/50 text-text-2 transition-colors hover:border-line-strong hover:text-text")}>
      {content}
    </Link>
  ) : (
    <span className={cn(box, "border-dashed border-line-strong text-text-2")}>{content}</span>
  );
}
