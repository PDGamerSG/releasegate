import { useId, useRef } from "react";
import type { ManualEntry } from "@/lib/manualEntry";

export type EditableEntry = ManualEntry & { id: number };

const MAIL_FIELDS = [
  { name: "from", label: "From", type: "text" },
  { name: "to", label: "To", type: "text" },
  { name: "subject", label: "Subject", type: "text" },
  { name: "date", label: "Date (day only)", type: "date" },
] as const;

const LABEL = "grid min-w-0 gap-1.5 text-[13px] text-text-2";
const INPUT = "min-w-0 rounded-lg border border-line bg-bg px-3 text-[14px] text-text";
const BUTTON = "btn btn-sm border border-line bg-surface text-text-2 hover:border-line-strong hover:text-text";

export function ManualEntries({
  entries,
  onChange,
}: {
  entries: EditableEntry[];
  onChange: (entries: EditableEntry[]) => void;
}) {
  const groupId = useId();
  const nextId = useRef(1);

  function add(kind: ManualEntry["kind"]) {
    const id = nextId.current++;
    const entry: EditableEntry =
      kind === "note"
        ? { id, kind, from: "", to: "", subject: "", date: "", body: "" }
        : { id, kind, text: "" };
    onChange([...entries, entry]);
  }

  function update(updated: EditableEntry) {
    onChange(entries.map((entry) => (entry.id === updated.id ? updated : entry)));
  }

  return (
    <details className="rounded-xl border border-line bg-bg p-4 md:col-span-4">
      <summary className="cursor-pointer text-[14px] font-medium">Type it in</summary>
      <section className="mt-4 space-y-4">
        <h2 className="type-title text-[17px] font-semibold">Add data by hand</h2>
        {entries.map((entry, index) => {
          const title = entry.kind === "note" ? "Note or email" : "Table";
          const helpId = groupId + "-help-" + entry.id;
          return (
            <fieldset key={entry.id} className="min-w-0 rounded-xl border border-line bg-surface px-4 pb-4">
              <legend className="px-1 text-[13px] font-medium">{title} {index + 1}</legend>
              <div className="mb-2 flex justify-end">
                <button
                  type="button"
                  aria-label={"Remove entry " + (index + 1) + " (" + title + ")"}
                  className={BUTTON}
                  onClick={() => onChange(entries.filter((item) => item.id !== entry.id))}
                >
                  Remove
                </button>
              </div>
              {entry.kind === "note" ? (
                <div className="grid gap-3 sm:grid-cols-2">
                  {MAIL_FIELDS.map(({ name, label, type }) => (
                    <label key={name} className={LABEL}>
                      {label}
                      <input
                        type={type}
                        value={entry[name]}
                        onChange={(event) => update({ ...entry, [name]: event.target.value })}
                        className={INPUT + " h-10"}
                      />
                    </label>
                  ))}
                  <label className={LABEL + " sm:col-span-2"}>
                    Body
                    <textarea
                      rows={4}
                      value={entry.body}
                      onChange={(event) => update({ ...entry, body: event.target.value })}
                      className={INPUT + " py-2"}
                    />
                  </label>
                </div>
              ) : (
                <div className="space-y-1.5">
                  <label className={LABEL}>
                    Header and data rows
                    <textarea
                      rows={4}
                      value={entry.text}
                      aria-describedby={helpId}
                      onChange={(event) => update({ ...entry, text: event.target.value })}
                      className={INPUT + " py-2 font-mono"}
                    />
                  </label>
                  <p id={helpId} className="text-[13px] text-text-3">
                    Type comma-separated rows or paste cells from a spreadsheet. Start with the document’s title, such as Approval authority matrix, on a line of its own, then the column names, then the data rows.
                  </p>
                </div>
              )}
            </fieldset>
          );
        })}
        <div className="flex flex-wrap gap-2">
          <button type="button" className={BUTTON} onClick={() => add("note")}>
            Add note or email
          </button>
          <button type="button" className={BUTTON} onClick={() => add("table")}>
            Add table
          </button>
        </div>
      </section>
    </details>
  );
}
