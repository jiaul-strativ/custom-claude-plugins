"""Standalone Bitbucket Cloud PR engine — Python3 stdlib only."""
import argparse
import base64
import json
import os
import re
import sys
import tomllib
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path

TOKEN_URL = "https://bitbucket.org/site/oauth2/access_token"
API_BASE = "https://api.bitbucket.org/2.0"
CONFIG_PATH = Path(os.path.expanduser("~/.config/bitbucket-pr/config.toml"))

_BB_RE = re.compile(
    r"(?:^|@|//)bitbucket\.org[:/](?P<ws>[^/]+)/(?P<slug>[^/]+?)(?:\.git)?/?$"
)


def derive_repo(remote_url):
    """Return (workspace, slug) from an origin remote URL.

    Raises ValueError if the remote is not on bitbucket.org.
    """
    m = _BB_RE.search(remote_url.strip())
    if not m:
        raise ValueError(
            f"origin remote is not Bitbucket: {remote_url!r}. "
            "This plugin is Bitbucket-only."
        )
    return m.group("ws"), m.group("slug")


class ConfigError(Exception):
    pass


class AuthError(Exception):
    pass


class PRError(Exception):
    pass


@dataclass
class Creds:
    oauth_key: str
    oauth_secret: str
    jira_base_url: str | None


def load_config(workspace, env, config_path):
    """Resolve OAuth creds for a workspace: config file first, env fallback."""
    if config_path.exists():
        with config_path.open("rb") as f:
            data = tomllib.load(f)
        block = data.get("workspaces", {}).get(workspace, {})
        if block.get("oauth_key") and block.get("oauth_secret"):
            return Creds(
                block["oauth_key"],
                block["oauth_secret"],
                data.get("jira_base_url"),
            )
    key = env.get("BB_OAUTH_KEY")
    secret = env.get("BB_OAUTH_SECRET")
    if key and secret:
        return Creds(key, secret, env.get("JIRA_BASE_URL"))
    raise ConfigError(
        f"no credentials for workspace {workspace!r}. "
        f"Add a [workspaces.{workspace}] block to {config_path} "
        "or set BB_OAUTH_KEY / BB_OAUTH_SECRET."
    )


def fetch_token(oauth_key, oauth_secret, urlopen=None):
    """Fetch a ~1h access token via the client-credentials grant."""
    urlopen = urlopen or urllib.request.urlopen
    body = urllib.parse.urlencode({"grant_type": "client_credentials"}).encode()
    basic = base64.b64encode(f"{oauth_key}:{oauth_secret}".encode()).decode()
    req = urllib.request.Request(
        TOKEN_URL,
        data=body,
        headers={
            "Authorization": f"Basic {basic}",
            "Content-Type": "application/x-www-form-urlencoded",
        },
    )
    try:
        with urlopen(req) as resp:
            data = json.loads(resp.read().decode())
    except urllib.error.HTTPError as e:
        detail = e.read().decode(errors="replace")
        raise AuthError(
            f"token request failed ({e.code}): verify the OAuth consumer is "
            f"private and has pullrequest:write. {detail}"
        ) from e
    if "access_token" not in data:
        raise AuthError("token response missing access_token") from None
    return data["access_token"]


def build_payload(source, dest, title, description, close_source=True):
    """Build the Bitbucket pullrequests POST body."""
    return {
        "title": title,
        "source": {"branch": {"name": source}},
        "destination": {"branch": {"name": dest}},
        "description": description,
        "close_source_branch": close_source,
    }


def create_pr(token, workspace, slug, payload, urlopen=None):
    """POST a pull request; return the parsed JSON response."""
    urlopen = urlopen or urllib.request.urlopen
    url = f"{API_BASE}/repositories/{workspace}/{slug}/pullrequests"
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode(),
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    try:
        with urlopen(req) as resp:
            return json.loads(resp.read().decode())
    except urllib.error.HTTPError as e:
        detail = e.read().decode(errors="replace")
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
    p.add_argument("--dry-run", action="store_true", help="print payload + curl, do not POST")
    return p.parse_args(argv)


def curl_equiv(workspace, slug, payload):
    url = f"{API_BASE}/repositories/{workspace}/{slug}/pullrequests"
    return (
        f"curl -X POST '{url}' \\\n"
        "  -H 'Authorization: Bearer <TOKEN>' \\\n"
        "  -H 'Content-Type: application/json' \\\n"
        f"  -d '{json.dumps(payload)}'"
    )


def main(argv=None):
    args = parse_args(argv if argv is not None else sys.argv[1:])
    description = Path(args.body_file).read_text()
    payload = build_payload(
        args.source, args.dest, args.title, description, close_source=not args.no_close_source
    )
    if args.dry_run:
        print(json.dumps(payload, indent=2))
        print()
        print(curl_equiv(args.workspace, args.slug, payload))
        return 0
    try:
        creds = load_config(args.workspace, os.environ, CONFIG_PATH)
        token = fetch_token(creds.oauth_key, creds.oauth_secret)
        result = create_pr(token, args.workspace, args.slug, payload)
    except (ConfigError, AuthError, PRError) as e:
        print(str(e), file=sys.stderr)
        return 1
    href = result.get("links", {}).get("html", {}).get("href", "(no url returned)")
    print(href)
    return 0


if __name__ == "__main__":
    sys.exit(main())
