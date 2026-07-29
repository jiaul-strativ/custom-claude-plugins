"""Standalone Bitbucket Cloud PR-create engine — Python3 stdlib only."""
import argparse
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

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

# Re-exported from bb_common for back-compat with callers/tests that reach for
# bb_pr.derive_repo, bb_pr.load_config, bb_pr.PRError, etc.
__all__ = [
    "API_BASE", "CONFIG_PATH", "ConfigError", "Creds", "PRError", "derive_repo",
    "load_config", "build_payload", "create_pr", "parse_args", "main",
]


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


def create_pr(email, api_token, workspace, slug, payload, urlopen=None):
    """POST a pull request using API-token Basic auth; return the parsed JSON response."""
    urlopen = urlopen or urllib.request.urlopen
    url = f"{API_BASE}/repositories/{workspace}/{slug}/pullrequests"
    req = build_request("POST", url, email, api_token, payload)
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
        if e.code == 400 and "already exists" in detail.lower():
            raise PRError(
                "a pull request for this branch already exists; not creating a "
                f"duplicate. {detail}"
            ) from e
        raise PRError(f"create PR failed ({e.code}): {detail}") from e


def parse_args(argv):
    p = argparse.ArgumentParser(prog="bb_pr.py", description="Create a Bitbucket PR.")
    p.add_argument("--source", required=True, help="source branch name")
    p.add_argument("--dest", required=True, help="destination (base) branch name")
    p.add_argument("--title", required=True, help="PR title (<=80 chars)")
    p.add_argument("--body-file", required=True, help="path to file holding the PR body")
    p.add_argument("--workspace", required=True, help="Bitbucket workspace")
    p.add_argument("--slug", required=True, help="repository slug")
    p.add_argument("--no-close-source", action="store_true", help="do not close the source branch on merge")
    p.add_argument("--draft", action="store_true", help="create the PR as a draft")
    p.add_argument("--dry-run", action="store_true", help="print payload + curl, do not POST")
    return p.parse_args(argv)


def curl_equiv(workspace, slug, payload):
    url = f"{API_BASE}/repositories/{workspace}/{slug}/pullrequests"
    return (
        f"curl -X POST '{url}' \\\n"
        "  -u '<EMAIL>:<API_TOKEN>' \\\n"
        "  -H 'Content-Type: application/json' \\\n"
        f"  -d '{json.dumps(payload)}'"
    )


def main(argv=None):
    args = parse_args(argv if argv is not None else sys.argv[1:])
    description = Path(args.body_file).read_text()
    payload = build_payload(
        args.source, args.dest, args.title, description,
        not args.no_close_source, args.draft,
    )
    if args.dry_run:
        print(json.dumps(payload, indent=2))
        print()
        print(curl_equiv(args.workspace, args.slug, payload))
        return 0
    try:
        creds = load_config(args.workspace, os.environ, CONFIG_PATH)
        result = create_pr(
            creds.email, creds.api_token, args.workspace, args.slug, payload
        )
    except (ConfigError, PRError) as e:
        print(str(e), file=sys.stderr)
        return 1
    href = result.get("links", {}).get("html", {}).get("href", "(no url returned)")
    print(href)
    return 0


if __name__ == "__main__":
    sys.exit(main())
