---
name: decline-pr
description: >
  Decline (reject) an open Bitbucket Cloud pull request by id or URL. Use when
  the user asks to "decline a PR", "reject a pull request", "close a PR without
  merging", or "decline PR <n>" in a Bitbucket-hosted repo (origin remote on
  bitbucket.org). Resolves the repo from the origin remote, confirms the target
  PR with the user, then declines it via the REST API. Not for GitHub repos.
---

# Decline a Bitbucket Pull Request

Engine: `${CLAUDE_PLUGIN_ROOT}/scripts/bb_decline.py` (Python3 stdlib, no deps).

Declining sets the PR state to `DECLINED`. It is reversible (the PR can be
re-opened in Bitbucket), but it is a visible, outward-facing state change —
**always confirm the exact PR with the user before declining.**

## Step 1 — Verify this is a Bitbucket repo

Run `git remote get-url origin`. Derive workspace + slug from it
(`git@bitbucket.org:<ws>/<slug>.git` or `https://bitbucket.org/<ws>/<slug>`).
If the host is not `bitbucket.org`, STOP and tell the user this plugin is
Bitbucket-only.

## Step 2 — Get the PR id

Ask the user for the PR to decline if they have not already given one. Accept
either a bare number (e.g. `42`) or a full Bitbucket PR URL
(`https://bitbucket.org/<ws>/<slug>/pull-requests/42`) — the engine parses both
via `--pr-id`.

## Step 3 — Confirm, then decline

Show the user exactly what will be declined (workspace/slug + PR id) and get an
explicit confirmation. Preview first with `--dry-run`:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/bb_decline.py" \
  --workspace "<ws>" --slug "<slug>" --pr-id "<id-or-url>" --dry-run
```

On confirmation, run the same command **without** `--dry-run`. The engine
resolves creds (`~/.config/bb_tool/config.toml` → env fallback), POSTs the
decline using Atlassian API-token Basic auth, and prints the resulting PR state
(`DECLINED`) and URL. Relay that to the user.

## Errors

- Non-Bitbucket origin → stop in Step 1.
- Engine exits 1 with a message on stderr. Surface it verbatim:
  - 401/403 → verify the API token has the `pullrequest:write` Bitbucket scope
    and the email is correct.
  - 404 → the PR id does not exist in this repo (or the token cannot see it);
    re-check the id.
  - Unparseable `--pr-id` → ask the user for a number or a Bitbucket PR URL.

## Credentials

Same as the `create-pr` skill — an Atlassian API token with the Bitbucket
**Pull requests: Write** scope, in `~/.config/bb_tool/config.toml` (keyed by
workspace) or via `BB_EMAIL` / `BB_API_TOKEN` env vars.
