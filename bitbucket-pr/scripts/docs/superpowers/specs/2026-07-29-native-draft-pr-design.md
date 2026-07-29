# Design: native draft support for `bitbucket-pr`

**Date:** 2026-07-29
**Status:** Approved design — ready for implementation plan

## Purpose

Replace the emulated draft mechanism (`[WIP] ` title prefix) in the
`bitbucket-pr` plugin with Bitbucket Cloud's **native `draft` field** on the
create-pull-request API. The engine gains a `--draft` flag that sets
`"draft": true` in the POST body; the orchestrator skill stops prepending
`[WIP] ` to the title.

This supersedes the locked decision in `bitbucket-pr/DESIGN.md` line 28
("Draft / WIP | Emulate via `[WIP]` title prefix (Bitbucket has no native
draft)"). Bitbucket Cloud's create-PR endpoint now accepts a `draft` boolean.

## Scope

**In scope**

- `draft` boolean added to the create-PR payload.
- `--draft` CLI flag on the engine (default off → `"draft": false`).
- Remove `[WIP] ` title-prefix logic from `SKILL.md`.
- Update `DESIGN.md` decision + data flow to reflect native draft.
- Bump `plugin.json` semver (user-visible behavior change).
- Unit tests covering payload with/without the flag.

**Out of scope (YAGNI, unchanged)**

- Reviewers / default-reviewer resolution.
- Setting PR `state` (OPEN/MERGED/DECLINED/SUPERSEDED) — read-only at create;
  cannot POST a merged/declined PR.
- Updating or merging existing PRs.

## Changes

### `scripts/bb_pr.py`

- `build_payload(source, dest, title, description, close_source=True, draft=False)`
  — add `"draft": draft` to the returned body.
- `parse_args` — add `p.add_argument("--draft", action="store_true", help="create the PR as a draft")`.
- `main` — pass `args.draft` into `build_payload`.

The `draft` key is always present in the payload (`false` when the flag is
absent), matching how `close_source_branch` is always sent.

### `skills/bitbucket-pr/SKILL.md`

- Remove the `[WIP] ` title-prefix instruction and its 80-char accounting note.
- When the user wants a draft PR, pass `--draft` to the engine instead.
- The 80-char title cap stays, but no longer needs to reserve room for `[WIP] `.

### `bitbucket-pr/DESIGN.md`

- Flip the "Draft / WIP" decision row to: native `draft` field via `--draft`.
- Update the data-flow block (remove the `[WIP]` prefix line; note `--draft`).
- Update the CLI-flags list to include `--draft`.

### `plugin.json`

- Bump `version` `0.2.0` → `0.3.0` (new user-visible flag + behavior change).

## Testing

Follow the existing stdlib `unittest` style (`test_bb_pr.py`, injected fakes,
no network):

- `build_payload(..., draft=True)` → payload has `"draft": true`.
- `build_payload(...)` default → payload has `"draft": false`.
- `parse_args(["--draft", ...])` → `args.draft is True`.
- `parse_args([...])` without flag → `args.draft is False`.
- `main` with `--draft --dry-run` prints a payload containing `"draft": true`
  (end-to-end wiring, no POST).

## Error handling

No new error paths. `draft` is a boolean the API accepts on create; existing
401/403 and 400-"already exists" mapping is unchanged.

## Invariants preserved

- Bitbucket-only remote check, config-first/env-fallback creds, derived
  workspace/slug, `close_source_branch` default true, body via `--body-file`,
  title ≤ 80 chars, bare ticket key on body line 1 — all unchanged.
