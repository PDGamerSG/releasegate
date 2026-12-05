"use client";

import { useId, useState } from "react";
import type { Handoff } from "@/lib/releasegate/view";
import { FIELD_LABEL, LANGUAGES, TRANSLATION_ENABLED, translateHandoff, type Language, type TranslateOutcome } from "@/lib/translate";
import { cn } from "@/lib/format";

/**
  Shows a hand-off's wording in an Indian language, beside the English it came from.
  The English stays on screen and stays the record; the translation is labelled as
  machine translation, and any text that lost a number, date or tag says which.
*/
export function HandoffTranslation({ handoff, className }: { handoff: Handoff; className?: string }) {
  const id = useId();
  const [target, setTarget] = useState<Language["code"]>("hi-IN");
  const [busy, setBusy] = useState(false);
  const [outcome, setOutcome] = useState<TranslateOutcome | null>(null);

  if (!TRANSLATION_ENABLED) return null;

  const language = LANGUAGES.find((l) => l.code === target) ?? LANGUAGES[0];
  const shown = outcome?.kind === "ok" && outcome.result.target === target ? outcome.result : null;

  const run = async () => {
    setBusy(true);
    setOutcome(await translateHandoff(handoff, target));
    setBusy(false);
  };

  return (
    <div className={cn("rounded-lg border border-line bg-bg/40 p-3", className)}>
      <div className="flex flex-wrap items-center gap-2">
        <label htmlFor={`${id}-lang`} className="text-[12.5px] text-text-3">
          Read this hand-off in
        </label>
        <select
          id={`${id}-lang`}
          value={target}
          onChange={(e) => setTarget(e.target.value as Language["code"])}
          className="h-8 rounded-full border border-line bg-surface px-2.5 text-[13px] text-text"
        >
          {LANGUAGES.map((l) => (
            <option key={l.code} value={l.code}>
              {l.name} · {l.native}
            </option>
          ))}
        </select>
        <button
          type="button"
          onClick={run}
          disabled={busy}
          className="inline-flex h-8 items-center rounded-full border border-line-strong px-3.5 text-[13px] font-medium text-text transition-colors hover:bg-surface-2 disabled:opacity-60"
        >
          {busy ? "Translating…" : shown ? "Translate again" : "Translate"}
        </button>
        {shown && (
          <button type="button" onClick={() => setOutcome(null)} className="text-[12.5px] text-text-3 underline-offset-2 hover:text-text hover:underline">
            Hide
          </button>
        )}
      </div>

      <div aria-live="polite">
        {outcome && outcome.kind !== "ok" && (
          <p className={cn("mt-2 text-[13px]", outcome.kind === "error" ? "text-st-blocked" : "text-text-2")}>
            {outcome.kind === "unavailable" ? `Translation is not available right now. ${outcome.detail}` : `Translation failed. ${outcome.detail}`}
          </p>
        )}

        {shown && (
          <div className="mt-3 border-t border-line pt-3">
            <p className="text-[12px] font-medium text-text-3">
              {shown.language} · machine translation by Sarvam ({shown.model})
            </p>
            <dl className="mt-2 space-y-2.5">
              {shown.texts.map((t) => (
                <div key={t.key}>
                  <dt className="text-[12px] text-text-3">{FIELD_LABEL[t.key]}</dt>
                  <dd lang={language.lang} className="mt-0.5 text-[15px] leading-relaxed text-text">
                    {t.text}
                  </dd>
                  {!t.intact && (
                    <dd className="mt-1 flex gap-1.5 text-[12.5px] font-medium text-st-blocked">
                      <span aria-hidden>⚠</span>
                      <span>
                        {t.missing.length === 1 ? "This value" : "These values"} did not come through unchanged: {t.missing.join(", ")}. Use the English text.
                      </span>
                    </dd>
                  )}
                </div>
              ))}
            </dl>
            <p className="mt-3 text-[12px] leading-relaxed text-text-3">{shown.notice}</p>
          </div>
        )}
      </div>
    </div>
  );
}
