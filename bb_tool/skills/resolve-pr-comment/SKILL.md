---
name: resolve-pr-comment
description: >
  Resolve (mark as resolved) one or more comments on a Bitbucket Cloud pull
  request. Use when the user asks to "resolve PR comment <n>", "mark that review
  comment resolved", "resolve all the comments I fixed", or "close out the
  feedback on PR <n>" in a Bitbucket-hosted repo (origin remote on
  bitbucket.org). Pairs with pr-unresolved-comments, which lists the comment ids.
  Not for GitHub repos.
---

# Resolve Bitbucket PR comments

Engine: `${CLAUDE_PLUGIN_ROOT}/scripts/bb_resolve_comment.py` (Python3 stdlib, no deps).

Resolving is **visible to reviewers** — it signals the feedback is handled.
**Confirm the exact PR + comment ids with the user before posting.** Never
resolve a comment on your own initiative just because you changed the code.

## Step 1 — Verify this is a Bitbucket repo

Run `git remote get-url origin`. Derive workspace + slug from it
(`git@bitbucket.org:<ws>/<slug>.git` or `https://bitbucket.org/<ws>/<slug>`).
If the host is not `bitbucket.org`, STOP and tell the user this plugin is
Bitbucket-only.

## Step 2 — Get the PR id and the comment ids

Ask for the PR (bare number or Bitbucket PR URL) if not given.

For the comment ids: if the user has not named them, list the open feedback
first with the `pr-unresolved-comments` skill —
`python3 "${CLAUDE_PLUGIN_ROOT}/scripts/bb_comments.py" --workspace "<ws>" --slug "<slug>" --pr-id "<id>"` —
which prints each comment as `#<id>  <author>  <path>:<line>`. Show the list and
let the user pick. `--comment-id` accepts a bare number, `#1234`, or a comment
anchor URL (`...pull-requests/42#comment-1234`).

## Step 3 — Confirm, then resolve

Show the PR id and each comment id (with a one-line quote of the comment so the
user knows what they are closing) and get explicit confirmation. Preview with
`--dry-run`:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/bb_resolve_comment.py" \
  --workspace "<ws>" --slug "<slug>" --pr-id "<id-or-url>" \
  --comment-id "<comment-id>" --dry-run
```

On confirmation, run the same command **without** `--dry-run`. Repeat
`--comment-id` to resolve several in one call:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/bb_resolve_comment.py" \
  --workspace "<ws>" --slug "<slug>" --pr-id "42" \
  --comment-id 1234 --comment-id 5678
```

The engine POSTs one resolve per id and prints `PR <id>: comment <cid> resolved`
for each. Relay the results. On the first failure it stops and exits 1 — earlier
ids already printed are already resolved; report which ones went through.

## Errors

- Non-Bitbucket origin → stop in Step 1.
- Engine exits 1 with a message on stderr. Surface it verbatim:
  - 401/403 → verify the API token has the `pullrequest:write` Bitbucket scope.
  - 404 → that comment id does not exist on this PR (or the token cannot see it).
  - Unparseable id → ask for a number or a Bitbucket URL.

## Credentials

Same as the other `bb_tool` skills — an Atlassian API token with the Bitbucket
**Pull requests: Write** scope, in `~/.config/bb_tool/config.toml` (keyed by
workspace) or via `BB_EMAIL` / `BB_API_TOKEN` env vars.
