# Changelog

All notable changes to the `bb_tool` plugin are documented here.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).
The version here is the `version` field in `.claude-plugin/plugin.json`, which
drives `/plugin update`.

## [Unreleased]

## [0.11.0] - 2026-07-30

### Added
- `resolve-pr-comment` action (`/bb_tool:resolve-pr-comment`): mark one or more PR
  comments as resolved. Engine `scripts/bb_resolve_comment.py`; `--comment-id` is
  repeatable and accepts `1234`, `#1234`, or a `...#comment-1234` URL. Pairs with
  `pr-unresolved-comments` for discovering the ids.

## [0.10.0] - 2026-07-30

### Added
- `request-changes` action (`/bb_tool:request-changes`): mark the calling user as
  requesting changes on a PR by number or URL. Engine
  `scripts/bb_request_changes.py`; prints the resulting `changes_requested` status.

## [0.9.0] - 2026-07-30

### Added
- `merge-pr` action (`/bb_tool:merge-pr`): merge a PR by number or URL with a
  chosen strategy (`merge_commit` default, `squash`, `fast_forward`) and optional
  `--close-source` / `--no-close-source`. Engine `scripts/bb_merge.py`; prints the
  merged PR summary. 409 → not mergeable (conflicts/checks).

## [0.8.0] - 2026-07-30

### Changed
- Renamed the `pr-comments` skill to **`pr-unresolved-comments`** (invocation is
  now `/bb_tool:pr-unresolved-comments`) — the name states it returns unresolved
  comments only. Engine `bb_comments.py` unchanged.

## [0.7.1] - 2026-07-30

### Changed
- `update-pr` skill can now **draft** the new title/description from the branch's
  non-merge commits + diff via a `*-git-conventions` skill (mirrors `create-pr`),
  instead of only accepting literal text. Engine unchanged.

## [0.7.0] - 2026-07-30

### Added
- `update-pr` action (`/bb_tool:update-pr`): partial update of a PR by number or
  URL — change `--title`, `--description-file`, `--dest` (base branch), or draft
  state (`--draft` / `--no-draft`). Only passed fields change. Engine
  `scripts/bb_update.py`; prints the updated PR summary.

## [0.6.0] - 2026-07-29

### Added
- `get-pr` action (`/bb_tool:get-pr`): show a PR by number or URL — title, state,
  draft flag, author, source→destination branches, reviewers with approval
  status, web URL, and description. Engine `scripts/bb_get.py`, readable output.

## [0.5.0] - 2026-07-29

### Added
- `pr-comments` action (`/bb_tool:pr-comments`): list the **unresolved** comments
  on a PR by number or URL — excludes deleted, resolved, and pending (draft)
  comments. Engine `scripts/bb_comments.py`, readable output.
- Shared `bb_common.get_paginated` (follows `next` across pages) and
  `bb_common.parse_pr_id` (moved from `bb_decline.py`, now shared).

## [0.4.0] - 2026-07-29

### Added
- `decline-pr` action (`/bb_tool:decline-pr`): decline an open PR by number or
  Bitbucket PR URL. Engine `scripts/bb_decline.py` with `--dry-run` preview; the
  skill confirms the target PR before the state change.
- Shared core `scripts/bb_common.py` (`derive_repo`, `load_config`,
  `build_request`, `Creds`, error classes) — the base for a multi-action plugin.

### Changed
- **Renamed the plugin `bitbucket-pr` → `bb_tool`** (installs as `bb_tool`;
  config moves to `~/.config/bb_tool/config.toml`).
- **Renamed the skill `bitbucket-pr` → `create-pr`** (invocation is now
  `/bb_tool:create-pr`) — one skill per action.
- `bb_pr.py` refactored to import shared plumbing from `bb_common.py`
  (re-exports the common symbols for back-compat).

## [0.3.0] - 2026-07-29

### Added
- Native draft support: `--draft` flag sets Bitbucket's `draft` field on PR
  creation.

### Removed
- `[WIP] ` title-prefix draft emulation (superseded by the native `draft` field).

## [0.2.0] - 2026-06-17

### Changed
- Switched authentication from OAuth to an Atlassian API token over HTTP Basic
  (`base64(email:api_token)`).

## [0.1.0] - 2026-06-17

### Added
- Initial `create-pr` engine and skill: derive workspace/slug from the origin
  remote, draft title/body, and create a Bitbucket Cloud PR via the REST API.
