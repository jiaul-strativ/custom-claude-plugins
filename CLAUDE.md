# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this repo is

A Claude Code **plugin marketplace** (`vaylo-claude-plugins`). The root
`.claude-plugin/marketplace.json` lists plugins; each plugin lives in its own
top-level directory with its own `.claude-plugin/plugin.json`. Currently one
plugin: `bb_tool` (Bitbucket tooling; PR creation today, more tools planned).

Adding a plugin = new top-level dir with a `plugin.json` + a new entry in
`marketplace.json`. `test_manifests.py` asserts the two stay in sync.

## Commands

Tests are stdlib `unittest`; `bb_pr.py` is imported by name, so **run from the
scripts dir** (or add it to `sys.path`):

```bash
cd bb_tool/scripts
python3 -m unittest                          # all tests
python3 -m unittest test_bb_pr               # one module
python3 -m unittest test_bb_pr.TestCreatePr  # one class
python3 -m unittest test_bb_pr.TestCreatePr.test_401_maps_to_prerror_mentioning_scope  # one test
```

Requires Python 3.11+ (`tomllib`). No pip deps — engine is stdlib only.

## Architecture: `bb_tool`

Two-layer split — an **orchestrator skill** (Claude follows it) and a
**standalone engine** (Claude shells out to it):

- `skills/create-pr/SKILL.md` — the orchestrator. Claude reads git state,
  derives workspace/slug, offers to commit + push, parses the branch, drafts
  title/body, then calls the engine. No secrets, no HTTP here.
- `scripts/bb_pr.py` — the engine. Resolves creds, POSTs the PR, prints the URL.
  Pure function-per-concern design so tests inject fakes: `derive_repo`,
  `load_config`, `build_payload`, `create_pr(..., urlopen=)` (urlopen is
  injectable — no network in tests), `parse_args`, `main`.

Data flow and every locked design decision live in `bb_tool/DESIGN.md` —
**read it before changing engine or skill behavior.** Key invariants that tests
enforce and must not regress:

- **Bitbucket-only.** `derive_repo` uses an anchored regex; non-`bitbucket.org`
  remotes (incl. `evil-bitbucket.org`) must raise `ValueError`.
- **Auth = Atlassian API token via HTTP Basic** (`base64(email:api_token)`) —
  not OAuth. Creds resolve config-file-first, then env fallback
  (`BB_EMAIL`/`BB_API_TOKEN`/`JIRA_BASE_URL`). Workspace/slug are **never**
  configured — always derived from `origin`.
- **`close_source_branch` defaults to true**; only `--no-close-source` disables.
- **Error mapping:** 401/403 → message naming the `pullrequest:write` scope;
  400 + "already exists" → surface existing PR, no duplicate. Both raise
  `PRError`, `main` returns exit 1.
- Body passed via `--body-file` (temp file), never inline, to avoid shell
  mangling newlines/quotes.
- Title ≤ 80 chars; draft PRs use the engine's native `--draft` flag, not a
  `[WIP] ` prefix. Body first line = bare ticket key (e.g. `VAY-2513`), never a
  full Jira URL.

Branch convention parsed by the skill: `<type>/<env>/<TICKET>` (e.g.
`feat/development/VAY-2513`) → base = `<env>`, ticket = `[A-Z]+-\d+`.

## Conventions

- Commits: Conventional Commits (`feat`/`fix`/`docs(scope)`, `!` for breaking) —
  see `git log`.
- `plugin.json` semver drives `/plugin update`; bump it on user-visible changes.
  A version bump touches three places in lockstep: `plugin.json` `version`, a new
  entry in the plugin's `CHANGELOG.md` (Keep a Changelog), and the plugin's row in
  the root `README.md` Plugins table.
- The skill delegates commit-message and PR-body drafting to any available
  `*-git-conventions` skill — don't inline that logic.
