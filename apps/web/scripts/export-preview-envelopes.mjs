/*
  Print the preview envelopes of Project Alpha (src/preview/alpha.ts) as JSON, one entry
  per package with its readiness and release window envelopes. SYNTHETIC.

  The preview files import only types from the app, so the TypeScript compiler can
  transpile them on their own into a temporary folder, where Node runs them. The Python
  side drafts from this output (`just drafts-export`) and builds the release calendar from
  it (`just calendar-export`).

  Usage: node scripts/export-preview-envelopes.mjs > envelopes.json
*/
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { createRequire } from "node:module";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import ts from "typescript";

const here = dirname(fileURLToPath(import.meta.url));
const preview = join(here, "..", "src", "preview");
const out = mkdtempSync(join(tmpdir(), "releasegate-preview-"));

try {
  for (const name of ["alpha", "documents"]) {
    const source = readFileSync(join(preview, `${name}.ts`), "utf8");
    const { outputText } = ts.transpileModule(source, {
      compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 },
      fileName: `${name}.ts`,
    });
    writeFileSync(join(out, `${name}.js`), outputText);
  }
  const require = createRequire(import.meta.url);
  const { alpha } = require(join(out, "alpha.js"));
  const packages = alpha.packages.map((p) => ({
    project_id: alpha.project_id,
    package_id: p.tag,
    envelopes: [p.readiness, p.window],
  }));
  process.stdout.write(JSON.stringify({ synthetic_data: true, packages }, null, 2) + "\n");
} finally {
  rmSync(out, { recursive: true, force: true });
}
