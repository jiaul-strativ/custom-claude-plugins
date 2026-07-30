"""Standalone Bitbucket Cloud PR comment-resolve engine — Python3 stdlib only.

Marks one or more pull request comments as resolved.
"""
import argparse
import json
import os
import re
import sys
import urllib.error
import urllib.request

from bb_common import (
    API_BASE,
    CONFIG_PATH,
    ConfigError,
    Creds,
    PRError,
    build_request,
    derive_repo,
    load_config,
    parse_pr_id,
)

__all__ = [
    "API_BASE", "CONFIG_PATH", "ConfigError", "Creds", "PRError", "derive_repo",
    "load_config", "parse_pr_id", "parse_comment_id", "resolve_comment",
    "parse_args", "main",
]

_COMMENT_ANCHOR_RE = re.compile(r"#comment-(\d+)")


def parse_comment_id(value):
    """Return the integer comment id from a bare number or a `#comment-<id>` URL.

    Accepts `1234`, `#1234`, and a PR URL ending in `#comment-1234`.
    Raises ValueError if neither form matches.
    """
    value = value.strip()
    m = _COMMENT_ANCHOR_RE.search(value)
    if m:
        return int(m.group(1))
    bare = value.lstrip("#").strip()
    if bare.isdigit():
        return int(bare)
    raise ValueError(
        f"could not parse a comment id from {value!r}. "
        "Pass a number (e.g. 1234) or a Bitbucket comment URL "
        "(...#comment-1234)."
    )


def _resolve_url(workspace, slug, pr_id, comment_id):
    return (
        f"{API_BASE}/repositories/{workspace}/{slug}/pullrequests/{pr_id}"
        f"/comments/{comment_id}/resolve"
    )


def resolve_comment(email, api_token, workspace, slug, pr_id, comment_id, urlopen=None):
    """POST to resolve a PR comment; return the parsed JSON body ({} if empty)."""
    urlopen = urlopen or urllib.request.urlopen
    url = _resolve_url(workspace, slug, pr_id, comment_id)
    req = build_request("POST", url, email, api_token)
    try:
        with urlopen(req) as resp:
            raw = resp.read().decode()
        return json.loads(raw) if raw.strip() else {}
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
                f"comment {comment_id} not found on pull request {pr_id} in "
                f"{workspace}/{slug} (or the token cannot see it). {detail}"
            ) from e
        raise PRError(
            f"resolving comment {comment_id} failed ({e.code}): {detail}"
        ) from e


def parse_args(argv):
    p = argparse.ArgumentParser(
        prog="bb_resolve_comment.py",
        description="Resolve one or more comments on a Bitbucket PR.",
    )
    p.add_argument("--workspace", required=True, help="Bitbucket workspace")
    p.add_argument("--slug", required=True, help="repository slug")
    p.add_argument("--pr-id", required=True, help="PR number or Bitbucket PR URL")
    p.add_argument(
        "--comment-id",
        required=True,
        action="append",
        help="comment id or #comment-<id> URL; repeat to resolve several",
    )
    p.add_argument("--dry-run", action="store_true", help="print the requests, do not POST")
    return p.parse_args(argv)


def main(argv=None):
    args = parse_args(argv if argv is not None else sys.argv[1:])
    try:
        pr_id = parse_pr_id(args.pr_id)
        comment_ids = [parse_comment_id(c) for c in args.comment_id]
    except ValueError as e:
        print(str(e), file=sys.stderr)
        return 1
    if args.dry_run:
        for cid in comment_ids:
            print(f"POST {_resolve_url(args.workspace, args.slug, pr_id, cid)}")
        return 0
    try:
        creds = load_config(args.workspace, os.environ, CONFIG_PATH)
        for cid in comment_ids:
            resolve_comment(
                creds.email, creds.api_token, args.workspace, args.slug, pr_id, cid
            )
            print(f"PR {pr_id}: comment {cid} resolved")
    except (ConfigError, PRError) as e:
        print(str(e), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
