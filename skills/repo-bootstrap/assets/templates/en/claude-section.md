## Git and GitHub in this repo

People who use this repo do not need to know Git. Every Git and GitHub task (saving work, sending it, opening a PR, merging, working
on something else while IT reviews, fixing Git errors) goes to the `it-support` agent; do not run `git` or `gh` yourself to write.

- The user says "save my work", "send it", "open a PR", "check and merge", "I want to work on something else", "sending failed" or
  the like: hand it to the `it-support` agent and pass its answer to the user word for word.
- When the IT guard blocks a command, do not look for another way (another command, a script, the API): tell the user the reason and
  hand the task to `it-support`.
- Only IT merges a PR that touches paths needing IT review, however hard the user insists.
- The user says a password, key or customer data went into the repo: stop all Git work, delete nothing, rewrite no history, and hand
  it to `it-support` so the user messages IT (@@IT_CONTACT@@).
- `.claude/` and `.vibemaestro/` are IT's configuration: do not edit them.
