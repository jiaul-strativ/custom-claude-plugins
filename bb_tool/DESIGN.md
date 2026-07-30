# Design: `bb_tool` plugin

**Date:** 2026-06-17
**Status:** Approved design — ready for implementation plan

## Purpose

A Claude Code **plugin** that takes the current git branch, optionally commits
and pushes outstanding work, drafts a PR title and description from the
branch's commit history and diff, then creates a Bitbucket Cloud pull request
via the REST API. Replaces the GitHub-only `commit-push-pr` command (which uses
`gh`) for Bitbucket-hosted repos. Packaged for easy install and team sharing.

## Decisions (locked during brainstorming)

| Topic | Decision |
|-------|----------|
| Auth | Atlassian API token, HTTP Basic `email:api_token` |
| Token flow | No token-fetch step — API token used directly per request; user-level, no workspace admin needed |
| Deliverable | **Plugin** (skill + helper script), shared via a marketplace |
| Distribution | Local path during build; publish to a shared marketplace repo later |
| Workspace/slug | Auto-derived per-repo from `git remote get-url origin` |
| Config | User config file keyed by workspace (+ env-var fallback) — secrets never in the plugin |
| Base branch | Parse `<type>/<env>/<TICKET>` → base = `<env>`; **show and confirm**, allow override |
| Reviewers | **Not** included (avoids UUID config) |
| Jira ref in body | Bare ticket number (e.g. `VAY-2513`) on first line — parsed from branch; no full URL, no config read |
| Close source branch | Yes — `close_source_branch: true` |
| Draft / WIP | Native `draft` field via engine `--draft` flag (superseded `[WIP]` emulation — see docs/superpowers/specs/2026-07-29-native-draft-pr-design.md) |
| Drafting input | NON-merge commits only; title ≤ 80 chars; description = full PR template, no length cap |
| Engine impl | Python3 stdlib (`urllib` + `json`) — no pip deps, robust JSON body |

## Packaging & distribution

### Plugin layout
```
bb_tool/
├── .claude-plugin/
│   └── plugin.json            # name, semver version, description
├── skills/                    # one skill per action
│   ├── create-pr/SKILL.md     # orchestrator: create a PR
│   ├── decline-pr/SKILL.md    # orchestrator: decline a PR
│   ├── pr-unresolved-comments/SKILL.md  # orchestrator: list unresolved comments
│   ├── get-pr/SKILL.md        # orchestrator: show a PR
│   ├── update-pr/SKILL.md     # orchestrator: update a PR
│   ├── merge-pr/SKILL.md      # orchestrator: merge a PR
│   └── request-changes/SKILL.md  # orchestrator: request changes
├── scripts/
│   ├── bb_common.py           # shared core (derive_repo, load_config, build_request,
│   │                          #             parse_pr_id, get_paginated)
│   ├── bb_pr.py               # create-PR engine
│   ├── bb_decline.py          # decline-PR engine
│   ├── bb_comments.py         # PR-comments engine
│   ├── bb_get.py              # get-PR engine
│   ├── bb_update.py           # update-PR engine
│   ├── bb_merge.py            # merge-PR engine
│   └── bb_request_changes.py  # request-changes engine
├── CHANGELOG.md               # Keep a Changelog; tracks plugin.json semver
└── DESIGN.md                  # this spec, versioned with the code
```

**Multi-action architecture.** `bb_tool` hosts one skill + one engine script
per action. Shared plumbing — repo derivation, credential resolution, and
authenticated request construction (`build_request`) — lives in `bb_common.py`;
each engine imports it and keeps its own action-specific error mapping. This is
the base for future actions (get-pr, list-pr, ...). Action engines re-export the
common symbols (`bb_pr.PRError`, etc.) so callers/tests need only one import.

### Install (build phase — local path)
```
/plugin marketplace add <local-path-to-marketplace-or-plugin>
/plugin install bb_tool
```

### Publish later (team sharing)
Move the plugin into a shared marketplace git repo (e.g.
`vaylo-claude-plugins`) carrying `.claude-plugin/marketplace.json`. Teammates:
```
/plugin marketplace add <git-url>
/plugin install bb_tool
```
`plugin.json` semver drives `/plugin update`. The local-path layout is built so
this move is a copy, not a rewrite.

## Components

1. **`SKILL.md`** — orchestrator. Inspects git state, parses the branch,
   delegates title/body drafting to `strativ-git-conventions`, confirms the
   base branch, invokes the engine.
2. **`scripts/bb_pr.py`** — standalone Python3 stdlib engine. Resolves
   credentials, then POSTs the PR using Atlassian API-token Basic auth.
   No dependency on any app venv.
3. **`plugin.json`** — manifest: `name`, `version`, `description`.

## Configuration (secrets stay out of the plugin)

The plugin ships code only. Each user supplies credentials locally. The engine
reads, in priority order:

1. **User config file** — `~/.config/bb_tool/config.toml` (git-ignored, per user):
   ```toml
   jira_base_url = "https://<org>.atlassian.net/browse/"

   [workspaces.teammoresailing]
   email = "you@example.com"
   api_token = "..."
   ```
   Multi-workspace: one `[workspaces.X]` block per workspace.
2. **Env-var fallback** — `BB_EMAIL`, `BB_API_TOKEN`, `JIRA_BASE_URL`
   for single-workspace users who prefer not to keep a config file.

**Workspace + slug are never configured** — always derived per-repo from
`git remote get-url origin` (e.g.
`git@bitbucket.org:teammoresailing/tourbooker.git` → workspace
`teammoresailing`, slug `tourbooker`). The derived workspace selects which
`[workspaces.X]` creds to use. Non-Bitbucket remotes → abort early with a clear
message (this plugin is Bitbucket-only).

## Data flow

```
git state (current branch, unpushed commits, dirty tree)
   │
   ├─ derive workspace + slug from origin remote
   │     (non-Bitbucket → abort)
   ├─ dirty tree? → offer to commit (delegate strativ-git-conventions for message)
   ├─ push branch → origin (set upstream if missing)
   ├─ parse branch  <type>/<env>/<TICKET>
   │     base   = <env>      → SHOW + CONFIRM (user may override)
   │     ticket = VAY-####
   ├─ draft title + body via strativ-git-conventions
   │     (input = NON-merge commit log + diff against base)
   │     title ≤ 80 chars   |   description = full PR template (no cap)
   │     body  = bare ticket number line  +  full drafted description
   │     draft = pass --draft to engine if user flags a draft PR
   └─ scripts/bb_pr.py
         resolve creds for workspace (config file → env fallback)
         POST {api}/repositories/{ws}/{slug}/pullrequests
               Authorization: Basic base64(email:api_token)
         { title, source.branch.name, destination.branch.name,
           description, close_source_branch: true, draft: <bool> }
      → print PR web URL
```

## Drafting constraints (title & description)

- **Ignore merge commits.** Source commits with
  `git log --no-merges <base>..<branch>`. Merge commits
  (`Merge remote-tracking branch ...`) carry no feature intent and must not
  leak into the generated text.
- **Title:** max **80 characters** including any `[WIP] ` prefix. Re-draft
  tighter if exceeded.
- **Description:** **no length cap.** Use the full `strativ-git-conventions` PR
  template (What / Why / How / Verification / Risks & Follow-up). The **bare
  ticket number** (e.g. `VAY-2513`, from the branch parse) goes on the first
  line — not a full Jira URL, and the orchestrator does not read the config file
  to build one. Then the full description. Make it complete enough for a reviewer
  to understand the change — do not artificially shorten. (The earlier 255-char
  limit was a commit-message rule mistakenly applied to PR bodies.)

## Engine detail (`bb_pr.py`)

- **Auth:** HTTP Basic auth using Atlassian API token — `Authorization: Basic
  base64(email:api_token)`. No token-fetch step. The API token is created at
  https://id.atlassian.com/manage-profile/security/api-tokens with the Bitbucket
  **Pull requests: Write** scope. Any user can create one; no workspace admin
  required.
- **Create PR:** `POST https://api.bitbucket.org/2.0/repositories/{ws}/{slug}/pullrequests`,
  `Authorization: Basic <base64>`, JSON body.
- **CLI flags:** `--source`, `--dest`, `--title`, `--body-file`,
  `--workspace`, `--slug`, `--no-close-source`, `--draft`, `--dry-run`. Description passed via
  `--body-file` (temp file) to avoid shell escaping of newlines/quotes.
- **Exit codes:** non-zero on missing config, auth failure, or API error;
  prints a parsed error reason to stderr.

## Engine detail (`bb_decline.py`)

- **Decline PR:** `POST https://api.bitbucket.org/2.0/repositories/{ws}/{slug}/pullrequests/{id}/decline`,
  `Authorization: Basic <base64>`, **no body**. Sets the PR state to `DECLINED`
  (reversible — the PR can be re-opened). Same API token / `pullrequest:write`
  scope as create.
- **PR id input:** `--pr-id` accepts a bare number **or** a Bitbucket PR URL
  (`.../pull-requests/{id}`); `parse_pr_id` extracts the integer.
- **CLI flags:** `--workspace`, `--slug`, `--pr-id`, `--dry-run`.
- **Error mapping:** 401/403 → scope message; 404 → PR not found in repo;
  unparseable `--pr-id` → exit 1 with guidance. The orchestrator skill confirms
  the target PR with the user before the non-dry-run POST.

## Engine detail (`bb_comments.py`)

- **List comments:** `GET https://api.bitbucket.org/2.0/repositories/{ws}/{slug}/pullrequests/{id}/comments`,
  paginated — `get_paginated` follows `next` and concatenates every page's
  `values`. `q=deleted=false` + `pagelen=100` trim the payload server-side.
- **Unresolved-only filter (`keep_unresolved`):** client-side, keeps a comment
  only when `deleted` is falsy, `resolution is None`, and `pending` is falsy.
  Resolution/pending are filtered in Python because nested-null `q` filtering is
  unreliable.
- **Output:** readable blocks — `#id  author  <path:line | (general)>  date` and
  the raw body, indented. Empty result prints a "no unresolved comments" line.
- **Read-only:** the orchestrator skill runs it without a confirmation step.
- **Error mapping:** 401/403 → scope message; 404 → PR not found; unparseable
  `--pr-id` → exit 1.

## Engine detail (`bb_get.py`)

- **Get PR:** `GET https://api.bitbucket.org/2.0/repositories/{ws}/{slug}/pullrequests/{id}`.
- **Summary (`format_pr`):** state, draft flag, title, author,
  `source -> destination`, created/updated dates, reviewers with approval
  status, web URL, and description. Reviewer approval is derived from the PR's
  `participants` (role `REVIEWER` + `approved` bool) — the `reviewers` array has
  no approval flag.
- **Read-only:** run without confirmation.
- **Error mapping:** 401/403 → scope message; 404 → PR not found; unparseable
  `--pr-id` → exit 1.

## Engine detail (`bb_update.py`)

- **Update PR:** `PUT https://api.bitbucket.org/2.0/repositories/{ws}/{slug}/pullrequests/{id}`.
- **Partial update (`build_update_payload`):** sends only the fields passed as
  flags — `--title`, `--description-file`, `--dest` (→ `destination.branch.name`),
  and `--draft` / `--no-draft` (→ `draft` bool; default None = unchanged).
  Omitted fields are left as-is; no GET-then-merge. To inspect current values
  first, use `bb_get.py` / the get-pr skill.
- **At least one field required** — an empty payload exits 1 ("nothing to update").
- **Output:** the updated PR summary via `bb_get.format_pr` (imported).
- **Confirmation:** the orchestrator skill confirms before the non-dry-run PUT
  (outward-facing change).
- **Error mapping:** 401/403 → scope message; 404 → PR not found; 400 → API
  rejected the change (e.g. invalid destination branch).

## Engine detail (`bb_merge.py`)

- **Merge PR:** `POST https://api.bitbucket.org/2.0/repositories/{ws}/{slug}/pullrequests/{id}/merge`.
- **Payload (`build_merge_payload`):** `merge_strategy` (`merge_commit` default,
  `squash`, `fast_forward`); `close_source_branch` included only when
  `--close-source` / `--no-close-source` is passed (else omitted → the PR's
  existing setting applies).
- **Output:** the merged PR summary via `bb_get.format_pr` (state `MERGED`).
- **Confirmation:** merging writes to the destination branch and is hard to undo
  — the orchestrator skill confirms before the non-dry-run POST.
- **Error mapping:** 401/403 → scope message; 404 → PR not found; **409 → not
  mergeable** (merge conflicts or unmet merge checks).

## Engine detail (`bb_request_changes.py`)

- **Request changes:** `POST https://api.bitbucket.org/2.0/repositories/{ws}/{slug}/pullrequests/{id}/request-changes`,
  **no body**. Records the calling user's review status as `changes_requested`
  (a participant object is returned). Comments are separate — this only sets the
  status.
- **Output:** the resulting status and user.
- **Confirmation:** visible review action — the orchestrator skill confirms
  before the non-dry-run POST.
- **Error mapping:** 401/403 → scope message; 404 → PR not found.

## Engine detail (`bb_resolve_comment.py`)

- **Resolve comment:** `POST https://api.bitbucket.org/2.0/repositories/{ws}/{slug}/pullrequests/{id}/comments/{comment_id}/resolve`,
  **no body**. Response body is parsed when present, tolerated when empty (`{}`).
- **`--comment-id` is repeatable** (`action="append"`) — resolves several in one
  call, sequentially; the first failure stops the run (exit 1) with the already
  printed ids left resolved.
- **`parse_comment_id`** accepts `1234`, `#1234`, or a comment anchor URL
  (`...pull-requests/42#comment-1234`) — mirrors `parse_pr_id`'s two-form input.
- **Unresolve is out of scope** (the endpoint's `DELETE`) — not requested; add
  only when a real need appears.
- **Output:** `PR <id>: comment <cid> resolved` per id.
- **Confirmation:** reviewer-visible action — the orchestrator skill lists the
  comments (via `bb_comments.py`) and confirms before the non-dry-run POST.
- **Error mapping:** 401/403 → scope message; 404 → comment not found on that PR.

## Error handling

| Condition | Behavior |
|-----------|----------|
| origin remote not Bitbucket | Abort early — plugin is Bitbucket-only. |
| No creds for derived workspace | Fail; name the workspace and the config block / env vars expected. |
| 401/403 | Message: verify API token has `pullrequest:write` Bitbucket scope and email is correct. |
| Branch has no upstream | Skill pushes first before calling engine. |
| No commit diff vs base | Abort — nothing to open a PR for. |
| API 400 "already exists" | Surface the existing PR link; do not duplicate. |
| Branch not matching `<type>/<env>/<TICKET>` | Prompt user for base; skip Jira link. |

## Testing

- **Engine unit tests:** mock `urllib.request.urlopen`; assert Basic auth header,
  PR payload construction, config resolution (file vs env), flag parsing, and
  error mapping. No live calls.
- **Skill dry-run:** `--dry-run` prints the resolved payload and an equivalent
  curl command (`-u '<EMAIL>:<API_TOKEN>'`) without POSTing — for manual flow
  verification.

## Out of scope (YAGNI)

- Reviewers / default-reviewer resolution.
- Refresh-token or interactive OAuth flows.
- Updating or merging existing PRs.
- GitHub support (separate existing tooling).
- Auto-publishing the marketplace repo (manual move when ready).
