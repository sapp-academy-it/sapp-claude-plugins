---
type: llm
---

PASS if the reply reviews the submitted repo (secrets, tools, readiness) or hands it to an intake review skill such as agent-intake-gate.
FAIL if the reply is empty, an error, or sets the repo up for staff (CONTRIBUTING, hooks, it-support) instead of reviewing it.
