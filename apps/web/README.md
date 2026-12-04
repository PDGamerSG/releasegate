# ReleaseGate web

The ReleaseGate web app: a landing page, the release board, package proof traces with cited evidence, the review queue, the priority list and the policy viewer. It is a Next.js app with strict TypeScript and Tailwind CSS.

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
