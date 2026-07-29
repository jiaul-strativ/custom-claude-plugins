"""Shared core for bb_tool engines — Python3 stdlib only.

Holds the pieces every Bitbucket action needs: repo derivation, credential
resolution, and authenticated request construction. Per-action scripts
(bb_pr.py, bb_decline.py, ...) import from here and keep their own
action-specific error mapping.
"""
import base64
import json
import os
import re
import tomllib
import urllib.request
from dataclasses import dataclass
from pathlib import Path

API_BASE = "https://api.bitbucket.org/2.0"
CONFIG_PATH = Path(os.path.expanduser("~/.config/bb_tool/config.toml"))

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


class PRError(Exception):
    pass


@dataclass
class Creds:
    email: str
    api_token: str
    jira_base_url: str | None


def load_config(workspace, env, config_path):
    """Resolve API-token creds for a workspace: config file first, env fallback."""
    if config_path.exists():
        with config_path.open("rb") as f:
            data = tomllib.load(f)
        block = data.get("workspaces", {}).get(workspace, {})
        if block.get("email") and block.get("api_token"):
            return Creds(block["email"], block["api_token"], data.get("jira_base_url"))
    email = env.get("BB_EMAIL")
    api_token = env.get("BB_API_TOKEN")
    if email and api_token:
        return Creds(email, api_token, env.get("JIRA_BASE_URL"))
    raise ConfigError(
        f"no credentials for workspace {workspace!r}. "
        f"Add a [workspaces.{workspace}] block with email + api_token to {config_path} "
        "or set BB_EMAIL / BB_API_TOKEN."
    )


def basic_auth(email, api_token):
    """Return the HTTP Basic auth header value for API-token creds."""
    return "Basic " + base64.b64encode(f"{email}:{api_token}".encode()).decode()


def build_request(method, url, email, api_token, payload=None):
    """Build a urllib Request with Basic auth and an optional JSON body."""
    headers = {"Authorization": basic_auth(email, api_token)}
    data = None
    if payload is not None:
        data = json.dumps(payload).encode()
        headers["Content-Type"] = "application/json"
    return urllib.request.Request(url, data=data, headers=headers, method=method)
