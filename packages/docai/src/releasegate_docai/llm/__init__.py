"""Language-model access for Document AI: routing, metering and record-and-replay.

Models read and extract here; they never decide a release (AGENTS.md §2). Every call goes
through :class:`releasegate_docai.llm.client.ModelClient`, which routes a task to its
model, asks for JSON that matches a schema, meters tokens, cost and latency into a
``ModelUsage`` record, and replays recorded responses so tests never reach the live API.
"""
