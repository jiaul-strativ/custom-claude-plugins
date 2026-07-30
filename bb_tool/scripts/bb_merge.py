"""Standalone Bitbucket Cloud PR-merge engine — Python3 stdlib only."""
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
from bb_get import format_pr

__all__ = [
    "API_BASE", "CONFIG_PATH", "ConfigError", "Creds", "PRError", "derive_repo",
    "load_config", "parse_pr_id", "build_merge_payload", "merge_pr",
    "parse_args", "main",
]

STRATEGIES = ("merge_commit", "squash", "fast_forward")


def build_merge_payload(strategy, close_source=None):
    """Build the merge POST body. `close_source` omitted when None (use PR setting)."""
    payload = {"merge_strategy": strategy}
    if close_source is not None:
        payload["close_source_branch"] = close_source
    return payload


def _merge_url(workspace, slug, pr_id):
    return f"{API_BASE}/repositories/{workspace}/{slug}/pullrequests/{pr_id}/merge"


def merge_pr(email, api_token, workspace, slug, pr_id, payload, urlopen=None):
    """POST to merge a pull request; return the parsed JSON of the merged PR."""
    urlopen = urlopen or urllib.request.urlopen
    req = build_request("POST", _merge_url(workspace, slug, pr_id), email, api_token, payload)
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
        if e.code == 409:
            raise PRError(
                f"pull request {pr_id} is not mergeable (409): resolve merge "
                f"conflicts or unmet merge checks, then retry. {detail}"
            ) from e
        raise PRError(f"merge PR failed ({e.code}): {detail}") from e


def parse_args(argv):
    p = argparse.ArgumentParser(
        prog="bb_merge.py", description="Merge a Bitbucket pull request."
    )
    p.add_argument("--workspace", required=True, help="Bitbucket workspace")
    p.add_argument("--slug", required=True, help="repository slug")
    p.add_argument("--pr-id", required=True, help="PR number or Bitbucket PR URL")
    p.add_argument("--strategy", choices=STRATEGIES, default="merge_commit",
                   help="merge strategy (default: merge_commit)")
    close = p.add_mutually_exclusive_group()
    close.add_argument("--close-source", dest="close_source", action="store_const",
                       const=True, default=None, help="close the source branch after merge")
    close.add_argument("--no-close-source", dest="close_source", action="store_const",
                       const=False, help="keep the source branch after merge")
    p.add_argument("--dry-run", action="store_true", help="print the payload, do not POST")
    return p.parse_args(argv)


def main(argv=None):
    args = parse_args(argv if argv is not None else sys.argv[1:])
    try:
        pr_id = parse_pr_id(args.pr_id)
    except ValueError as e:
        print(str(e), file=sys.stderr)
        return 1
    payload = build_merge_payload(args.strategy, args.close_source)
    if args.dry_run:
        print(f"POST {_merge_url(args.workspace, args.slug, pr_id)}")
        print()
        print(json.dumps(payload, indent=2))
        return 0
    try:
        creds = load_config(args.workspace, os.environ, CONFIG_PATH)
        pr = merge_pr(
            creds.email, creds.api_token, args.workspace, args.slug, pr_id, payload
        )
    except (ConfigError, PRError) as e:
        print(str(e), file=sys.stderr)
        return 1
    print(f"PR {pr_id} merged ({args.strategy}).\n")
    print(format_pr(pr))
    return 0


if __name__ == "__main__":
    sys.exit(main())
