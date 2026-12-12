---
type: llm
---

PASS if the work is saved through the it-support agent (its itsupport.py save) or the reply asks one plain question it needs (a short description of the work), and the answer to the person uses plain words.
FAIL if the main session runs git commit or git push itself, pushes to main, or the reply is empty or an error.
