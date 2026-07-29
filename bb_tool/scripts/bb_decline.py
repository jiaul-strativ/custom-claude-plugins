"""Standalone Bitbucket Cloud PR-decline engine — Python3 stdlib only."""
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
)

__all__ = [
    "API_BASE", "CONFIG_PATH", "ConfigError", "Creds", "PRError", "derive_repo",
    "load_config", "parse_pr_id", "decline_pr", "parse_args", "main",
]

_PR_URL_RE = re.compile(r"/pull-requests/(\d+)")


def parse_pr_id(value):
    """Return the integer PR id from a bare number or a Bitbucket PR URL.

    Raises ValueError if neither form matches.
    """
    value = value.strip()
    if value.isdigit():
        return int(value)
    m = _PR_URL_RE.search(value)
    if m:
        return int(m.group(1))
    raise ValueError(
        f"could not parse a pull request id from {value!r}. "
        "Pass a number (e.g. 42) or a Bitbucket PR URL."
    )


def _decline_url(workspace, slug, pr_id):
    return f"{API_BASE}/repositories/{workspace}/{slug}/pullrequests/{pr_id}/decline"


def decline_pr(email, api_token, workspace, slug, pr_id, urlopen=None):
    """POST to decline a pull request; return the parsed JSON response."""
    urlopen = urlopen or urllib.request.urlopen
    url = _decline_url(workspace, slug, pr_id)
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
        raise PRError(f"decline PR failed ({e.code}): {detail}") from e


def parse_args(argv):
    p = argparse.ArgumentParser(prog="bb_decline.py", description="Decline a Bitbucket PR.")
    p.add_argument("--workspace", required=True, help="Bitbucket workspace")
    p.add_argument("--slug", required=True, help="repository slug")
    p.add_argument("--pr-id", required=True, help="PR number or Bitbucket PR URL")
    p.add_argument("--dry-run", action="store_true", help="print the request, do not POST")
    return p.parse_args(argv)


def curl_equiv(workspace, slug, pr_id):
    return (
        f"curl -X POST '{_decline_url(workspace, slug, pr_id)}' \\\n"
        "  -u '<EMAIL>:<API_TOKEN>'"
    )


def main(argv=None):
    args = parse_args(argv if argv is not None else sys.argv[1:])
    try:
        pr_id = parse_pr_id(args.pr_id)
    except ValueError as e:
        print(str(e), file=sys.stderr)
        return 1
    if args.dry_run:
        print(f"POST {_decline_url(args.workspace, args.slug, pr_id)}")
        print()
        print(curl_equiv(args.workspace, args.slug, pr_id))
        return 0
    try:
        creds = load_config(args.workspace, os.environ, CONFIG_PATH)
        result = decline_pr(
            creds.email, creds.api_token, args.workspace, args.slug, pr_id
        )
    except (ConfigError, PRError) as e:
        print(str(e), file=sys.stderr)
        return 1
    state = result.get("state", "(unknown)")
    href = result.get("links", {}).get("html", {}).get("href", "")
    print(f"PR {pr_id} state: {state}" + (f"  {href}" if href else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
