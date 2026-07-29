---
name: bitbucket-pr
description: >
  Create a Bitbucket Cloud pull request from the current git branch. Use when the
  user asks to "open a PR", "create a pull request", "raise a PR", or "make a PR"
  in a Bitbucket-hosted repo (origin remote on bitbucket.org). Optionally commits
  and pushes outstanding work first, drafts the title and description from the
  branch's non-merge commits and diff, confirms the base branch, then creates the
  PR via the REST API. Not for GitHub repos (use commit-push-pr there).
---

# Create a Bitbucket Pull Request

Engine: `${CLAUDE_PLUGIN_ROOT}/scripts/bb_pr.py` (Python3 stdlib, no deps).

## Step 1 — Verify this is a Bitbucket repo

Run `git remote get-url origin`. Derive workspace + slug from it
(`git@bitbucket.org:<ws>/<slug>.git` or `https://bitbucket.org/<ws>/<slug>`).
If the host is not `bitbucket.org`, STOP and tell the user this plugin is
Bitbucket-only.

## Step 2 — Inspect git state

Run `git status --porcelain`, `git branch --show-current`, and
`git rev-list --count @{u}..HEAD` (tolerate no upstream).

- **Dirty tree?** Offer to commit. If the user agrees, invoke any available
  `*-git-conventions` skill to draft a commit message for the diff, and share the list of files that
  need to staged
  then `git add -A && git commit`.
- **No upstream or unpushed commits?** Push:
  `git push -u origin <current-branch>`.

## Step 3 — Parse the branch and confirm the base

Branch format is `<type>/<env>/<TICKET>` (e.g. `feat/development/VAY-2513`).

- Base branch = `<env>` (e.g. `development`).
- Ticket = the `VAY-####` segment (regex `[A-Z]+-\d+`).

**Show the derived base branch and ask the user to confirm or override.**
If the branch does not match the pattern, ask the user for the base branch and
skip the Jira link.

## Step 4 — Draft title and body

Source material: `git log --no-merges <base>..<current-branch>` and
`git diff <base>..<current-branch>`. **Ignore merge commits.**

Invoke `strativ-git-conventions` for:

- a **title** (imperative, SEP-011 subject style), and
- a **full PR description** following the skill's PR template (What / Why /
  How / Verification / Risks & Follow-up), written for a reviewer who hasn't
  seen the ticket. Trivial PRs may collapse to a single **What** sentence.

Then assemble:

- **Title** ≤ **80 chars**. Re-draft tighter if over. Do NOT add a `[WIP] `
  prefix — draft PRs use the engine's `--draft` flag (see Step 5), not the title.
- **Body** — no length cap. Put the bare ticket number on the first line
  (just the key, e.g. `VAY-2513`, taken from the branch parse in Step 3 — when a
  ticket was parsed), a blank line, then the full description. Do NOT read the
  config file and do NOT build a full Jira URL; the bare ticket number is enough.
  Make it complete enough that a reviewer understands what changed and why — do
  not artificially shorten.

Write the final body to a temp file (e.g. `/tmp/bb_pr_body.txt`) so newlines and
quotes are not mangled by the shell.

## Step 5 — Preview with --dry-run, then create

First show the user the resolved payload:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/bb_pr.py" \
  --source "<current-branch>" --dest "<confirmed-base>" \
  --title "<title>" --body-file /tmp/bb_pr_body.txt \
  --workspace "<ws>" --slug "<slug>" --dry-run
```

On user confirmation, run the same command **without** `--dry-run`. The engine
resolves creds (`~/.config/bitbucket-pr/config.toml` → env fallback), POSTs the
PR using Atlassian API-token Basic auth, and prints the PR web URL. Relay that
URL to the user.

> The source branch is closed on merge by default. Pass `--no-close-source` to
> opt out if the branch should be kept after merging.

> To open the PR as a **draft**, add `--draft` to the create command (works with
> `--dry-run` too). Draft is Bitbucket's native state — no `[WIP] ` title prefix.

## Errors

- Non-Bitbucket origin → stop in Step 1.
- Engine exits 1 with a message on stderr (missing creds / auth failure / API
  error / "already exists"). Surface the message verbatim; for "already exists",
  share the existing PR link rather than retrying.
- No diff vs. base → nothing to open a PR for; stop.
- 401/403 → verify the API token has the `pullrequest:write` Bitbucket scope and
  the email is correct.

## First-time setup (tell the user if creds are missing)

Create an Atlassian API token with scopes at
https://id.atlassian.com/manage-profile/security/api-tokens → **Create API token
with scopes** → name it, set an expiry, select **Bitbucket**, assign the
**Pull requests: Write** scope (plus read). Authenticate with your account email
and the token.

Create `~/.config/bitbucket-pr/config.toml`:

```toml
jira_base_url = "https://<org>.atlassian.net/browse/"

[workspaces.<workspace>]
email = "you@example.com"
api_token = "..."
```

Alternatively set `BB_EMAIL` / `BB_API_TOKEN` / `JIRA_BASE_URL` env vars (no
config file needed for single-workspace users).
