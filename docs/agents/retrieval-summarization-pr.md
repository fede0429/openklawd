# PR: Add Orchestrator Retrieval + Summarization Plugin

Summary
- Adds a retrieval + extractive summarization plugin to the Orchestrator to reduce prompt token usage and improve relevance.
- Workflow: intent classifier -> vector DB retrieval (top_k) -> extractive summarizer -> inject snippets into prompt template -> model call.

Files (proposed)
- orchestration/retrieval.py  # retrieval adapter (stub) + config
- orchestration/summarizer.py  # extractive summarizer (simple impl)
- docs/architecture/retrieval.md  # design + config
- tests/test_retrieval_summarizer.py

Behaviour
- Default top_k = 3, summarizer max_sentences = 3.
- Policy-driven: uses workspace policy to limit token budget per call.

Why
- Reduces token cost, avoids model forgetting, supports scale.

Notes
- This is a PR draft; the actual implementation will include vector DB bindings (Milvus/FAISS) as optional.
