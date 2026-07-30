# vaylo-claude-plugins

Vaylo [Claude Code](https://claude.com/claude-code) plugin marketplace.

Install the marketplace once, then install any plugin from it.

## Install

```
/plugin marketplace add <git-url-or-local-path>
/plugin install bb_tool
```

`plugin.json` semver drives `/plugin update`.

## Plugins

| Plugin | Version | Description |
|--------|---------|-------------|
| [`bb_tool`](./bb_tool) | 0.11.0 | Bitbucket tooling — create/decline/show/update/merge PRs, request changes, and list or resolve PR comments via the REST API (more tools planned). |

---

## `bb_tool`

Bitbucket tooling — one skill + one engine per action, sharing a common core
(`scripts/bb_common.py`). Actions today:

- **`create-pr`** (`/bb_tool:create-pr`) — create a PR from the current branch.
- **`decline-pr`** (`/bb_tool:decline-pr`) — decline an open PR by id or URL.
- **`pr-unresolved-comments`** (`/bb_tool:pr-unresolved-comments`) — list unresolved comments on a PR.
- **`get-pr`** (`/bb_tool:get-pr`) — show a PR (state, reviewers, description).
- **`update-pr`** (`/bb_tool:update-pr`) — update a PR (title, description, base, draft).
- **`merge-pr`** (`/bb_tool:merge-pr`) — merge a PR (merge_commit / squash / fast_forward).
- **`request-changes`** (`/bb_tool:request-changes`) — mark a PR as changes-requested.
- **`resolve-pr-comment`** (`/bb_tool:resolve-pr-comment`) — resolve one or more PR comments.

More planned (list a author's PRs).

Takes the current git branch, optionally commits and pushes outstanding work,
drafts a PR title + description from the branch's non-merge commits and diff,
confirms the base branch, then creates a Bitbucket Cloud pull request via the
REST API. Bitbucket-only — for GitHub use existing `gh`-based tooling.

Trigger by asking Claude to "open a PR", "create a pull request", "raise a PR",
or "make a PR" in a Bitbucket-hosted repo.

### How it works

```
git state (current branch, unpushed commits, dirty tree)
  ├─ derive workspace + slug from origin remote  (non-Bitbucket → abort)
  ├─ dirty tree?      → offer to commit (delegates *-git-conventions for message)
  ├─ push branch      → origin (set upstream if missing)
  ├─ parse branch     <type>/<env>/<TICKET>  →  base = <env>, ticket = VAY-####
  │                   show base + confirm (user may override)
  ├─ draft title+body from non-merge log + diff vs base
  │                   title ≤ 80 chars  |  body = bare ticket line + PR template
  └─ scripts/bb_pr.py → POST pullrequest, print PR web URL
```

Branch format `<type>/<env>/<TICKET>` (e.g. `feat/development/VAY-2513`):
base branch = `<env>`, ticket = `[A-Z]+-\d+` segment. Non-matching branch →
prompts for base, skips Jira ref.

### Auth & config

Uses an Atlassian API token via HTTP Basic auth (`Authorization: Basic
base64(email:api_token)`). No OAuth, no token-fetch step. Any user can create a
token — no workspace admin needed.

**Create a token:** https://id.atlassian.com/manage-profile/security/api-tokens
→ **Create API token with scopes** → select **Bitbucket** → assign
**Pull requests: Write** (plus read).

Secrets stay out of the plugin. The engine reads, in priority order:

1. **User config file** — `~/.config/bb_tool/config.toml`:
   ```toml
   jira_base_url = "https://<org>.atlassian.net/browse/"

   [workspaces.<workspace>]
   email = "you@example.com"
   api_token = "..."
   ```
   One `[workspaces.X]` block per workspace. Workspace + slug are never
   configured — always derived from `git remote get-url origin`; the derived
   workspace selects which creds to use.

2. **Env-var fallback** — `BB_EMAIL`, `BB_API_TOKEN`, `JIRA_BASE_URL`
   (single-workspace users who prefer no config file).

### Engine (`scripts/bb_pr.py`)

Python3 stdlib only (`urllib` + `json`) — no pip deps, no venv.

```
python3 scripts/bb_pr.py \
  --source <branch> --dest <base> \
  --title <title> --body-file <path> \
  --workspace <ws> --slug <slug> [--draft] [--dry-run] [--no-close-source]
```

- `POST https://api.bitbucket.org/2.0/repositories/{ws}/{slug}/pullrequests`
- Body via `--body-file` (temp file) to avoid shell-mangling newlines/quotes.
- `close_source_branch: true` by default; `--no-close-source` opts out.
- `--draft` creates the PR as a native Bitbucket draft (no `[WIP]` title prefix).
- `--dry-run` prints the resolved payload + equivalent `curl` without POSTing.
- Non-zero exit on missing config / auth failure / API error; parsed reason to stderr.

### Engine (`scripts/bb_decline.py`)

Declines (rejects) an open PR — sets its state to `DECLINED` (reversible).

```
python3 scripts/bb_decline.py \
  --workspace <ws> --slug <slug> --pr-id <number-or-PR-URL> [--dry-run]
```

- `POST https://api.bitbucket.org/2.0/repositories/{ws}/{slug}/pullrequests/{id}/decline` (no body).
- `--pr-id` accepts a bare number or a Bitbucket PR URL.
- `--dry-run` prints the request without POSTing.
- 404 → PR not found in the repo; 401/403 → token scope/email.

### Engine (`scripts/bb_comments.py`)

Lists **unresolved** comments on a PR — excludes deleted, resolved, and pending
(draft) comments.

```
python3 scripts/bb_comments.py \
  --workspace <ws> --slug <slug> --pr-id <number-or-PR-URL> [--dry-run]
```

- `GET https://api.bitbucket.org/2.0/repositories/{ws}/{slug}/pullrequests/{id}/comments`,
  paginated (follows `next`); `q=deleted=false` trims server-side.
- Client-side filter keeps only comments with no `resolution`, not `deleted`,
  not `pending`.
- Prints one readable block per comment (`#id  author  path:line  date` + body).

### Engine (`scripts/bb_get.py`)

Shows a single PR.

```
python3 scripts/bb_get.py \
  --workspace <ws> --slug <slug> --pr-id <number-or-PR-URL> [--dry-run]
```

- `GET https://api.bitbucket.org/2.0/repositories/{ws}/{slug}/pullrequests/{id}`.
- Prints state, draft, author, `source -> destination`, dates, reviewers with
  approval status (from the PR's `participants`), web URL, and description.

### Engine (`scripts/bb_update.py`)

Partial update of a PR — only the passed fields change.

```
python3 scripts/bb_update.py \
  --workspace <ws> --slug <slug> --pr-id <number-or-PR-URL> \
  [--title <t>] [--description-file <path>] [--dest <branch>] \
  [--draft | --no-draft] [--dry-run]
```

- `PUT https://api.bitbucket.org/2.0/repositories/{ws}/{slug}/pullrequests/{id}`
  with only the provided fields (`destination` for `--dest`, `draft` bool).
- At least one field flag required, else exits 1.
- Prints the updated PR summary. Inspect current values first with `bb_get.py`.

### Engine (`scripts/bb_merge.py`)

Merges a PR into its destination branch.

```
python3 scripts/bb_merge.py \
  --workspace <ws> --slug <slug> --pr-id <number-or-PR-URL> \
  [--strategy merge_commit|squash|fast_forward] \
  [--close-source | --no-close-source] [--dry-run]
```

- `POST https://api.bitbucket.org/2.0/repositories/{ws}/{slug}/pullrequests/{id}/merge`.
- `--strategy` defaults to `merge_commit`. `--close-source` omitted → PR's setting.
- Prints the merged PR summary (state `MERGED`). 409 → not mergeable
  (conflicts / unmet checks).

### Engine (`scripts/bb_request_changes.py`)

Marks the calling user as requesting changes on a PR.

```
python3 scripts/bb_request_changes.py \
  --workspace <ws> --slug <slug> --pr-id <number-or-PR-URL> [--dry-run]
```

- `POST https://api.bitbucket.org/2.0/repositories/{ws}/{slug}/pullrequests/{id}/request-changes` (no body).
- Prints the resulting status (`changes_requested`). 404 → PR not found;
  401/403 → token scope/email.

### Errors

| Condition | Behavior |
|-----------|----------|
| origin not Bitbucket | abort early (Bitbucket-only) |
| no creds for derived workspace | fail, name the workspace + expected config/env |
| 401 / 403 | verify token has `pullrequest:write` scope and email is correct |
| no diff vs base | nothing to open a PR for → stop |
| API 400 "already exists" | surface existing PR link, no duplicate |

### Tests

```
python3 -m pytest bb_tool/scripts/
```

Engine unit tests mock `urllib.request.urlopen` — assert Basic auth header,
payload construction, config resolution (file vs env), flag parsing, error
mapping. No live calls.

See [`bb_tool/DESIGN.md`](./bb_tool/DESIGN.md) for full design rationale and
[`bb_tool/CHANGELOG.md`](./bb_tool/CHANGELOG.md) for the version history.

## Layout

```
.
├── .claude-plugin/
│   └── marketplace.json        # marketplace manifest
└── bb_tool/
    ├── .claude-plugin/plugin.json
    ├── skills/create-pr/SKILL.md       # orchestrator: create a PR
    ├── skills/decline-pr/SKILL.md      # orchestrator: decline a PR
    ├── skills/pr-unresolved-comments/SKILL.md  # orchestrator: list unresolved comments
    ├── skills/get-pr/SKILL.md          # orchestrator: show a PR
    ├── skills/update-pr/SKILL.md       # orchestrator: update a PR
    ├── skills/merge-pr/SKILL.md        # orchestrator: merge a PR
    ├── skills/request-changes/SKILL.md # orchestrator: request changes
    ├── scripts/bb_common.py            # shared core
    ├── scripts/bb_pr.py                # create-PR engine
    ├── scripts/bb_decline.py           # decline-PR engine
    ├── scripts/bb_comments.py          # PR-comments engine
    ├── scripts/bb_get.py               # get-PR engine
    ├── scripts/bb_update.py            # update-PR engine
    ├── scripts/bb_merge.py             # merge-PR engine
    ├── scripts/bb_request_changes.py   # request-changes engine
    ├── scripts/test_*.py               # unit tests
    ├── CHANGELOG.md
    └── DESIGN.md
```
