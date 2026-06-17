import io
import json
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

import bb_pr


class TestDeriveRepo(unittest.TestCase):
    def test_ssh_remote(self):
        ws, slug = bb_pr.derive_repo("git@bitbucket.org:teammoresailing/tourbooker.git")
        self.assertEqual(ws, "teammoresailing")
        self.assertEqual(slug, "tourbooker")

    def test_https_remote_without_dotgit(self):
        ws, slug = bb_pr.derive_repo("https://bitbucket.org/teammoresailing/tourbooker")
        self.assertEqual(ws, "teammoresailing")
        self.assertEqual(slug, "tourbooker")

    def test_non_bitbucket_raises(self):
        with self.assertRaises(ValueError):
            bb_pr.derive_repo("git@github.com:foo/bar.git")


class TestLoadConfig(unittest.TestCase):
    def _write(self, text):
        d = tempfile.mkdtemp()
        p = Path(d) / "config.toml"
        p.write_text(text)
        return p

    def test_file_takes_priority(self):
        p = self._write(
            'jira_base_url = "https://x.atlassian.net/browse/"\n'
            "[workspaces.teammoresailing]\n"
            'oauth_key = "K"\n'
            'oauth_secret = "S"\n'
        )
        creds = bb_pr.load_config(
            "teammoresailing", {"BB_OAUTH_KEY": "ENV"}, p
        )
        self.assertEqual(creds.oauth_key, "K")
        self.assertEqual(creds.oauth_secret, "S")
        self.assertEqual(creds.jira_base_url, "https://x.atlassian.net/browse/")

    def test_env_fallback_when_no_file(self):
        creds = bb_pr.load_config(
            "teammoresailing",
            {"BB_OAUTH_KEY": "EK", "BB_OAUTH_SECRET": "ES", "JIRA_BASE_URL": "J"},
            Path("/nonexistent/config.toml"),
        )
        self.assertEqual(creds.oauth_key, "EK")
        self.assertEqual(creds.oauth_secret, "ES")
        self.assertEqual(creds.jira_base_url, "J")

    def test_missing_creds_raises(self):
        with self.assertRaises(bb_pr.ConfigError):
            bb_pr.load_config("teammoresailing", {}, Path("/nonexistent/config.toml"))


class TestFetchToken(unittest.TestCase):
    def test_sends_basic_auth_and_grant_type(self):
        captured = {}

        def fake_urlopen(req):
            captured["url"] = req.full_url
            captured["auth"] = req.get_header("Authorization")
            captured["body"] = req.data
            resp = io.BytesIO(json.dumps({"access_token": "TOK"}).encode())
            resp.__enter__ = lambda s: s
            resp.__exit__ = lambda s, *a: False
            return resp

        token = bb_pr.fetch_token("K", "S", urlopen=fake_urlopen)
        self.assertEqual(token, "TOK")
        self.assertEqual(captured["url"], bb_pr.TOKEN_URL)
        self.assertTrue(captured["auth"].startswith("Basic "))
        self.assertIn(b"grant_type=client_credentials", captured["body"])

    def test_http_error_maps_to_auth_error(self):
        def fake_urlopen(req):
            raise urllib.error.HTTPError(
                bb_pr.TOKEN_URL, 401, "Unauthorized", {}, io.BytesIO(b"bad creds")
            )

        with self.assertRaises(bb_pr.AuthError):
            bb_pr.fetch_token("K", "S", urlopen=fake_urlopen)


if __name__ == "__main__":
    unittest.main()
