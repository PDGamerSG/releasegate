# ReleaseGate web

The ReleaseGate web app: a landing page, the release board, package proof traces with cited evidence, the review queue, the priority list, analytics, the evidence graph, the evidence register and the policy viewer. It is a Next.js app with strict TypeScript and Tailwind CSS.

## Run it

```bash
pnpm --dir apps/web install
pnpm --dir apps/web dev
```

Open <http://localhost:3000>.

## Checks

```bash
pnpm --dir apps/web lint
pnpm --dir apps/web typecheck
pnpm --dir apps/web build
```

## The hero model

The switchgear lineup in the landing hero is `public/models/swgr-a.glb`. A Blender script builds it from the Rev B submittal data for SWGR-A (synthetic). To change it, edit [`scripts/blender/switchgear.py`](scripts/blender/switchgear.py), then rebuild and compress the model:

```bash
blender --background --factory-startup --python apps/web/scripts/blender/switchgear.py -- --out /tmp/swgr-a.glb
npx @gltf-transform/cli@4 meshopt /tmp/swgr-a.glb apps/web/public/models/swgr-a.glb
```

The script needs Blender 4.2 or later. Add `--preview /tmp/swgr-a.png` to the first command to render a quick still. Keep the node names the page animates: `AuxDoor`, `MainBus_*`, `Lamp_*`, `MainTripDisplay`, `MeterScreen` and `Anchor_*`.

## Analytics

`/analytics` draws its charts in plain HTML and SVG, with no chart library. The figures come from [`src/lib/analytics.ts`](src/lib/analytics.ts), which counts them from the envelopes and the policy, and [`src/lib/corpus.ts`](src/lib/corpus.ts), which reads `data/synthetic/*/manifest.json` at build time. Each chart sits in a `Panel` that names its source and offers the numbers as a table; marks are focusable and show a tooltip on hover or focus. The series colours (`--series-1` to `--series-5` in `globals.css`) keep a fixed order and pass a colour-vision separation check against both theme surfaces.

## Evidence graph

`/graph` explores the Neo4j evidence graph built by `packages/graph`. [`src/lib/graph.ts`](src/lib/graph.ts) reads `/v1/graph` from `NEXT_PUBLIC_RG_API_URL` when it is set and the API answers within six seconds; otherwise it reads the snapshot in `public/graph/`, and the page shows which source it used. The API and the snapshot return the same shapes. Rebuild the snapshot whenever `data/synthetic` changes:

```bash
just graph-export
```

The layout is a static d3-force run (no animation), drawn in SVG with pan, zoom and node drag. [`src/lib/graph-overlay.ts`](src/lib/graph-overlay.ts) lays the Alpha preview decisions and citations over the graph, matching documents by sha256. Every node is also reachable by keyboard from the list under the graph.

## Hand-off translation

When `NEXT_PUBLIC_RG_API_URL` is set, every hand-off has a "Read this hand-off in" control ([`src/components/translate/HandoffTranslation.tsx`](src/components/translate/HandoffTranslation.tsx)). It sends the reason, the evidence needed and the draft question, never quotes, to `POST /v1/translate`. The answer is shown under the English with the `lang` attribute of its language, labelled machine translation, with a warning that names any number, date or tag that did not come through. When the API has no Sarvam key it answers 503 and the control says translation is not available.
