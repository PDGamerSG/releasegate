/*
  Print the engine's envelopes for Project Alpha (src/preview/engine/alpha.json, written
  by `just engine-export`) as JSON, one entry per package with its readiness and release
  window envelopes. SYNTHETIC.

  The Python side drafts from this output (`just drafts-export`), builds the release
  calendar from it (`just calendar-export`) and the weekly brief and evidence packets
  (`just views-export`).

  Usage: node scripts/export-preview-envelopes.mjs > envelopes.json
*/
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const snapshot = JSON.parse(readFileSync(join(here, "..", "src", "preview", "engine", "alpha.json"), "utf8"));
const packages = snapshot.packages.map((p) => ({
  project_id: snapshot.project_id,
  package_id: p.package_id,
  envelopes: [p.readiness, p.window].filter(Boolean),
}));
process.stdout.write(JSON.stringify({ synthetic_data: snapshot.synthetic_data, packages }, null, 2) + "\n");
