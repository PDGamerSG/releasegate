import { API_URL } from "@/lib/api";
import type { Handoff } from "@/lib/releasegate/view";

/*
  Machine translation of hand-off wording through the API (`POST /v1/translate`, Sarvam).
  Only the reason, the evidence needed and the draft question are sent; quotes from
  documents never are. The English stays the record, and the API marks any text that lost
  a number, date or tag on the way.
*/

export interface Language {
  code: "bn-IN" | "gu-IN" | "hi-IN" | "kn-IN" | "ml-IN" | "mr-IN" | "od-IN" | "pa-IN" | "ta-IN" | "te-IN";
  name: string;
  native: string;
  /** BCP 47 tag for the `lang` attribute, so screen readers and fonts pick the script. */
  lang: string;
}

/** The ten languages the API translates into, Hindi first. Must match `LANGUAGES` in the API. */
export const LANGUAGES: Language[] = [
  { code: "hi-IN", name: "Hindi", native: "हिन्दी", lang: "hi" },
  { code: "bn-IN", name: "Bengali", native: "বাংলা", lang: "bn" },
  { code: "gu-IN", name: "Gujarati", native: "ગુજરાતી", lang: "gu" },
  { code: "kn-IN", name: "Kannada", native: "ಕನ್ನಡ", lang: "kn" },
  { code: "ml-IN", name: "Malayalam", native: "മലയാളം", lang: "ml" },
  { code: "mr-IN", name: "Marathi", native: "मराठी", lang: "mr" },
  { code: "od-IN", name: "Odia", native: "ଓଡ଼ିଆ", lang: "or" },
  { code: "pa-IN", name: "Punjabi", native: "ਪੰਜਾਬੀ", lang: "pa" },
  { code: "ta-IN", name: "Tamil", native: "தமிழ்", lang: "ta" },
  { code: "te-IN", name: "Telugu", native: "తెలుగు", lang: "te" },
];

export type HandoffField = "reason" | "evidence_needed" | "question";

export const FIELD_LABEL: Record<HandoffField, string> = {
  reason: "Why",
  evidence_needed: "Evidence that would settle it",
  question: "Draft question, not sent",
};

export interface TranslatedText {
  key: HandoffField;
  source: string;
  text: string;
  intact: boolean;
  missing: string[];
}

export interface TranslationResult {
  target: Language["code"];
  language: string;
  native: string;
  provider: "sarvam";
  model: string;
  machine_translation: true;
  notice: string;
  texts: TranslatedText[];
}

export type TranslateOutcome = { kind: "ok"; result: TranslationResult } | { kind: "unavailable"; detail: string } | { kind: "error"; detail: string };

/** True when the build knows an API to ask. Without one the translate control is hidden. */
export const TRANSLATION_ENABLED = API_URL !== "";

/** The hand-off texts to send: the reason, the evidence needed and the draft question, if any. */
export function handoffTexts(h: Handoff): { key: HandoffField; text: string }[] {
  const texts: { key: HandoffField; text: string }[] = [
    { key: "reason", text: h.reason },
    { key: "evidence_needed", text: h.evidence_needed },
  ];
  if (h.question) texts.push({ key: "question", text: h.question });
  return texts.filter((t) => t.text.trim().length > 0);
}

export async function translateHandoff(h: Handoff, target: Language["code"]): Promise<TranslateOutcome> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 30_000);
  try {
    const response = await fetch(`${API_URL}/v1/translate`, {
      method: "POST",
      signal: controller.signal,
      headers: { "content-type": "application/json", accept: "application/json" },
      body: JSON.stringify({ target, texts: handoffTexts(h) }),
    });
    if (response.ok) return { kind: "ok", result: (await response.json()) as TranslationResult };
    const problem = (await response.json().catch(() => null)) as { detail?: string } | null;
    const detail = problem?.detail ?? `The API answered ${response.status}.`;
    return response.status === 503 ? { kind: "unavailable", detail } : { kind: "error", detail };
  } catch {
    return { kind: "unavailable", detail: "The API did not answer." };
  } finally {
    clearTimeout(timer);
  }
}
