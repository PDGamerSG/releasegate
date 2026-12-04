# Prompts

Every prompt ReleaseGate sends to a model lives here, one Markdown file per prompt, named `<id>.md`. The YAML front matter carries the metadata and the body is the system prompt:

```markdown
---
id: classify
version: 1
task: classify          # classify, extract or adjudicate; picks the model
description: Decide which kind of project document a file is.
effort: low             # optional: low, medium or high
max_tokens: 1024        # optional
---
You classify construction project documents...
```

`prompts.lock` records the sha256 of every released version and is never edited by hand. To change a prompt:

1. Edit the file and raise `version` by one.
2. Run `uv run python -m releasegate_docai.llm.prompts lock` to add the new version to the lock.
3. Re-record the affected cassettes with `RG_LLM_MODE=record`, and run the evaluation on the dev split (AGENTS.md §3).

`uv run python -m releasegate_docai.llm.prompts check` fails, and so does CI, when a released version's file has changed, a version went backwards, or a prompt is not locked. Every model call records the prompt's id, version and hash in its `ModelUsage`.

Prompts hold instructions only. Document text goes in the user message, so a prompt never contains client data.
