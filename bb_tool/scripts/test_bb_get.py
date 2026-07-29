import io
import json
import unittest
import urllib.error
from unittest import mock

import bb_get


def _resp(payload):
    r = io.BytesIO(json.dumps(payload).encode())
    r.__enter__ = lambda s: s
    r.__exit__ = lambda s, *a: False
    return r


def _pr(**kw):
    base = {
        "id": 42,
        "title": "Write the widget parser",
        "state": "OPEN",
        "draft": False,
        "author": {"display_name": "Jane Doe"},
        "source": {"branch": {"name": "feat/dev/VAY-1"}},
        "destination": {"branch": {"name": "development"}},
        "created_on": "2026-07-20T10:00:00Z",
        "updated_on": "2026-07-22T11:00:00Z",
        "description": "Body text here.",
        "participants": [
            {"role": "REVIEWER", "approved": True, "user": {"display_name": "John Roe"}},
            {"role": "REVIEWER", "approved": False, "user": {"display_name": "Ada Lovelace"}},
            {"role": "PARTICIPANT", "approved": False, "user": {"display_name": "Bob"}},
        ],
        "links": {"html": {"href": "https://bitbucket.org/ws/slug/pull-requests/42"}},
    }
    base.update(kw)
    return base


class TestGetPr(unittest.TestCase):
    def test_gets_pr_with_basic_auth(self):
        captured = {}

        def fake_urlopen(req):
            captured["url"] = req.full_url
            captured["auth"] = req.get_header("Authorization")
            captured["method"] = req.get_method()
            return _resp(_pr())

        result = bb_get.get_pr("me@x.com", "TOKEN", "ws", "slug", 42, urlopen=fake_urlopen)
        self.assertEqual(result["id"], 42)
        self.assertEqual(
            captured["url"],
            "https://api.bitbucket.org/2.0/repositories/ws/slug/pullrequests/42",
        )
        self.assertTrue(captured["auth"].startswith("Basic "))
        self.assertEqual(captured["method"], "GET")

    def test_404_maps_to_not_found(self):
        def fake_urlopen(req):
            raise urllib.error.HTTPError("u", 404, "Not Found", {}, io.BytesIO(b"nope"))

        with self.assertRaises(bb_get.PRError) as ctx:
            bb_get.get_pr("me@x.com", "T", "ws", "slug", 9, urlopen=fake_urlopen)
        self.assertIn("not found", str(ctx.exception).lower())

    def test_401_maps_to_scope(self):
        def fake_urlopen(req):
            raise urllib.error.HTTPError("u", 401, "Unauthorized", {}, io.BytesIO(b"bad"))

        with self.assertRaises(bb_get.PRError) as ctx:
            bb_get.get_pr("me@x.com", "T", "ws", "slug", 9, urlopen=fake_urlopen)
        msg = str(ctx.exception).lower()
        self.assertIn("401", msg)
        self.assertTrue("scope" in msg or "api token" in msg or "pullrequest" in msg)


class TestFormatPr(unittest.TestCase):
    def test_full_summary(self):
        out = bb_get.format_pr(_pr())
        self.assertIn("#42", out)
        self.assertIn("OPEN", out)
        self.assertIn("Write the widget parser", out)
        self.assertIn("Jane Doe", out)
        self.assertIn("feat/dev/VAY-1", out)
        self.assertIn("development", out)
        self.assertIn("2026-07-20", out)
        self.assertIn("Body text here.", out)

    def test_reviewers_with_approval(self):
        out = bb_get.format_pr(_pr())
        self.assertIn("John Roe", out)
        self.assertIn("approved", out.lower())
        self.assertIn("Ada Lovelace", out)
        self.assertIn("pending", out.lower())
        # Non-reviewer participant must not be listed as a reviewer.
        self.assertNotIn("Bob", out)

    def test_no_reviewers(self):
        out = bb_get.format_pr(_pr(participants=[]))
        self.assertIn("reviewers", out.lower())


class TestParseArgs(unittest.TestCase):
    def test_flags(self):
        ns = bb_get.parse_args(["--workspace", "ws", "--slug", "slug", "--pr-id", "42", "--dry-run"])
        self.assertEqual(ns.workspace, "ws")
        self.assertEqual(ns.pr_id, "42")
        self.assertTrue(ns.dry_run)


class TestMain(unittest.TestCase):
    def _args(self, extra):
        return ["--workspace", "ws", "--slug", "slug", "--pr-id", "42"] + extra

    def test_dry_run_no_network(self):
        buf = io.StringIO()
        with mock.patch.object(bb_get, "get_pr") as gp, mock.patch("sys.stdout", buf):
            rc = bb_get.main(self._args(["--dry-run"]))
        self.assertEqual(rc, 0)
        gp.assert_not_called()
        self.assertIn("/pullrequests/42", buf.getvalue())

    def test_invalid_pr_id_returns_1(self):
        rc = bb_get.main(["--workspace", "ws", "--slug", "slug", "--pr-id", "nope"])
        self.assertEqual(rc, 1)

    def test_prints_summary(self):
        buf = io.StringIO()
        with mock.patch.object(bb_get, "load_config",
                               return_value=bb_get.Creds("e", "t", None)), \
             mock.patch.object(bb_get, "get_pr", return_value=_pr()), \
             mock.patch("sys.stdout", buf):
            rc = bb_get.main(self._args([]))
        self.assertEqual(rc, 0)
        self.assertIn("#42", buf.getvalue())

    def test_config_error_returns_1(self):
        with mock.patch.object(bb_get, "load_config",
                               side_effect=bb_get.ConfigError("no creds")):
            rc = bb_get.main(self._args([]))
        self.assertEqual(rc, 1)


if __name__ == "__main__":
    unittest.main()
