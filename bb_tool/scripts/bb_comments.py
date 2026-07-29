"""Standalone Bitbucket Cloud PR-comments engine — Python3 stdlib only.

Lists the *unresolved* comments on a pull request: excludes deleted, resolved,
and pending (unpublished draft) comments.
"""
import argparse
import os
import sys
import urllib.error
import urllib.parse

from bb_common import (
    API_BASE,
    CONFIG_PATH,
    ConfigError,
    Creds,
    PRError,
    derive_repo,
    get_paginated,
    load_config,
    parse_pr_id,
)

__all__ = [
    "API_BASE", "CONFIG_PATH", "ConfigError", "Creds", "PRError", "derive_repo",
    "load_config", "parse_pr_id", "list_comments", "keep_unresolved",
    "format_comments", "parse_args", "main",
]


def _comments_url(workspace, slug, pr_id):
    base = f"{API_BASE}/repositories/{workspace}/{slug}/pullrequests/{pr_id}/comments"
    # q trims deleted server-side; pagelen maxes out the page size. keep_unresolved
    # still filters client-side (resolution/pending are not reliably queryable).
    query = urllib.parse.urlencode({"q": "deleted=false", "pagelen": 100})
    return f"{base}?{query}"


def list_comments(email, api_token, workspace, slug, pr_id, urlopen=None):
    """Return all comments on a PR (every page), unfiltered client-side."""
    url = _comments_url(workspace, slug, pr_id)
    try:
        return get_paginated(url, email, api_token, urlopen=urlopen)
    except urllib.error.HTTPError as e:
        detail = e.read().decode(errors="replace")
        if e.code in (401, 403):
            raise PRError(
                f"authentication failed ({e.code}): verify your API token has the "
                "Bitbucket 'pullrequest:write' scope and your email is correct. "
                f"{detail}"
            ) from e
        if e.code == 404:
            raise PRError(
                f"pull request {pr_id} not found in {workspace}/{slug} "
                f"(or the token cannot see it). {detail}"
            ) from e
        raise PRError(f"list comments failed ({e.code}): {detail}") from e


def keep_unresolved(comments):
    """Keep only real, unresolved comments — drop deleted, resolved, and pending."""
    kept = []
    for c in comments:
        if c.get("deleted"):
            continue
        if c.get("resolution") is not None:
            continue
        if c.get("pending"):
            continue
        kept.append(c)
    return kept


def _location(comment):
    inline = comment.get("inline")
    if not inline:
        return "(general)"
    path = inline.get("path", "?")
    line = inline.get("to") or inline.get("from")
    return f"{path}:{line}" if line is not None else path


def format_comments(comments):
    """Render comments as readable blocks: header line + indented body."""
    blocks = []
    for c in comments:
        author = c.get("user", {}).get("display_name", "(unknown)")
        date = (c.get("created_on") or "")[:10]
        header = f"#{c.get('id')}  {author}  {_location(c)}  {date}".rstrip()
        raw = c.get("content", {}).get("raw", "")
        body = "\n".join("  " + line for line in raw.splitlines()) if raw else "  (no text)"
        blocks.append(f"{header}\n{body}")
    return "\n\n".join(blocks)


def parse_args(argv):
    p = argparse.ArgumentParser(
        prog="bb_comments.py", description="List unresolved comments on a Bitbucket PR."
    )
    p.add_argument("--workspace", required=True, help="Bitbucket workspace")
    p.add_argument("--slug", required=True, help="repository slug")
    p.add_argument("--pr-id", required=True, help="PR number or Bitbucket PR URL")
    p.add_argument("--dry-run", action="store_true", help="print the request, do not GET")
    return p.parse_args(argv)


def main(argv=None):
    args = parse_args(argv if argv is not None else sys.argv[1:])
    try:
        pr_id = parse_pr_id(args.pr_id)
    except ValueError as e:
        print(str(e), file=sys.stderr)
        return 1
    if args.dry_run:
        print(f"GET {_comments_url(args.workspace, args.slug, pr_id)}")
        return 0
    try:
        creds = load_config(args.workspace, os.environ, CONFIG_PATH)
        comments = list_comments(
            creds.email, creds.api_token, args.workspace, args.slug, pr_id
        )
    except (ConfigError, PRError) as e:
        print(str(e), file=sys.stderr)
        return 1
    unresolved = keep_unresolved(comments)
    if not unresolved:
        print(f"no unresolved comments on PR {pr_id}")
        return 0
    print(f"{len(unresolved)} unresolved comment(s) on PR {pr_id}:\n")
    print(format_comments(unresolved))
    return 0


if __name__ == "__main__":
    sys.exit(main())
