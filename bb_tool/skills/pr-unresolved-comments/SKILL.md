---
name: pr-unresolved-comments
description: >
  List the unresolved comments on a Bitbucket Cloud pull request by id or URL.
  Use when the user asks to "get PR comments", "show review comments", "list
  unresolved comments", or "what feedback is on PR <n>" in a Bitbucket-hosted
  repo (origin remote on bitbucket.org). Returns only real, open feedback —
  excludes deleted, resolved, and pending (unpublished draft) comments. Read-only.
---

# List unresolved Bitbucket PR comments

Engine: `${CLAUDE_PLUGIN_ROOT}/scripts/bb_comments.py` (Python3 stdlib, no deps).

Read-only — safe to run without confirmation. Returns only **unresolved**
comments: deleted, resolved, and pending (draft) comments are filtered out.

## Step 1 — Verify this is a Bitbucket repo

Run `git remote get-url origin`. Derive workspace + slug from it
(`git@bitbucket.org:<ws>/<slug>.git` or `https://bitbucket.org/<ws>/<slug>`).
If the host is not `bitbucket.org`, STOP and tell the user this plugin is
Bitbucket-only.

## Step 2 — Get the PR id

Ask the user for the PR if they have not given one. Accept a bare number
(e.g. `42`) or a full Bitbucket PR URL — the engine parses both via `--pr-id`.

## Step 3 — List the comments

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/bb_comments.py" \
  --workspace "<ws>" --slug "<slug>" --pr-id "<id-or-url>"
```

The engine paginates all comments, drops deleted/resolved/pending, and prints
one block per remaining comment: `#<id>  <author>  <path>:<line>` (or
`(general)`), the date, and the raw body. If none remain it prints
`no unresolved comments on PR <id>`. Relay the results to the user; group or
summarize by file if there are many.

Use `--dry-run` to preview the GET request without calling the API.

## Errors

- Non-Bitbucket origin → stop in Step 1.
- Engine exits 1 with a message on stderr. Surface it verbatim:
  - 401/403 → verify the API token has the `pullrequest:write` Bitbucket scope
    and the email is correct.
  - 404 → the PR id does not exist in this repo (or the token cannot see it).
  - Unparseable `--pr-id` → ask for a number or a Bitbucket PR URL.

## Credentials

Same as the other `bb_tool` skills — an Atlassian API token with the Bitbucket
**Pull requests: Write** scope, in `~/.config/bb_tool/config.toml` (keyed by
workspace) or via `BB_EMAIL` / `BB_API_TOKEN` env vars.
