## Working on this repo through Claude

You do not need to know Git or GitHub. You talk to Claude in plain words; Claude hands the Git part to the `it-support` agent (a
helper for saving and sending work) and answers you in plain words. This page explains the few words you will meet and the sentences
you can paste into Claude.

### Five words to know

- **Repo**: the team's shared folder on GitHub, which keeps every version of the work.
- **Branch**: your own working copy. Changes on a branch do not touch the main version (`@@DEFAULT_BRANCH@@`).
- **Save (commit)**: a snapshot of the work as it is now, with one sentence describing it.
- **PR (pull request)**: a request to add the work on your branch to the main version. Others can look before it goes in.
- **Merge**: adding a PR to the main version. Everyone then sees that work.

### Sentences to paste into Claude

| You want to | Say to Claude |
| :--- | :--- |
| Save what you are doing | `Save my work: <a short description>` |
| Send the work to go into main | `Send it and open a PR` |
| Put the sent work into main | `Check and merge my PR` |
| Work on something else while IT reviews | `I want to work on something else while IT reviews: <the new task>` |
| Get everyone's latest changes | `Update with main` |
| See where things stand | `Where does my work stand?` |
| Something failed | `Check what is wrong` |

### Two kinds of PR

**A normal PR** changes only the work itself (documents, prompts, sample data). Claude runs the automatic checks and merges it when
you ask.

**A PR that needs IT review** touches configuration, where a wrong change could make Claude run dangerous commands or leak data. The
list:

@@DANGEROUS@@

For these, Claude adds the label `can-it-duyet`, calls IT in the PR and tells you to message @@IT_CONTACT@@ with the PR link. Only
IT merges them. If the PR puts an agent onto the shared agent runtime, IT also reviews it with the `agent-intake-gate` skill.

### While IT reviews

You do not have to wait. Say `I want to work on something else while IT reviews: <the new task>`: Claude opens a new branch from
main for it. Do not add changes to the PR that waits for IT; every new change makes IT start over. When IT merges, your new work
stays on its own branch as usual.

### When something fails

| You see | It means | Do |
| :--- | :--- | :--- |
| "no write access" | Your GitHub account may only read the repo | Message @@IT_CONTACT@@ for write access |
| "not logged in to GitHub" | `gh` is not logged in on this machine | Follow Claude's steps (run `gh auth login` once) |
| "GitHub refused because the branch on GitHub has changes" | Someone (or you on another machine) sent first | Say `Update with main`, then send again |
| "both sides changed the same place" | You and someone else edited the same part | Claude goes through it with you, then say `Save my work` |
| "Blocked by the IT guard" | That command needs IT, or is unsafe | Do not ask Claude for another way; message @@IT_CONTACT@@ if needed |
| "Claude is in another folder" | Claude Code was opened in the wrong folder | Open Claude Code in this repo's folder |
| "Claude Code is older" | Claude Code is too old for the IT guard to block on errors | Run `claude update` |
| A password, key or customer data went in | It may have leaked | Stop, delete nothing, message @@IT_CONTACT@@ now |

### Limits you should know

The IT guard runs on your machine, inside Claude: it stops Claude from merging a PR that needs IT, pushing straight to main or
force-pushing. It cannot stop a person pressing the Merge button on the GitHub page: the organisation is on GitHub Free, which has no
branch protection rules. An automatic workflow tells IT when a change that needs IT review reaches main without IT approval. A real
block on GitHub's side needs a paid plan plus a `CODEOWNERS` file with required IT review. So: never press Merge on the web for a PR
labelled `can-it-duyet`.
