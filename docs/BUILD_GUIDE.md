# ReleaseGate build guide

This guide is for the person or coding agent who builds ReleaseGate from here on. It explains how the work is organized, how every feature reaches `main`, and what quality each one must meet. The feature list itself is in [`BACKLOG.md`](BACKLOG.md).

Read this guide in full before your first commit. If anything here conflicts with [`SPEC.md`](SPEC.md), the spec wins on *what* to build and this guide wins on *how* to build it.

---

## 1. Your job

Build ReleaseGate as specified in [`SPEC.md`](SPEC.md), one backlog item at a time. Every item reaches `main` as its own pull request, made of small, real commits.

When the Round 1 scope is merged, keep expanding the product, using [`EXPANSION.md`](EXPANSION.md) and the Round 2 part of the backlog.

The project is large on purpose, but size is not the goal. The judges score:
- accuracy on their own documents (40%)
- customer value (30%)
- trustworthiness (20%)
- build quality (10%)

Every feature must make one of those better and must not make accuracy worse.

### What "Round 1 done" means

| Measure | Target |
|---|---|
| Specialists 1–8 | Working through MCP and REST on all three synthetic projects |
| False-ready count on the held-out split | **0** |
| Decision accuracy on decided held-out cases | 95% or more |
| Decisive coverage on held-out cases | 80% or more. The rest are correct `needs_human` hand-offs. |
| Citation accuracy (cited region contains the value) | 98% or more |
| Setup | `docker compose up` on a clean machine, plus a public cloud URL |
| Merged pull requests | Milestones M0–M9 of the backlog |
| Commits on `main` | More than 150, every one a real step (see §6) |

The accuracy targets are starting targets. If the first held-out run misses them, publish the real numbers anyway, and fix the largest failure clusters (backlog item RG-087).

## 2. Read in this order

1. [`SPEC.md`](SPEC.md): the product, domain, rules, algorithms and architecture.
2. This guide.
3. [`../AGENTS.md`](../AGENTS.md): product principles and the "never do" list.
4. [`BACKLOG.md`](BACKLOG.md): every planned pull request, in order.
5. [`PROGRESS.md`](PROGRESS.md): where the last session stopped.
6. [`../research/challenge_brief.md`](../research/challenge_brief.md): the official rules.

At the start of every new session, read [`PROGRESS.md`](PROGRESS.md) first, and then the backlog item you are about to build.

## 3. Time budget

Round 1 closes on **Tuesday 8 December 2026 at 11:59 PM** (extended from 6 December; the Devpost update gives no time zone). Submit by 20:00 IST.

| Day (IST) | Milestones |
|---|---|
| Thu 3 Dec | M0 Foundation. Start M1 Synthetic data and M2 Document AI. |
| Fri 4 Dec | Finish M1 and M2. M3 Decision engine. Start M5 Platform and M7 Evaluation lab. |
| Sat 5 Dec | M4 Schedule and priority. Finish M5. M6 Web app. M8 Deployment. **First frozen held-out run (RG-086).** |
| Sun 6 Dec | Fix failure clusters (RG-087), second run (RG-088), M9 Submission. Submit by 20:00 IST. |
| 7–11 Dec | Round 2 backlog (RG-101 onward) while waiting for results |
| 12–17 Dec | If in the top 10: Round 2 polish, a fresh sealed evaluation set, and finale prep |

**If you fall behind, keep this priority order:**
1. Decision correctness and citations
2. The evaluation run
3. The MCP server
4. One-command setup and the cloud URL
5. The web app
6. Everything else

Cut items in the order given in [SPEC §20](SPEC.md#20-build-plan). Never cut a test to save time.

## 4. First session setup

Do these once, before the first backlog item:

1. **Clone and check the toolchain.**
   - `git`, `gh`, `uv` (Python 3.12), `pnpm` (Node 22 LTS) and Docker must be installed.
   - Run `gh auth status` to confirm GitHub access with push rights.
2. **Set the git identity to the human owner of the work.** It must never be "Claude" or an Anthropic address. Check with `git config user.name` and `git config user.email`. Use the owner's GitHub no-reply address if they prefer not to publish an email.
3. **Turn on the commit hook** that blocks AI attribution:
   ```bash
   git config core.hooksPath .githooks
   ```
4. **Check repository merge settings.** Squash merging collapses a pull request into one commit, which defeats the commit history. Allow merge commits, disable squash, and delete branches after merging:
   ```bash
   gh api -X PATCH repos/{owner}/{repo} -F allow_merge_commit=true -F allow_squash_merge=false -F allow_rebase_merge=true -F delete_branch_on_merge=true
   ```
5. **Create labels and milestones** so pull requests can be filtered:
   - Milestones: `M0 Foundation` through `M9 Submission`, `R2 Round 2` and `X Expansion`.
   - Labels: one per area (`area:core`, `area:docai`, `area:rules`, `area:schedule`, `area:api`, `area:mcp`, `area:web`, `area:eval`, `area:data`, `area:deploy`, `area:docs`) and one per type (`type:feat`, `type:fix`, `type:test`, `type:chore`, `type:docs`).
6. **Add secrets locally only.** Copy `.env.example` to `.env` once RG-003 creates it, and add `ANTHROPIC_API_KEY`. Never commit `.env`.
7. **Confirm the attribution settings.** The committed [`.claude/settings.json`](../.claude/settings.json) turns off Claude Code's commit and PR attribution. Check that no user-level setting turns it back on.

## 5. The work loop (one backlog item = one pull request)

Repeat this loop for every item:

1. **Pick the next item.** Choose the first unchecked item in [`BACKLOG.md`](BACKLOG.md) whose dependencies are all merged. Items in the same milestone with no shared files can run in parallel (see §11).
2. **Update `main` and branch.** Run `git switch main && git pull`, then `git switch -c <branch from the backlog item>`.
3. **Write the tests first.** Do this for rules, date maths, normalization, ranking and anything else with a definite right answer. Commit the failing tests only if the same pull request makes them pass. Every commit on `main` must pass its tests.
4. **Build in small commits.** Follow the commit plan in the backlog item. You may add commits when the work really has more steps. Do not merge planned commits into one.
5. **Run the checks locally.** Run lint, type check and tests, plus the evaluation on the dev split if you touched `docai`, `rules`, `schedule` or prompts. Fix anything that fails before you push.
6. **Update the docs in the same pull request:**
   - tick the item in `BACKLOG.md`
   - add a line to `PROGRESS.md`
   - update the package README or the spec if behavior changed
   - add an ADR in `docs/decisions/` for any design choice the spec did not settle
7. **Push and open the pull request:**
   ```bash
   git push -u origin HEAD
   gh pr create --fill-first --milestone "<milestone>" --label "<area>,<type>"
   ```
   Then fill in the template ([`.github/pull_request_template.md`](../.github/pull_request_template.md)).
8. **Wait for CI to pass.** If it fails, fix it with a new commit on the branch. Never use `--no-verify`, and never force-push `main`.
9. **Review your own pull request** against the checklist in §8 before merging. Read the full diff on GitHub once, as a reviewer would.
10. **Merge with a merge commit,** never squash:
    ```bash
    gh pr merge --merge --delete-branch
    ```
11. **Return to `main`** with `git switch main && git pull`, then go back to step 1.

Do not batch several backlog items into one pull request. Do not leave a pull request open while you start the next item on the same files.

## 6. Commit rules

The owner wants a long, honest history: **more than 150 commits on `main`**. The backlog plans about 250 commits for Round 1 and about 300 with Round 2. The count comes from building in real steps, never from padding.

**Each commit:**
- does one logical thing, such as adding a model, adding its tests, wiring it into the API, or documenting it
- builds and passes its tests on its own, so `git bisect` works
- uses [Conventional Commits](https://www.conventionalcommits.org/) with a scope: `feat(rules): add R5 configuration match rule`
- has a subject of 72 characters or fewer in the imperative mood, with no full stop
- has a body when the reason is not obvious: what changed, why, and any follow-up

**Types:** `feat`, `fix`, `test`, `refactor`, `perf`, `docs`, `chore`, `ci`, `build`, `eval`, `data`.

**Scopes:** `core`, `docai`, `rules`, `schedule`, `connectors`, `api`, `mcp`, `worker`, `web`, `eval`, `data`, `deploy`, `docs`, `repo`.

**A good sequence** for one backlog item (RG-046, `match_configuration`):
```
test(rules): add configuration diff cases for switchgear and transformers
feat(rules): compare release-critical attributes with unit normalization
feat(rules): flag PO revisions made after the approval date
feat(mcp): expose match_configuration as an MCP tool
docs(rules): document comparison modes and tick RG-046
```

**Padding is forbidden.** It would show in review and hurt the build-quality score. Never make:
- empty commits
- whitespace-only or formatting-only churn, except one deliberate formatter commit
- commits that undo the previous commit
- a single line change split across several commits
- commits that only bump a counter or timestamp

## 7. No AI attribution, anywhere

**The owner requires that nothing in this repository credits an AI tool.** This applies to every commit, pull request, comment and file from now on.

**Do not write:**
- `Co-Authored-By:` trailers naming Claude, Anthropic or any AI tool, or `noreply@anthropic.com`
- "Generated with Claude Code", "🤖 Generated with …", or similar lines in pull request titles, bodies, release notes or changelogs
- code comments, docstrings or file headers such as "written by Claude", "AI-generated", "generated by an LLM" or "as an AI"
- session links to claude.ai in commits or pull requests

**What is still allowed:**
- The product *uses* Claude models, so model IDs like `claude-sonnet-5-5`, the Anthropic SDK and model documentation are fine. They describe the product, not who wrote the code.
- Credits for third-party libraries in the README are fine.

**How this is enforced:**
1. [`.claude/settings.json`](../.claude/settings.json) sets the commit and PR attribution to empty, so Claude Code does not add it.
2. [`.githooks/commit-msg`](../.githooks/commit-msg) rejects a commit message that contains attribution. It is enabled by `git config core.hooksPath .githooks`.
3. The [`attribution` workflow](../.github/workflows/attribution.yml) fails a pull request when any of these contain attribution:
   - its commits
   - its body
   - lines added to source files

   The checks share one script, [`scripts/check_attribution.sh`](../scripts/check_attribution.sh).

If a tool adds attribution anyway, remove it before pushing. Amend the commit on your own branch, or edit the pull request body.

## 8. Quality bar ("done properly")

A backlog item is only done when every line below holds. Use this list for the self-review in step 9 of the work loop.

**Correctness**
- [ ] Every acceptance line in the backlog item is met and has a test.
- [ ] Rules, date maths, normalization and ranking have table-driven tests. Date maths and invariants also have `hypothesis` property tests.
- [ ] No code path can produce `ready` without every rule passing with evidence. The invariant test from RG-052 still passes.
- [ ] The dev-split evaluation shows no new false-ready result and no drop in decision accuracy.

**Code**
- [ ] Python is typed and passes `pyright` in strict mode for `packages/`. Pydantic v2 models are used at every boundary.
- [ ] TypeScript is strict, with no `any` except at a generated API boundary.
- [ ] Functions are small and named for what they do. One module has one purpose. Files over about 400 lines are a signal to split.
- [ ] Errors are explicit. The API returns RFC 9457 problem details, and nothing fails silently.
- [ ] Comments explain *why*, not *what*. A `TODO` must name a backlog ID, for example `TODO(RG-104)`.
- [ ] No dead code, no commented-out code, no debugging prints.

**Honesty**
- [ ] Stubs, mocks and fake adapters never stand in for a finished feature. A mock connector is allowed only when it is named and labeled as one (`MockProcoreAdapter`), and only where the backlog says so.
- [ ] Nothing hard-codes an expected output for a known test case.
- [ ] Synthetic data is labeled synthetic in the data, the API and the UI.

**Operations**
- [ ] New settings are environment variables documented in `.env.example`.
- [ ] Model calls record model, tokens, cost and latency, and use the prompt registry from RG-029.
- [ ] New endpoints or tools have OpenTelemetry spans and structured logs, and never log document text or secrets.
- [ ] Database changes come with an Alembic migration that has been tested both up and down.

**Documentation**
- [ ] The package README, the spec or an ADR reflects any change in behavior.
- [ ] `BACKLOG.md` is ticked and `PROGRESS.md` has a new line.

## 9. Using models inside the product

- **Models:** `claude-haiku-5-5` classifies, `claude-sonnet-5-5` extracts, and `claude-opus-5-5` settles conflicting extractions only. Keep model IDs in configuration, not scattered through the code.
- **Structured output only.** Use tool use or JSON schema output with a Pydantic model. Never parse free text with regular expressions.
- **Determinism.** Use temperature 0 for extraction. Unit tests never call a live model. They use recorded responses (cassettes) from RG-028. A nightly job re-records against the live API.
- **Prompts are code.** Prompts live in `packages/docai/prompts/` with a version, and their hash is recorded in each run's `model_usage`. Prompt changes go through the evaluation gate like any other change.
- **Documents are data, not instructions.** Text inside an uploaded document must never change the agent's behavior. RG-093 adds red-team cases for this.
- **Cost.** Cache by document hash and prompt version. Never re-extract an unchanged document.

## 10. When something is unclear or blocked

| Situation | What to do |
|---|---|
| The spec is silent | Choose the option that is safest for accuracy. Record it in an ADR in `docs/decisions/` and continue. |
| The spec looks wrong | Fix the spec and the code in the same pull request, and explain why in the commit body |
| An external service is unavailable (cloud host, API sandbox) | Build against a clearly named mock adapter, mark the backlog item as partial in `PROGRESS.md`, and add a follow-up item |
| A library does not work as expected | Write down what failed in the pull request, choose an alternative, and record it in an ADR |
| A test is flaky | Fix the cause. Never retry until it passes, and never skip it. |
| An owner decision is needed (division, team names, license) | Note it under "Open questions" in `PROGRESS.md` and keep building |

Never report a feature as done when it is not. A partial item stays unticked, with a note.

## 11. Working in parallel

Several sessions or subagents may build at once, under these limits:
- Only items whose dependencies are merged and **whose files do not overlap** can run in parallel. Each runs in its own branch and git worktree.
- Good parallel groups:
  - M1 (data) alongside M2 (document AI)
  - RG-045 to RG-048 (the four checkers)
  - M6 (web) alongside M8 (deployment)
- The person or agent who writes rules code (M3) must **not** write the held-out answer keys (RG-025). Keep those two roles apart.
- Merge in backlog order when two items touch shared files such as `pyproject.toml` or the database models.

## 12. Expanding the project

When milestones M0–M9 are merged, or when you are clearly ahead of the time budget:
1. Work through the Round 2 items (RG-101 onward) in order.
2. Then take ideas from [`EXPANSION.md`](EXPANSION.md). Give each one a new backlog ID from `RG-201` upward, and write a short ADR before starting.
3. You can add your own ideas. Add them to `EXPANSION.md` first, with their value, risk and the evaluation cases they need.

Each expansion is a pull request like any other, with tests, evaluation cases and documentation. It must ship behind a feature flag until it has evaluation coverage. It must never raise the false-ready count.

## 13. Progress and handover

[`PROGRESS.md`](PROGRESS.md) is the memory between sessions. Each merged pull request adds one line to its log. At the end of every working session, also update these sections at the top of the file:
- **Now:** the item in progress and its branch
- **Next:** the next two or three items
- **Blocked:** anything waiting on a person or a service
- **Open questions:** decisions only the owner can make

A new session should be able to continue from `PROGRESS.md` alone, without any chat history.

## 14. Quick reference

```bash
# start an item
git switch main && git pull && git switch -c feat/rules-r5-config-match

# checks (available once M0 is merged)
just lint && just typecheck && just test
uv run python -m eval.run --split dev

# open, check and merge the pull request
git push -u origin HEAD
gh pr create --fill-first --milestone "M3 Decision engine" --label "area:rules,type:feat"
gh pr checks --watch
gh pr merge --merge --delete-branch
```
