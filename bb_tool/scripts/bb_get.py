"""Standalone Bitbucket Cloud PR-get engine — Python3 stdlib only.

Fetches a single pull request and prints a readable summary.
"""
import argparse
import json
import os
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
    "load_config", "parse_pr_id", "get_pr", "format_pr", "parse_args", "main",
]


def _pr_url(workspace, slug, pr_id):
    return f"{API_BASE}/repositories/{workspace}/{slug}/pullrequests/{pr_id}"


def get_pr(email, api_token, workspace, slug, pr_id, urlopen=None):
    """GET a single pull request; return the parsed JSON object."""
    urlopen = urlopen or urllib.request.urlopen
    req = build_request("GET", _pr_url(workspace, slug, pr_id), email, api_token)
    try:
        with urlopen(req) as resp:
            return json.loads(resp.read().decode())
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
        raise PRError(f"get PR failed ({e.code}): {detail}") from e


def _reviewers_line(pr):
    reviewers = [
        p for p in pr.get("participants", []) if p.get("role") == "REVIEWER"
    ]
    if not reviewers:
        return "reviewers: (none)"
    parts = []
    for r in reviewers:
        name = r.get("user", {}).get("display_name", "(unknown)")
        status = "approved" if r.get("approved") else "pending"
        parts.append(f"{name} ({status})")
    return "reviewers: " + ", ".join(parts)


def format_pr(pr):
    """Render a full readable summary of a pull request."""
    src = pr.get("source", {}).get("branch", {}).get("name", "?")
    dest = pr.get("destination", {}).get("branch", {}).get("name", "?")
    author = pr.get("author", {}).get("display_name", "(unknown)")
    created = (pr.get("created_on") or "")[:10]
    updated = (pr.get("updated_on") or "")[:10]
    href = pr.get("links", {}).get("html", {}).get("href", "")
    description = pr.get("description") or "(no description)"
    lines = [
        f"PR #{pr.get('id')}  [{pr.get('state', '?')}]  draft:{str(bool(pr.get('draft'))).lower()}",
        pr.get("title", "(no title)"),
        f"author: {author}   {src} -> {dest}",
        f"created {created}  updated {updated}",
        _reviewers_line(pr),
        f"url: {href}",
        "",
        "--- description ---",
        description,
    ]
    return "\n".join(lines)


def parse_args(argv):
    p = argparse.ArgumentParser(
        prog="bb_get.py", description="Show a Bitbucket pull request."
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
        print(f"GET {_pr_url(args.workspace, args.slug, pr_id)}")
        return 0
    try:
        creds = load_config(args.workspace, os.environ, CONFIG_PATH)
        pr = get_pr(creds.email, creds.api_token, args.workspace, args.slug, pr_id)
    except (ConfigError, PRError) as e:
        print(str(e), file=sys.stderr)
        return 1
    print(format_pr(pr))
    return 0


if __name__ == "__main__":
    sys.exit(main())
