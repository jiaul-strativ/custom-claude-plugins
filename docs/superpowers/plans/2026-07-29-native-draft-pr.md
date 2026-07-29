# Native Draft PR Support Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace the `[WIP] ` title-prefix draft emulation with Bitbucket Cloud's native `draft` field, exposed via a `--draft` engine flag.

**Architecture:** Add a `draft` boolean to `build_payload` (always emitted, like `close_source_branch`), a `--draft` store_true flag in `parse_args`, and wire `args.draft` through `main`. Then update the orchestrator skill to pass `--draft` instead of prefixing `[WIP] `, and update the two design docs + plugin semver.

**Tech Stack:** Python 3.11+ stdlib only (`argparse`, `json`, `urllib`, `tomllib`). Tests are stdlib `unittest`.

## Global Constraints

- **Python 3.11+**, stdlib only — no pip deps.
- **Run tests from the scripts dir:** `cd bitbucket-pr/scripts && python3 -m unittest`. `bb_pr.py` is imported by name.
- `draft` key is **always present** in the payload (`false` when flag absent), matching `close_source_branch`.
- Commits: Conventional Commits. **No `Co-Authored-By` trailer.**
- Do NOT regress existing invariants: Bitbucket-only remote check, config-first/env-fallback creds, derived workspace/slug, `close_source_branch` default true, body via `--body-file`, title ≤ 80 chars.

## File Structure

- Modify: `bitbucket-pr/scripts/bb_pr.py` — `build_payload`, `parse_args`, `main`.
- Modify: `bitbucket-pr/scripts/test_bb_pr.py` — new draft assertions.
- Modify: `bitbucket-pr/skills/bitbucket-pr/SKILL.md` — drop `[WIP]`, use `--draft`.
- Modify: `bitbucket-pr/DESIGN.md` — decision row, data flow, CLI-flags list.
- Modify: `bitbucket-pr/.claude-plugin/plugin.json` — version bump.

---

### Task 1: Engine — `draft` in payload + `--draft` flag + wiring

**Files:**
- Modify: `bitbucket-pr/scripts/bb_pr.py` (`build_payload` line 70-78, `parse_args` line 114-124, `main` line 137-158)
- Test: `bitbucket-pr/scripts/test_bb_pr.py`

**Interfaces:**
- Consumes: nothing new.
- Produces:
  - `build_payload(source, dest, title, description, close_source=True, draft=False)` → dict now includes key `"draft": bool`.
  - `parse_args(argv)` namespace now has attribute `draft: bool` (default `False`).
  - `main` passes `args.draft` as the `draft=` argument to `build_payload`.

- [ ] **Step 1: Write the failing tests**

Add to `class TestBuildPayload` in `test_bb_pr.py`:

```python
    def test_draft_defaults_false(self):
        p = bb_pr.build_payload("feat/development/VAY-1", "development", "T", "B")
        self.assertFalse(p["draft"])

    def test_draft_true_when_set(self):
        p = bb_pr.build_payload(
            "feat/development/VAY-1", "development", "T", "B", draft=True
        )
        self.assertTrue(p["draft"])
```

Add to `class TestParseArgs`:

```python
    def test_draft_defaults_false(self):
        ns = bb_pr.parse_args(self._base_args() + ["--dry-run"])
        self.assertFalse(ns.draft)

    def test_draft_flag_sets_true(self):
        ns = bb_pr.parse_args(self._base_args() + ["--draft", "--dry-run"])
        self.assertTrue(ns.draft)
```

Add to `class TestMain`:

```python
    def test_dry_run_draft_appears_in_payload(self):
        d = tempfile.mkdtemp()
        body = Path(d) / "b.txt"
        body.write_text("desc body")
        buf = io.StringIO()
        with mock.patch("sys.stdout", buf):
            rc = bb_pr.main(self._args(body, ["--draft", "--dry-run"]))
        self.assertEqual(rc, 0)
        self.assertIn('"draft": true', buf.getvalue())
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd bitbucket-pr/scripts && python3 -m unittest test_bb_pr -v`
Expected: FAIL — `KeyError: 'draft'` in build_payload tests; `AttributeError: 'Namespace' object has no attribute 'draft'` in parse_args/main tests.

- [ ] **Step 3: Implement `draft` in `build_payload`**

Change the signature and body of `build_payload` (currently line 70):

```python
def build_payload(source, dest, title, description, close_source=True, draft=False):
    """Build the Bitbucket pullrequests POST body."""
    return {
        "title": title,
        "source": {"branch": {"name": source}},
        "destination": {"branch": {"name": dest}},
        "description": description,
        "close_source_branch": close_source,
        "draft": draft,
    }
```

- [ ] **Step 4: Add the `--draft` flag in `parse_args`**

Add after the `--no-close-source` argument (currently line 122):

```python
    p.add_argument("--draft", action="store_true", help="create the PR as a draft")
```

- [ ] **Step 5: Wire `args.draft` through `main`**

Change the `build_payload` call in `main` (currently line 140-142) to:

```python
    payload = build_payload(
        args.source, args.dest, args.title, description,
        not args.no_close_source, args.draft,
    )
```

- [ ] **Step 6: Run tests to verify they pass**

Run: `cd bitbucket-pr/scripts && python3 -m unittest -v`
Expected: PASS — all tests (new + existing) green.

- [ ] **Step 7: Commit**

```bash
git add bitbucket-pr/scripts/bb_pr.py bitbucket-pr/scripts/test_bb_pr.py
git commit -m "feat(bb_pr): add native --draft flag

Emit a draft boolean in the PR payload (always present, default false)
and add a --draft store_true flag, replacing [WIP]-prefix emulation."
```

---

### Task 2: Skill — use `--draft`, drop `[WIP]` prefix

**Files:**
- Modify: `bitbucket-pr/skills/bitbucket-pr/SKILL.md` (lines 60-61 title note; Step 5 command block lines 76-89)

**Interfaces:**
- Consumes: `--draft` flag from Task 1.
- Produces: nothing code-facing (doc change).

- [ ] **Step 1: Replace the title `[WIP]` note**

Replace lines 60-61:

```markdown
- **Title** ≤ **80 chars** including any `[WIP] ` prefix. If the user wants a
  draft/WIP PR, prepend `[WIP] ` (it counts toward 80). Re-draft tighter if over.
```

with:

```markdown
- **Title** ≤ **80 chars**. Re-draft tighter if over. Do NOT add a `[WIP] `
  prefix — draft PRs use the engine's `--draft` flag (see Step 5), not the title.
```

- [ ] **Step 2: Add a draft note to Step 5**

After the closing `>` note about `--no-close-source` (currently lines 88-89), add:

```markdown

> To open the PR as a **draft**, add `--draft` to the create command (works with
> `--dry-run` too). Draft is Bitbucket's native state — no `[WIP] ` title prefix.
```

- [ ] **Step 3: Verify no stray `[WIP]` references remain**

Run: `grep -n "WIP" bitbucket-pr/skills/bitbucket-pr/SKILL.md`
Expected: no output (empty).

- [ ] **Step 4: Commit**

```bash
git add bitbucket-pr/skills/bitbucket-pr/SKILL.md
git commit -m "docs(skill): use --draft flag instead of [WIP] prefix"
```

---

### Task 3: Design docs + semver bump

**Files:**
- Modify: `bitbucket-pr/DESIGN.md` (Draft/WIP decision row line 28; data-flow block lines 111-113; CLI-flags line 148-149)
- Modify: `bitbucket-pr/.claude-plugin/plugin.json` (version)

**Interfaces:** none (docs + manifest).

- [ ] **Step 1: Flip the Draft/WIP decision row**

Replace line 28 of `DESIGN.md`:

```markdown
| Draft / WIP | Emulate via `[WIP]` title prefix (Bitbucket has no native draft) |
```

with:

```markdown
| Draft / WIP | Native `draft` field via engine `--draft` flag (superseded `[WIP]` emulation — see docs/superpowers/specs/2026-07-29-native-draft-pr-design.md) |
```

- [ ] **Step 2: Update the data-flow block**

In the data-flow code block, replace the line (currently line 113):

```
   │     title = "[WIP] " prefix if user flags draft (counts toward 80)
```

with:

```
   │     draft = pass --draft to engine if user flags a draft PR
```

- [ ] **Step 3: Update the CLI-flags list**

Replace the CLI-flags bullet (currently line 148-149):

```markdown
- **CLI flags:** `--source`, `--dest`, `--title`, `--body-file`,
  `--workspace`, `--slug`, `--no-close-source`, `--dry-run`. Description passed via
```

with:

```markdown
- **CLI flags:** `--source`, `--dest`, `--title`, `--body-file`,
  `--workspace`, `--slug`, `--no-close-source`, `--draft`, `--dry-run`. Description passed via
```

- [ ] **Step 4: Bump plugin version**

In `bitbucket-pr/.claude-plugin/plugin.json`, change `"version": "0.2.0"` to `"version": "0.3.0"`.

- [ ] **Step 5: Verify docs are consistent**

Run: `grep -rn "no native draft\|\[WIP\]" bitbucket-pr/DESIGN.md`
Expected: no output.

- [ ] **Step 6: Run the full suite once more**

Run: `cd bitbucket-pr/scripts && python3 -m unittest -v`
Expected: PASS.

- [ ] **Step 7: Commit**

```bash
git add bitbucket-pr/DESIGN.md bitbucket-pr/.claude-plugin/plugin.json
git commit -m "docs(design): record native draft decision; bump to 0.3.0"
```

---

## Self-Review

**Spec coverage:**
- `draft` in payload → Task 1 Step 3. ✓
- `--draft` flag → Task 1 Step 4. ✓
- `main` wiring → Task 1 Step 5. ✓
- Remove `[WIP]` from SKILL.md → Task 2. ✓
- DESIGN.md decision + flow + flags → Task 3 Steps 1-3. ✓
- plugin.json bump → Task 3 Step 4. ✓
- Tests with/without draft (build_payload, parse_args, main dry-run) → Task 1 Step 1. ✓

**Placeholder scan:** none — all steps carry concrete code/commands.

**Type consistency:** `build_payload(..., close_source=True, draft=False)` and `args.draft` used identically across Task 1 Steps 3-5. `--draft` string identical in engine, tests, skill, DESIGN.md.
