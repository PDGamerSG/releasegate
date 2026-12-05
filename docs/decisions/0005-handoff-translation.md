# 0005 · Hand-off translation through Sarvam, with a value guard

- **Status** Accepted
- **Date** 2026-12-05
- **Backlog item** RG-201

## Context

A hand-off tells a person why they must act, the evidence that would settle it, and a draft question to send. On Indian projects the person who must act, such as a site engineer, a factory planner or an owner's representative, often reads Hindi, Tamil or another Indian language more easily than English. A misread hand-off costs days.

Machine translation can change the values that matter most. "4000 A" can come back in native numerals, a tag such as `PO-ALPHA-1001` can be split or transliterated, and a date can move. A citation must always show the words of its source.

## Decision

Translate hand-off wording only (reason, evidence needed, draft question) with Sarvam's `mayura:v1` model, through `POST /v1/translate`. Ask for international numerals and formal register. Return each text beside its English source, labelled machine translation. Code then checks every value of the source that contains a digit, and every hyphenated tag, and requires the translation to keep each one, as many times as the source has it. A text that loses one is marked `intact: false`, and the missing values are named on screen. Document quotes are never sent.

## Options considered

- **A general LLM translating on the fly.** It would work, but Sarvam's models are built for these ten languages and the English-to-Indic direction, and its API takes explicit numeral and register settings.
- **Translating whole envelopes.** That would translate quotes and findings, so a citation could stop matching its source. It was rejected.
- **No guard, relying on the label.** A label says "check it" but does not say what to check. Naming the lost values points the reader at the exact risk.

## Consequences

- The English stays the record. The translation is an aid to reading and decides nothing.
- Text leaves the deployment for Sarvam only when a person clicks Translate. The project data here is synthetic. A private deployment leaves `RG_SARVAM_API_KEY` unset, and then the routes answer 503 and the web app says translation is not available.
- The client logs status codes only, never text, and caches answers in memory by model, language and text, so repeated views cost nothing.
- The guard cannot catch a mistranslated word that has no digit or tag. The notice tells the reader to check against the English.

## Evaluation

- API tests cover the request Sarvam receives, the value guard (native digits, a changed tag, a dropped repeat), caching, error mapping, the 503 path and validation.
- The web control was checked in the browser against a local stand-in for Sarvam, including a translation that lost values. No live Sarvam call has been made yet because no key was available. Once a key is set, a native speaker should review sample hand-offs in Hindi and Tamil.
