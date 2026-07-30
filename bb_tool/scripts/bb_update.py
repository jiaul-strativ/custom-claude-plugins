"""Standalone Bitbucket Cloud PR-update engine — Python3 stdlib only.

Partial update: PUTs only the fields passed as flags; unspecified fields are
left unchanged. To inspect the current PR first, use bb_get.py / the get-pr skill.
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
from bb_get import format_pr

__all__ = [
    "API_BASE", "CONFIG_PATH", "ConfigError", "Creds", "PRError", "derive_repo",
    "load_config", "parse_pr_id", "build_update_payload", "update_pr",
    "parse_args", "main",
]


def build_update_payload(title=None, description=None, dest=None, draft=None):
    """Build a partial PR-update body from the fields that were provided."""
    payload = {}
    if title is not None:
        payload["title"] = title
    if description is not None:
        payload["description"] = description
    if dest is not None:
        payload["destination"] = {"branch": {"name": dest}}
    if draft is not None:
        payload["draft"] = draft
    return payload


def _pr_url(workspace, slug, pr_id):
    return f"{API_BASE}/repositories/{workspace}/{slug}/pullrequests/{pr_id}"


def update_pr(email, api_token, workspace, slug, pr_id, payload, urlopen=None):
    """PUT a partial PR update; return the parsed JSON of the updated PR."""
    urlopen = urlopen or urllib.request.urlopen
    req = build_request("PUT", _pr_url(workspace, slug, pr_id), email, api_token, payload)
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
        raise PRError(f"update PR failed ({e.code}): {detail}") from e


def parse_args(argv):
    p = argparse.ArgumentParser(
        prog="bb_update.py", description="Update a Bitbucket pull request."
    )
    p.add_argument("--workspace", required=True, help="Bitbucket workspace")
    p.add_argument("--slug", required=True, help="repository slug")
    p.add_argument("--pr-id", required=True, help="PR number or Bitbucket PR URL")
    p.add_argument("--title", help="new PR title (<=80 chars)")
    p.add_argument("--description-file", help="path to a file holding the new PR body")
    p.add_argument("--dest", help="new destination (base) branch name")
    draft = p.add_mutually_exclusive_group()
    draft.add_argument("--draft", dest="draft", action="store_const", const=True,
                       default=None, help="mark the PR as a draft")
    draft.add_argument("--no-draft", dest="draft", action="store_const", const=False,
                       help="unmark the PR as a draft (mark ready)")
    p.add_argument("--dry-run", action="store_true", help="print the payload, do not PUT")
    return p.parse_args(argv)


def main(argv=None):
    args = parse_args(argv if argv is not None else sys.argv[1:])
    try:
        pr_id = parse_pr_id(args.pr_id)
    except ValueError as e:
        print(str(e), file=sys.stderr)
        return 1
    description = None
    if args.description_file is not None:
        from pathlib import Path
        description = Path(args.description_file).read_text()
    payload = build_update_payload(
        title=args.title, description=description, dest=args.dest, draft=args.draft
    )
    if not payload:
        print(
            "nothing to update: pass at least one of --title, --description-file, "
            "--dest, --draft/--no-draft.",
            file=sys.stderr,
        )
        return 1
    if args.dry_run:
        print(f"PUT {_pr_url(args.workspace, args.slug, pr_id)}")
        print()
        print(json.dumps(payload, indent=2))
        return 0
    try:
        creds = load_config(args.workspace, os.environ, CONFIG_PATH)
        pr = update_pr(
            creds.email, creds.api_token, args.workspace, args.slug, pr_id, payload
        )
    except (ConfigError, PRError) as e:
        print(str(e), file=sys.stderr)
        return 1
    print(f"PR {pr_id} updated.\n")
    print(format_pr(pr))
    return 0


if __name__ == "__main__":
    sys.exit(main())
