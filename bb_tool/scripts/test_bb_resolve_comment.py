import io
import json
import unittest
import urllib.error
from unittest import mock

import bb_resolve_comment as bb_rec


def _resp(payload):
    r = io.BytesIO(json.dumps(payload).encode())
    r.__enter__ = lambda s: s
    r.__exit__ = lambda s, *a: False
    return r


class TestResolveComment(unittest.TestCase):
    def test_posts_to_resolve_endpoint(self):
        captured = {}

        def fake_urlopen(req):
            captured["url"] = req.full_url
            captured["auth"] = req.get_header("Authorization")
            captured["method"] = req.get_method()
            captured["body"] = req.data
            return _resp({"resolution": {"user": {"display_name": "Jane Doe"}}})

        result = bb_rec.resolve_comment(
            "me@x.com", "TOKEN", "ws", "slug", 42, 1234, urlopen=fake_urlopen
        )
        self.assertEqual(
            captured["url"],
            "https://api.bitbucket.org/2.0/repositories/ws/slug/pullrequests/42"
            "/comments/1234/resolve",
        )
        self.assertTrue(captured["auth"].startswith("Basic "))
        self.assertEqual(captured["method"], "POST")
        self.assertIsNone(captured["body"])
        self.assertEqual(result["resolution"]["user"]["display_name"], "Jane Doe")

    def test_empty_body_is_tolerated(self):
        def fake_urlopen(req):
            r = io.BytesIO(b"")
            r.__enter__ = lambda s: s
            r.__exit__ = lambda s, *a: False
            return r

        self.assertEqual(
            bb_rec.resolve_comment("me@x.com", "T", "ws", "slug", 1, 2,
                                   urlopen=fake_urlopen),
            {},
        )

    def test_404_maps_to_not_found(self):
        def fake_urlopen(req):
            raise urllib.error.HTTPError("u", 404, "Not Found", {}, io.BytesIO(b"nope"))

        with self.assertRaises(bb_rec.PRError) as ctx:
            bb_rec.resolve_comment("me@x.com", "T", "ws", "slug", 9, 5,
                                   urlopen=fake_urlopen)
        msg = str(ctx.exception).lower()
        self.assertIn("not found", msg)
        self.assertIn("5", msg)

    def test_401_maps_to_scope(self):
        def fake_urlopen(req):
            raise urllib.error.HTTPError("u", 401, "Unauthorized", {}, io.BytesIO(b"bad"))

        with self.assertRaises(bb_rec.PRError) as ctx:
            bb_rec.resolve_comment("me@x.com", "T", "ws", "slug", 9, 5,
                                   urlopen=fake_urlopen)
        msg = str(ctx.exception).lower()
        self.assertIn("401", msg)
        self.assertTrue("scope" in msg or "pullrequest" in msg)

    def test_other_error_surfaces_detail(self):
        def fake_urlopen(req):
            raise urllib.error.HTTPError("u", 400, "Bad", {}, io.BytesIO(b"already resolved"))

        with self.assertRaises(bb_rec.PRError) as ctx:
            bb_rec.resolve_comment("me@x.com", "T", "ws", "slug", 9, 5,
                                   urlopen=fake_urlopen)
        self.assertIn("already resolved", str(ctx.exception))


class TestParseCommentId(unittest.TestCase):
    def test_bare_number(self):
        self.assertEqual(bb_rec.parse_comment_id("1234"), 1234)
        self.assertEqual(bb_rec.parse_comment_id(" #1234 "), 1234)

    def test_comment_anchor_url(self):
        self.assertEqual(
            bb_rec.parse_comment_id(
                "https://bitbucket.org/ws/slug/pull-requests/42#comment-987654"
            ),
            987654,
        )

    def test_invalid_raises(self):
        with self.assertRaises(ValueError):
            bb_rec.parse_comment_id("nope")


class TestParseArgs(unittest.TestCase):
    def _base(self):
        return ["--workspace", "ws", "--slug", "slug", "--pr-id", "42",
                "--comment-id", "1234"]

    def test_flags(self):
        ns = bb_rec.parse_args(self._base() + ["--dry-run"])
        self.assertEqual(ns.workspace, "ws")
        self.assertEqual(ns.slug, "slug")
        self.assertEqual(ns.pr_id, "42")
        self.assertEqual(ns.comment_id, ["1234"])
        self.assertTrue(ns.dry_run)

    def test_repeatable_comment_id(self):
        ns = bb_rec.parse_args(self._base() + ["--comment-id", "5678"])
        self.assertEqual(ns.comment_id, ["1234", "5678"])


class TestMain(unittest.TestCase):
    def _args(self, extra=()):
        return ["--workspace", "ws", "--slug", "slug", "--pr-id", "42",
                "--comment-id", "1234"] + list(extra)

    def test_dry_run_no_network(self):
        buf = io.StringIO()
        with mock.patch.object(bb_rec, "resolve_comment") as fn, mock.patch("sys.stdout", buf):
            rc = bb_rec.main(self._args(["--dry-run"]))
        self.assertEqual(rc, 0)
        fn.assert_not_called()
        self.assertIn("/pullrequests/42/comments/1234/resolve", buf.getvalue())

    def test_pr_url_accepted(self):
        buf = io.StringIO()
        args = ["--workspace", "ws", "--slug", "slug",
                "--pr-id", "https://bitbucket.org/ws/slug/pull-requests/77",
                "--comment-id", "https://bitbucket.org/ws/slug/pull-requests/77#comment-9",
                "--dry-run"]
        with mock.patch("sys.stdout", buf):
            rc = bb_rec.main(args)
        self.assertEqual(rc, 0)
        self.assertIn("/pullrequests/77/comments/9/resolve", buf.getvalue())

    def test_resolves_each_comment_id(self):
        calls = []
        buf = io.StringIO()
        with mock.patch.object(bb_rec, "load_config",
                               return_value=bb_rec.Creds("me@x.com", "T", None)), \
             mock.patch.object(bb_rec, "resolve_comment",
                               side_effect=lambda *a, **k: calls.append(a) or {}), \
             mock.patch("sys.stdout", buf):
            rc = bb_rec.main(self._args(["--comment-id", "5678"]))
        self.assertEqual(rc, 0)
        self.assertEqual([c[5] for c in calls], [1234, 5678])
        out = buf.getvalue()
        self.assertIn("1234", out)
        self.assertIn("5678", out)

    def test_invalid_pr_id_returns_1(self):
        rc = bb_rec.main(["--workspace", "ws", "--slug", "slug",
                          "--pr-id", "nope", "--comment-id", "1"])
        self.assertEqual(rc, 1)

    def test_invalid_comment_id_returns_1(self):
        rc = bb_rec.main(self._args() + ["--comment-id", "nope"])
        self.assertEqual(rc, 1)

    def test_config_error_returns_1(self):
        with mock.patch.object(bb_rec, "load_config",
                               side_effect=bb_rec.ConfigError("no creds")):
            rc = bb_rec.main(self._args())
        self.assertEqual(rc, 1)

    def test_pr_error_returns_1(self):
        with mock.patch.object(bb_rec, "load_config",
                               return_value=bb_rec.Creds("me@x.com", "T", None)), \
             mock.patch.object(bb_rec, "resolve_comment",
                               side_effect=bb_rec.PRError("boom")):
            rc = bb_rec.main(self._args())
        self.assertEqual(rc, 1)


if __name__ == "__main__":
    unittest.main()
