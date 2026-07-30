import io
import json
import unittest
import urllib.error
from unittest import mock

import bb_request_changes as bb_rc


def _resp(payload):
    r = io.BytesIO(json.dumps(payload).encode())
    r.__enter__ = lambda s: s
    r.__exit__ = lambda s, *a: False
    return r


class TestRequestChanges(unittest.TestCase):
    def test_posts_to_request_changes_endpoint(self):
        captured = {}

        def fake_urlopen(req):
            captured["url"] = req.full_url
            captured["auth"] = req.get_header("Authorization")
            captured["method"] = req.get_method()
            return _resp({"state": "changes_requested",
                          "user": {"display_name": "Jane Doe"}})

        result = bb_rc.request_changes(
            "me@x.com", "TOKEN", "ws", "slug", 42, urlopen=fake_urlopen
        )
        self.assertEqual(result["state"], "changes_requested")
        self.assertEqual(
            captured["url"],
            "https://api.bitbucket.org/2.0/repositories/ws/slug/pullrequests/42/request-changes",
        )
        self.assertTrue(captured["auth"].startswith("Basic "))
        self.assertEqual(captured["method"], "POST")

    def test_404_maps_to_not_found(self):
        def fake_urlopen(req):
            raise urllib.error.HTTPError("u", 404, "Not Found", {}, io.BytesIO(b"nope"))

        with self.assertRaises(bb_rc.PRError) as ctx:
            bb_rc.request_changes("me@x.com", "T", "ws", "slug", 9, urlopen=fake_urlopen)
        self.assertIn("not found", str(ctx.exception).lower())

    def test_401_maps_to_scope(self):
        def fake_urlopen(req):
            raise urllib.error.HTTPError("u", 401, "Unauthorized", {}, io.BytesIO(b"bad"))

        with self.assertRaises(bb_rc.PRError) as ctx:
            bb_rc.request_changes("me@x.com", "T", "ws", "slug", 9, urlopen=fake_urlopen)
        msg = str(ctx.exception).lower()
        self.assertIn("401", msg)
        self.assertTrue("scope" in msg or "api token" in msg or "pullrequest" in msg)


class TestParseArgs(unittest.TestCase):
    def _base(self):
        return ["--workspace", "ws", "--slug", "slug", "--pr-id", "42"]

    def test_flags(self):
        ns = bb_rc.parse_args(self._base() + ["--dry-run"])
        self.assertEqual(ns.workspace, "ws")
        self.assertEqual(ns.pr_id, "42")
        self.assertTrue(ns.dry_run)


class TestMain(unittest.TestCase):
    def _args(self, extra):
        return ["--workspace", "ws", "--slug", "slug", "--pr-id", "42"] + extra

    def test_dry_run_no_network(self):
        buf = io.StringIO()
        with mock.patch.object(bb_rc, "request_changes") as rc_fn, mock.patch("sys.stdout", buf):
            rc = bb_rc.main(self._args(["--dry-run"]))
        self.assertEqual(rc, 0)
        rc_fn.assert_not_called()
        self.assertIn("/pullrequests/42/request-changes", buf.getvalue())

    def test_pr_url_accepted(self):
        args = [
            "--workspace", "ws", "--slug", "slug",
            "--pr-id", "https://bitbucket.org/ws/slug/pull-requests/77",
            "--dry-run",
        ]
        buf = io.StringIO()
        with mock.patch("sys.stdout", buf):
            rc = bb_rc.main(args)
        self.assertEqual(rc, 0)
        self.assertIn("/pullrequests/77/request-changes", buf.getvalue())

    def test_invalid_pr_id_returns_1(self):
        rc = bb_rc.main(["--workspace", "ws", "--slug", "slug", "--pr-id", "nope"])
        self.assertEqual(rc, 1)

    def test_config_error_returns_1(self):
        with mock.patch.object(bb_rc, "load_config",
                               side_effect=bb_rc.ConfigError("no creds")):
            rc = bb_rc.main(self._args([]))
        self.assertEqual(rc, 1)


if __name__ == "__main__":
    unittest.main()
