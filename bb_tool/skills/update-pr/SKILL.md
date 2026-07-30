---
name: update-pr
description: >
  Update an open Bitbucket Cloud pull request by id or URL — change the title,
  description, destination (base) branch, or draft state. Use when the user asks
  to "update PR <n>", "edit a pull request", "change the PR title/description",
  "retarget a PR", or "mark PR <n> ready / as draft" in a Bitbucket-hosted repo
  (origin remote on bitbucket.org). Partial update: only the fields you pass
  change; the rest are left as-is.
---

# Update a Bitbucket Pull Request

Engine: `${CLAUDE_PLUGIN_ROOT}/scripts/bb_update.py` (Python3 stdlib, no deps).

This is a **partial** update — only the fields passed as flags change; anything
omitted is untouched. It is an outward-facing change, so **confirm with the user
before the non-dry-run PUT.**

## Step 1 — Verify this is a Bitbucket repo

Run `git remote get-url origin`. Derive workspace + slug from it
(`git@bitbucket.org:<ws>/<slug>.git` or `https://bitbucket.org/<ws>/<slug>`).
If the host is not `bitbucket.org`, STOP and tell the user this plugin is
Bitbucket-only.

## Step 2 — Get the PR id and the fields to change

Ask for the PR (bare number or Bitbucket PR URL) and which fields to change.
If the user wants to see the current values first, run the `get-pr` skill.

Available fields:

- `--title "<new title>"` (≤ 80 chars)
- `--description-file <path>` — write the new body to a temp file (e.g.
  `/tmp/bb_pr_body.txt`) so newlines/quotes aren't mangled, then pass it
- `--dest "<branch>"` — retarget the destination (base) branch
- `--draft` / `--no-draft` — mark as draft / mark ready

At least one field flag is required.

## Step 3 — Confirm, then update

Show what will change and get explicit confirmation. Preview first with
`--dry-run`:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/bb_update.py" \
  --workspace "<ws>" --slug "<slug>" --pr-id "<id-or-url>" \
  [--title "<t>"] [--description-file <path>] [--dest "<branch>"] \
  [--draft | --no-draft] --dry-run
```

On confirmation, run the same command **without** `--dry-run`. The engine PUTs
the changed fields and prints the updated PR summary. Relay it to the user.

## Errors

- Non-Bitbucket origin → stop in Step 1.
- No field flags → engine exits 1 ("nothing to update").
- Engine exits 1 with a message on stderr. Surface it verbatim:
  - 401/403 → verify the API token has the `pullrequest:write` Bitbucket scope.
  - 404 → the PR id does not exist in this repo (or the token cannot see it).
  - 400 → the API rejected the change (e.g. an invalid destination branch).

## Credentials

Same as the other `bb_tool` skills — an Atlassian API token with the Bitbucket
**Pull requests: Write** scope, in `~/.config/bb_tool/config.toml` (keyed by
workspace) or via `BB_EMAIL` / `BB_API_TOKEN` env vars.
