"""Standalone Bitbucket Cloud PR engine — Python3 stdlib only."""
import re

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
