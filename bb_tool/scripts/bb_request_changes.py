"""Standalone Bitbucket Cloud PR request-changes engine — Python3 stdlib only.

Marks the calling user as "requesting changes" on a pull request.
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
    "load_config", "parse_pr_id", "request_changes", "parse_args", "main",
]


def _request_changes_url(workspace, slug, pr_id):
    return f"{API_BASE}/repositories/{workspace}/{slug}/pullrequests/{pr_id}/request-changes"


def request_changes(email, api_token, workspace, slug, pr_id, urlopen=None):
    """POST to request changes on a PR; return the parsed JSON participant object."""
    urlopen = urlopen or urllib.request.urlopen
    url = _request_changes_url(workspace, slug, pr_id)
    req = build_request("POST", url, email, api_token)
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
        raise PRError(f"request changes failed ({e.code}): {detail}") from e


def parse_args(argv):
    p = argparse.ArgumentParser(
        prog="bb_request_changes.py", description="Request changes on a Bitbucket PR."
    )
    p.add_argument("--workspace", required=True, help="Bitbucket workspace")
    p.add_argument("--slug", required=True, help="repository slug")
    p.add_argument("--pr-id", required=True, help="PR number or Bitbucket PR URL")
    p.add_argument("--dry-run", action="store_true", help="print the request, do not POST")
    return p.parse_args(argv)


def main(argv=None):
    args = parse_args(argv if argv is not None else sys.argv[1:])
    try:
        pr_id = parse_pr_id(args.pr_id)
    except ValueError as e:
        print(str(e), file=sys.stderr)
        return 1
    if args.dry_run:
        print(f"POST {_request_changes_url(args.workspace, args.slug, pr_id)}")
        return 0
    try:
        creds = load_config(args.workspace, os.environ, CONFIG_PATH)
        result = request_changes(
            creds.email, creds.api_token, args.workspace, args.slug, pr_id
        )
    except (ConfigError, PRError) as e:
        print(str(e), file=sys.stderr)
        return 1
    who = result.get("user", {}).get("display_name", "")
    state = result.get("state", "changes_requested")
    print(f"PR {pr_id}: {state}" + (f" by {who}" if who else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
