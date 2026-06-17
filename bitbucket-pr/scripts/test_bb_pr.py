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

    def test_evil_host_raises(self):
        with self.assertRaises(ValueError):
            bb_pr.derive_repo("https://evil-bitbucket.org/ws/slug")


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


class TestBuildPayload(unittest.TestCase):
    def test_shape(self):
        p = bb_pr.build_payload("feat/development/VAY-1", "development", "T", "B")
        self.assertEqual(p["title"], "T")
        self.assertEqual(p["source"]["branch"]["name"], "feat/development/VAY-1")
        self.assertEqual(p["destination"]["branch"]["name"], "development")
        self.assertEqual(p["description"], "B")
        self.assertTrue(p["close_source_branch"])


class TestCreatePr(unittest.TestCase):
    def test_posts_bearer_and_returns_json(self):
        captured = {}

        def fake_urlopen(req):
            captured["url"] = req.full_url
            captured["auth"] = req.get_header("Authorization")
            captured["method"] = req.get_method()
            resp = io.BytesIO(
                json.dumps({"links": {"html": {"href": "https://pr/1"}}}).encode()
            )
            resp.__enter__ = lambda s: s
            resp.__exit__ = lambda s, *a: False
            return resp

        result = bb_pr.create_pr("TOK", "ws", "slug", {"title": "T"}, urlopen=fake_urlopen)
        self.assertEqual(result["links"]["html"]["href"], "https://pr/1")
        self.assertEqual(
            captured["url"], "https://api.bitbucket.org/2.0/repositories/ws/slug/pullrequests"
        )
        self.assertEqual(captured["auth"], "Bearer TOK")
        self.assertEqual(captured["method"], "POST")

    def test_already_exists_maps_to_prerror(self):
        def fake_urlopen(req):
            raise urllib.error.HTTPError(
                "u", 400, "Bad", {}, io.BytesIO(b'{"error": "PR already exists"}')
            )

        with self.assertRaises(bb_pr.PRError) as ctx:
            bb_pr.create_pr("TOK", "ws", "slug", {}, urlopen=fake_urlopen)
        self.assertIn("already exists", str(ctx.exception).lower())


class TestParseArgs(unittest.TestCase):
    def _base_args(self):
        return [
            "--source", "feat/development/VAY-1",
            "--dest", "development",
            "--title", "feat: x",
            "--body-file", "/tmp/b",
            "--workspace", "ws",
            "--slug", "slug",
        ]

    def test_flags(self):
        ns = bb_pr.parse_args(self._base_args() + ["--dry-run"])
        self.assertEqual(ns.source, "feat/development/VAY-1")
        self.assertEqual(ns.dest, "development")
        self.assertFalse(ns.no_close_source)  # default: closing is enabled
        self.assertTrue(ns.dry_run)

    def test_close_source_enabled_by_default(self):
        """close_source_branch must default to true (spec DESIGN.md §3)."""
        import tempfile
        from pathlib import Path
        d = tempfile.mkdtemp()
        body = Path(d) / "b.txt"
        body.write_text("desc")
        ns = bb_pr.parse_args(self._base_args() + ["--body-file", str(body), "--dry-run"])
        self.assertFalse(ns.no_close_source)

    def test_no_close_source_flag_disables_closing(self):
        ns = bb_pr.parse_args(self._base_args() + ["--no-close-source"])
        self.assertTrue(ns.no_close_source)


class TestMain(unittest.TestCase):
    def _args(self, body_path, extra):
        return [
            "--source", "feat/development/VAY-1",
            "--dest", "development",
            "--title", "feat: x",
            "--body-file", str(body_path),
            "--workspace", "ws",
            "--slug", "slug",
        ] + extra

    def test_dry_run_makes_no_network_call(self):
        d = tempfile.mkdtemp()
        body = Path(d) / "b.txt"
        body.write_text("desc body")
        with mock.patch.object(bb_pr, "fetch_token") as ft:
            rc = bb_pr.main(self._args(body, ["--dry-run"]))
        self.assertEqual(rc, 0)
        ft.assert_not_called()

    def test_config_error_returns_1(self):
        d = tempfile.mkdtemp()
        body = Path(d) / "b.txt"
        body.write_text("desc")
        with mock.patch.object(
            bb_pr, "load_config", side_effect=bb_pr.ConfigError("no creds")
        ):
            rc = bb_pr.main(self._args(body, []))
        self.assertEqual(rc, 1)


if __name__ == "__main__":
    unittest.main()
