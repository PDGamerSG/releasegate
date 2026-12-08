import Link from "next/link";
import { Brand } from "@/components/ui/Brand";

/** A compact floating bar: the logo, the source and the way into the board. */
export function LandingNav() {
  return (
    <header className="pointer-events-none fixed inset-x-0 top-0 z-50 flex justify-center px-3 pt-3">
      <nav
        aria-label="Main"
        className="pointer-events-auto flex h-12 items-center rounded-[14px] border border-white/10 bg-[#181612]/80 py-1.5 pl-2 pr-1.5 shadow-[0_12px_32px_-14px_rgb(0_0_0/0.7)] backdrop-blur-xl"
      >
        <Brand tone="light" size="sm" className="pl-0.5 pr-1 max-[480px]:[&>span]:hidden" />
        <span className="mx-2.5 h-5 w-px bg-white/12" aria-hidden />
        <a
          href="https://github.com/PDGamerSG/releasegate"
          className="link-quiet inline-grid h-9 w-9 place-items-center rounded-lg hover:bg-white/[0.07]"
          aria-label="Source on GitHub"
        >
          <svg width="17" height="17" viewBox="0 0 16 16" fill="currentColor" aria-hidden>
            <path d="M8 0C3.58 0 0 3.58 0 8c0 3.54 2.29 6.53 5.47 7.59.4.07.55-.17.55-.38 0-.19-.01-.82-.01-1.49-2.01.37-2.53-.49-2.69-.94-.09-.23-.48-.94-.82-1.13-.28-.15-.68-.52-.01-.53.63-.01 1.08.58 1.23.82.72 1.21 1.87.87 2.33.66.07-.52.28-.87.51-1.07-1.78-.2-3.64-.89-3.64-3.95 0-.87.31-1.59.82-2.15-.08-.2-.36-1.02.08-2.12 0 0 .67-.21 2.2.82.64-.18 1.32-.27 2-.27.68 0 1.36.09 2 .27 1.53-1.04 2.2-.82 2.2-.82.44 1.1.16 1.92.08 2.12.51.56.82 1.27.82 2.15 0 3.07-1.87 3.75-3.65 3.95.29.25.54.73.54 1.48 0 1.07-.01 1.93-.01 2.2 0 .21.15.46.55.38A8.013 8.013 0 0 0 16 8c0-4.42-3.58-8-8-8Z" />
          </svg>
        </a>
        <Link href="/try" className="btn btn-secondary btn-sm ml-1 h-9">
          Try your package
        </Link>
        <Link href="/board" className="btn btn-primary btn-sm ml-1 h-9">
          <span className="hidden min-[480px]:inline">Open the board</span>
          <span className="min-[480px]:hidden">Board</span>
        </Link>
      </nav>
    </header>
  );
}
