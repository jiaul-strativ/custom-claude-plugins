"""Standalone Bitbucket Cloud PR engine — Python3 stdlib only."""
import base64
import json
import re
import tomllib
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass

TOKEN_URL = "https://bitbucket.org/site/oauth2/access_token"
API_BASE = "https://api.bitbucket.org/2.0"

_BB_RE = re.compile(
    r"bitbucket\.org[:/](?P<ws>[^/]+)/(?P<slug>[^/]+?)(?:\.git)?/?$"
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
        )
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
            )
        raise PRError(f"create PR failed ({e.code}): {detail}")
