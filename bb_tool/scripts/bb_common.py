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
_PR_URL_RE = re.compile(r"/pull-requests/(\d+)")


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


def get_paginated(url, email, api_token, urlopen=None):
    """GET a paginated Bitbucket collection, following `next`; return all values.

    Bitbucket paginates as {"values": [...], "next": "<url>"}. Follows every
    `next` link and concatenates the `values` arrays. `urlopen` is injectable
    so tests run without network.
    """
    urlopen = urlopen or urllib.request.urlopen
    values = []
    while url:
        req = build_request("GET", url, email, api_token)
        with urlopen(req) as resp:
            page = json.loads(resp.read().decode())
        values.extend(page.get("values", []))
        url = page.get("next")
    return values
