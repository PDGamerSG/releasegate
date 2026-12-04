"use client";

/*
 * A ⌘K command menu for jumping to any package, cited document or page.
 * Adapted from the "Command Palette" component by ebnsina on 21st.dev: native <dialog>,
 * combobox and listbox roles, accent-insensitive ranking and grouped results. Restyled
 * with the project tokens and rewired for Next.js routing.
 */

import { useEffect, useId, useMemo, useRef, useState, useSyncExternalStore, type KeyboardEvent as ReactKeyboardEvent } from "react";
import { useRouter } from "next/navigation";
import type { MenuEntry } from "@/lib/commands";
import { cn } from "@/lib/format";

const OPEN_EVENT = "rg:open-menu";

/** Opens the command menu from anywhere on the page. */
export function openCommandMenu() {
  window.dispatchEvent(new Event(OPEN_EVENT));
}

const fold = (s: string) => s.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase();

/** Label starts with the query, then a word in the label does, then anywhere in it, then a keyword. */
function rank(e: MenuEntry, q: string) {
  const label = fold(e.label);
  const at = label.indexOf(q);
  if (at === 0) return 0;
  if (at > 0) return /[\s\-/,]/.test(label[at - 1]) ? 1 : 2;
  if (e.hint && fold(e.hint).includes(q)) return 3;
  return e.keywords.some((k) => fold(k).includes(q)) ? 4 : -1;
}

const subscribeNothing = () => () => {};
const isApple = () => /Mac|iPhone|iPad/.test(navigator.platform || navigator.userAgent);

/** The shortcut as this platform writes it. */
export function useShortcutLabel() {
  return useSyncExternalStore(subscribeNothing, () => (isApple() ? "⌘K" : "Ctrl K"), () => "⌘K");
}

export function CommandMenu({ entries }: { entries: MenuEntry[] }) {
  const id = useId();
  const router = useRouter();
  const dialogRef = useRef<HTMLDialogElement>(null);
  const listRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);
  const pressedBackdrop = useRef(false);
  const [query, setQuery] = useState("");
  const [active, setActive] = useState(0);

  const groups = useMemo(() => {
    const q = fold(query.trim());
    const matches = q
      ? entries
          .map((e, i) => ({ e, r: rank(e, q), i }))
          .filter((m) => m.r >= 0)
          .sort((a, b) => a.r - b.r || a.i - b.i)
          .map((m) => m.e)
      : entries;
    const map = new Map<string, MenuEntry[]>();
    for (const e of matches) map.set(e.group, [...(map.get(e.group) ?? []), e]);
    return [...map];
  }, [entries, query]);

  const flat = useMemo(() => groups.flatMap(([, es]) => es), [groups]);
  const optionId = (e: MenuEntry) => `${id}-${e.id}`;

  // Open on ⌘K or Ctrl+K, and when a trigger asks.
  useEffect(() => {
    const open = () => {
      const dialog = dialogRef.current;
      if (!dialog || dialog.open) return;
      setQuery("");
      setActive(0);
      dialog.showModal();
      inputRef.current?.focus();
    };
    const onKey = (e: KeyboardEvent) => {
      if (e.key.toLowerCase() === "k" && (e.metaKey || e.ctrlKey) && !e.altKey) {
        e.preventDefault();
        if (dialogRef.current?.open) dialogRef.current.close();
        else open();
      }
    };
    window.addEventListener("keydown", onKey);
    window.addEventListener(OPEN_EVENT, open);
    return () => {
      window.removeEventListener("keydown", onKey);
      window.removeEventListener(OPEN_EVENT, open);
    };
  }, []);

  // Keep the highlighted option in view.
  useEffect(() => {
    const e = flat[active];
    if (!e) return;
    listRef.current?.querySelector<HTMLElement>(`#${CSS.escape(optionId(e))}`)?.scrollIntoView({ block: "nearest" });
  });

  function go(e: MenuEntry | undefined) {
    if (!e) return;
    dialogRef.current?.close();
    router.push(e.href);
  }

  function onKeyDown(e: ReactKeyboardEvent<HTMLInputElement>) {
    if (e.nativeEvent.isComposing) return;
    const n = flat.length;
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      if (n) setActive((a) => (a + (e.key === "ArrowDown" ? 1 : -1) + n) % n);
    } else if (e.key === "Enter") {
      e.preventDefault();
      go(flat[active]);
    }
  }

  return (
    <dialog
      ref={dialogRef}
      className="palette"
      aria-label="Go to a package, document or page"
      onPointerDown={(e) => (pressedBackdrop.current = e.target === dialogRef.current)}
      onClick={(e) => {
        if (pressedBackdrop.current && e.target === dialogRef.current) dialogRef.current?.close();
      }}
    >
      <div className="flex items-center gap-3 border-b border-line px-4">
        <svg width="17" height="17" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" className="shrink-0 text-text-3" aria-hidden>
          <circle cx="7" cy="7" r="4.75" />
          <path d="m10.5 10.5 3.25 3.25" />
        </svg>
        <input
          ref={inputRef}
          value={query}
          onChange={(e) => {
            setQuery(e.target.value);
            setActive(0);
          }}
          type="text"
          role="combobox"
          aria-expanded="true"
          aria-controls={`${id}-list`}
          aria-autocomplete="list"
          aria-activedescendant={flat[active] ? optionId(flat[active]) : undefined}
          aria-label="Search packages, documents and pages"
          autoComplete="off"
          spellCheck={false}
          placeholder="Search packages, documents and pages"
          onKeyDown={onKeyDown}
          className="h-14 min-w-0 flex-1 bg-transparent text-[16px] text-text outline-none placeholder:text-text-3"
        />
        <kbd className="palette-key">Esc</kbd>
      </div>

      <div ref={listRef} className="h-[min(26rem,60vh)] overflow-y-auto overscroll-contain p-2">
        <div id={`${id}-list`} role="listbox" aria-label="Results">
          {groups.map(([name, es]) => (
            <div key={name} role="group" aria-labelledby={`${id}-g-${name}`}>
              <div id={`${id}-g-${name}`} className="px-3 pb-1.5 pt-3 text-[12px] font-medium text-text-3">
                {name}
              </div>
              {es.map((e) => {
                const selected = flat[active] === e;
                return (
                  <div
                    key={e.id}
                    id={optionId(e)}
                    role="option"
                    tabIndex={-1}
                    aria-selected={selected}
                    className={cn("flex min-h-11 cursor-pointer items-center gap-3 rounded-lg px-3 py-2", selected && "bg-surface-2")}
                    onPointerMove={() => setActive(flat.indexOf(e))}
                    onPointerDown={(ev) => ev.preventDefault()}
                    onClick={() => go(e)}
                  >
                    {e.tag ? (
                      <span className="nameplate h-6 w-[4.75rem] shrink-0 justify-center text-[12px]">{e.tag}</span>
                    ) : (
                      <span className="grid h-6 w-6 shrink-0 place-items-center text-text-3">
                        {e.group === "Documents" ? (
                          <svg width="13" height="15" viewBox="0 0 11 13" fill="none" stroke="currentColor" aria-hidden>
                            <path d="M1 .5h6l3.5 3.5v8.5H1z" />
                            <path d="M3 7h5M3 9.5h5" />
                          </svg>
                        ) : (
                          <svg width="14" height="14" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" aria-hidden>
                            <path d="M3 8h10M9 4l4 4-4 4" />
                          </svg>
                        )}
                      </span>
                    )}
                    <span className="min-w-0 flex-1">
                      <span className={cn("block truncate text-[14.5px]", e.tag ? "text-text-2" : "text-text")}>{e.tag ? e.hint : e.label}</span>
                      {!e.tag && e.hint && <span className="block truncate font-mono text-[11.5px] text-text-3">{e.hint}</span>}
                    </span>
                    {e.lamp && (
                      <span className="hidden shrink-0 items-center gap-1.5 text-[12.5px] text-text-3 sm:inline-flex">
                        <span className="lamp lamp-sm" style={{ "--lamp": e.lamp } as React.CSSProperties} aria-hidden />
                        {e.status}
                      </span>
                    )}
                  </div>
                );
              })}
            </div>
          ))}
        </div>
        {flat.length === 0 && (
          <p className="px-3 py-10 text-center text-[14px] text-text-2">
            Nothing matches “{query.trim()}”. Try a tag such as SWGR-A, a file name or a page.
          </p>
        )}
      </div>

      <div className="flex items-center gap-4 border-t border-line px-4 py-2.5 text-[12px] text-text-3">
        <span className="inline-flex items-center gap-1.5">
          <kbd className="palette-key">↑</kbd>
          <kbd className="palette-key">↓</kbd>
          to move
        </span>
        <span className="inline-flex items-center gap-1.5">
          <kbd className="palette-key">Enter</kbd>
          to open
        </span>
      </div>
      <p role="status" className="sr-only">
        {query.trim() ? `${flat.length} ${flat.length === 1 ? "result" : "results"}` : ""}
      </p>
    </dialog>
  );
}

/** The button that opens the command menu. */
export function CommandMenuTrigger({ variant }: { variant: "sidebar" | "icon" }) {
  const shortcut = useShortcutLabel();
  if (variant === "icon") {
    return (
      <button
        type="button"
        onClick={openCommandMenu}
        aria-label="Search packages, documents and pages"
        className="inline-grid h-9 w-9 place-items-center rounded-full text-text-2 transition-colors hover:bg-surface-2 hover:text-text"
      >
        <svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" aria-hidden>
          <circle cx="7" cy="7" r="4.75" />
          <path d="m10.5 10.5 3.25 3.25" />
        </svg>
      </button>
    );
  }
  return (
    <button
      type="button"
      onClick={openCommandMenu}
      className="flex h-9 w-full items-center gap-2.5 rounded-lg border border-line bg-bg/60 px-2.5 text-[14px] text-text-3 transition-colors hover:border-line-strong hover:text-text-2"
    >
      <svg width="15" height="15" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" aria-hidden>
        <circle cx="7" cy="7" r="4.75" />
        <path d="m10.5 10.5 3.25 3.25" />
      </svg>
      Search
      <kbd className="palette-key ml-auto">{shortcut}</kbd>
    </button>
  );
}
