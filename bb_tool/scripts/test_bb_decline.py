import io
import json
import unittest
import urllib.error
from unittest import mock

import bb_decline


class TestParsePrId(unittest.TestCase):
    def test_bare_number(self):
        self.assertEqual(bb_decline.parse_pr_id("42"), 42)

    def test_number_with_whitespace(self):
        self.assertEqual(bb_decline.parse_pr_id("  7 "), 7)

    def test_bitbucket_url(self):
        url = "https://bitbucket.org/ws/slug/pull-requests/123"
        self.assertEqual(bb_decline.parse_pr_id(url), 123)

    def test_bitbucket_url_with_trailing_path(self):
        url = "https://bitbucket.org/ws/slug/pull-requests/123/some-title/diff"
        self.assertEqual(bb_decline.parse_pr_id(url), 123)

    def test_invalid_raises(self):
        with self.assertRaises(ValueError):
            bb_decline.parse_pr_id("not-a-pr")


class TestDeclinePr(unittest.TestCase):
    def test_posts_to_decline_endpoint_with_basic_auth(self):
        captured = {}

        def fake_urlopen(req):
            captured["url"] = req.full_url
            captured["auth"] = req.get_header("Authorization")
            captured["method"] = req.get_method()
            resp = io.BytesIO(json.dumps({"state": "DECLINED"}).encode())
            resp.__enter__ = lambda s: s
            resp.__exit__ = lambda s, *a: False
            return resp

        result = bb_decline.decline_pr(
            "me@x.com", "TOKEN", "ws", "slug", 42, urlopen=fake_urlopen
        )
        self.assertEqual(result["state"], "DECLINED")
        self.assertEqual(
            captured["url"],
            "https://api.bitbucket.org/2.0/repositories/ws/slug/pullrequests/42/decline",
        )
        self.assertTrue(captured["auth"].startswith("Basic "))
        self.assertEqual(captured["method"], "POST")

    def test_401_maps_to_prerror_mentioning_scope(self):
        def fake_urlopen(req):
            raise urllib.error.HTTPError(
                "u", 401, "Unauthorized", {}, io.BytesIO(b"bad credentials")
            )

        with self.assertRaises(bb_decline.PRError) as ctx:
            bb_decline.decline_pr("me@x.com", "TOKEN", "ws", "slug", 42, urlopen=fake_urlopen)
        msg = str(ctx.exception).lower()
        self.assertIn("401", msg)
        self.assertTrue("scope" in msg or "api token" in msg or "pullrequest" in msg)

    def test_404_maps_to_prerror_not_found(self):
        def fake_urlopen(req):
            raise urllib.error.HTTPError(
                "u", 404, "Not Found", {}, io.BytesIO(b'{"error": "no such pr"}')
            )

        with self.assertRaises(bb_decline.PRError) as ctx:
            bb_decline.decline_pr("me@x.com", "TOKEN", "ws", "slug", 999, urlopen=fake_urlopen)
        self.assertIn("not found", str(ctx.exception).lower())


class TestParseArgs(unittest.TestCase):
    def _base(self):
        return ["--workspace", "ws", "--slug", "slug", "--pr-id", "42"]

    def test_flags(self):
        ns = bb_decline.parse_args(self._base() + ["--dry-run"])
        self.assertEqual(ns.workspace, "ws")
        self.assertEqual(ns.slug, "slug")
        self.assertEqual(ns.pr_id, "42")
        self.assertTrue(ns.dry_run)

    def test_dry_run_defaults_false(self):
        ns = bb_decline.parse_args(self._base())
        self.assertFalse(ns.dry_run)


class TestMain(unittest.TestCase):
    def _args(self, extra):
        return ["--workspace", "ws", "--slug", "slug", "--pr-id", "42"] + extra

    def test_dry_run_makes_no_network_call(self):
        buf = io.StringIO()
        with mock.patch.object(bb_decline, "decline_pr") as dp, mock.patch("sys.stdout", buf):
            rc = bb_decline.main(self._args(["--dry-run"]))
        self.assertEqual(rc, 0)
        dp.assert_not_called()
        out = buf.getvalue()
        self.assertIn("/pullrequests/42/decline", out)

    def test_pr_url_accepted(self):
        args = [
            "--workspace", "ws", "--slug", "slug",
            "--pr-id", "https://bitbucket.org/ws/slug/pull-requests/77",
            "--dry-run",
        ]
        buf = io.StringIO()
        with mock.patch("sys.stdout", buf):
            rc = bb_decline.main(args)
        self.assertEqual(rc, 0)
        self.assertIn("/pullrequests/77/decline", buf.getvalue())

    def test_config_error_returns_1(self):
        with mock.patch.object(
            bb_decline, "load_config", side_effect=bb_decline.ConfigError("no creds")
        ):
            rc = bb_decline.main(self._args([]))
        self.assertEqual(rc, 1)

    def test_invalid_pr_id_returns_1(self):
        args = ["--workspace", "ws", "--slug", "slug", "--pr-id", "nope"]
        rc = bb_decline.main(args)
        self.assertEqual(rc, 1)


if __name__ == "__main__":
    unittest.main()
