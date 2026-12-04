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
