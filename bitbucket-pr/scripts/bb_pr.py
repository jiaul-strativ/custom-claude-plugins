"""Standalone Bitbucket Cloud PR engine — Python3 stdlib only."""
import re
import tomllib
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
