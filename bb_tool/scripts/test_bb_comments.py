import io
import json
import unittest
import urllib.error
from unittest import mock

import bb_comments


def _resp(payload):
    r = io.BytesIO(json.dumps(payload).encode())
    r.__enter__ = lambda s: s
    r.__exit__ = lambda s, *a: False
    return r


class TestKeepUnresolved(unittest.TestCase):
    def _c(self, **kw):
        base = {"id": 1, "content": {"raw": "hi"}}
        base.update(kw)
        return base

    def test_keeps_plain_comment(self):
        out = bb_comments.keep_unresolved([self._c(id=1)])
        self.assertEqual([c["id"] for c in out], [1])

    def test_drops_deleted(self):
        out = bb_comments.keep_unresolved([self._c(id=1, deleted=True)])
        self.assertEqual(out, [])

    def test_drops_resolved(self):
        resolved = self._c(id=1, resolution={"type": "pullrequest_comment_resolution"})
        self.assertEqual(bb_comments.keep_unresolved([resolved]), [])

    def test_null_resolution_is_kept(self):
        out = bb_comments.keep_unresolved([self._c(id=1, resolution=None)])
        self.assertEqual([c["id"] for c in out], [1])

    def test_drops_pending(self):
        out = bb_comments.keep_unresolved([self._c(id=1, pending=True)])
        self.assertEqual(out, [])

    def test_mixed(self):
        comments = [
            self._c(id=1),
            self._c(id=2, deleted=True),
            self._c(id=3, resolution={"type": "x"}),
            self._c(id=4, pending=True),
            self._c(id=5, resolution=None),
        ]
        self.assertEqual([c["id"] for c in bb_comments.keep_unresolved(comments)], [1, 5])


class TestFormatComments(unittest.TestCase):
    def test_inline_and_general(self):
        comments = [
            {
                "id": 12345,
                "user": {"display_name": "Jane Doe"},
                "created_on": "2026-07-20T10:00:00Z",
                "content": {"raw": "Please rename this variable."},
                "inline": {"path": "src/app.py", "to": 42},
            },
            {
                "id": 12346,
                "user": {"display_name": "John Roe"},
                "created_on": "2026-07-21T09:00:00Z",
                "content": {"raw": "LGTM overall."},
            },
        ]
        out = bb_comments.format_comments(comments)
        self.assertIn("#12345", out)
        self.assertIn("Jane Doe", out)
        self.assertIn("src/app.py:42", out)
        self.assertIn("Please rename this variable.", out)
        self.assertIn("#12346", out)
        self.assertIn("(general)", out)


class TestListComments(unittest.TestCase):
    def test_follows_pagination(self):
        page2 = "https://api.bitbucket.org/2.0/repositories/ws/slug/pullrequests/42/comments?page=2"
        pages = {
            "start": {"values": [{"id": 1}], "next": page2},
            page2: {"values": [{"id": 2}]},
        }
        seen = []

        def fake_urlopen(req):
            seen.append(req.full_url)
            key = page2 if req.full_url == page2 else "start"
            return _resp(pages[key])

        out = bb_comments.list_comments(
            "me@x.com", "TOKEN", "ws", "slug", 42, urlopen=fake_urlopen
        )
        self.assertEqual([c["id"] for c in out], [1, 2])
        self.assertEqual(seen[0].split("?")[0],
                         "https://api.bitbucket.org/2.0/repositories/ws/slug/pullrequests/42/comments")

    def test_404_maps_to_not_found(self):
        def fake_urlopen(req):
            raise urllib.error.HTTPError("u", 404, "Not Found", {}, io.BytesIO(b"nope"))

        with self.assertRaises(bb_comments.PRError) as ctx:
            bb_comments.list_comments("me@x.com", "T", "ws", "slug", 9, urlopen=fake_urlopen)
        self.assertIn("not found", str(ctx.exception).lower())

    def test_401_maps_to_scope(self):
        def fake_urlopen(req):
            raise urllib.error.HTTPError("u", 401, "Unauthorized", {}, io.BytesIO(b"bad"))

        with self.assertRaises(bb_comments.PRError) as ctx:
            bb_comments.list_comments("me@x.com", "T", "ws", "slug", 9, urlopen=fake_urlopen)
        msg = str(ctx.exception).lower()
        self.assertIn("401", msg)
        self.assertTrue("scope" in msg or "api token" in msg or "pullrequest" in msg)


class TestParseArgs(unittest.TestCase):
    def _base(self):
        return ["--workspace", "ws", "--slug", "slug", "--pr-id", "42"]

    def test_flags(self):
        ns = bb_comments.parse_args(self._base() + ["--dry-run"])
        self.assertEqual(ns.workspace, "ws")
        self.assertEqual(ns.pr_id, "42")
        self.assertTrue(ns.dry_run)


class TestMain(unittest.TestCase):
    def _args(self, extra):
        return ["--workspace", "ws", "--slug", "slug", "--pr-id", "42"] + extra

    def test_dry_run_no_network(self):
        buf = io.StringIO()
        with mock.patch.object(bb_comments, "list_comments") as lc, mock.patch("sys.stdout", buf):
            rc = bb_comments.main(self._args(["--dry-run"]))
        self.assertEqual(rc, 0)
        lc.assert_not_called()
        self.assertIn("/pullrequests/42/comments", buf.getvalue())

    def test_invalid_pr_id_returns_1(self):
        rc = bb_comments.main(["--workspace", "ws", "--slug", "slug", "--pr-id", "nope"])
        self.assertEqual(rc, 1)

    def test_no_comments_message(self):
        buf = io.StringIO()
        with mock.patch.object(bb_comments, "load_config",
                               return_value=bb_comments.Creds("e", "t", None)), \
             mock.patch.object(bb_comments, "list_comments", return_value=[]), \
             mock.patch("sys.stdout", buf):
            rc = bb_comments.main(self._args([]))
        self.assertEqual(rc, 0)
        self.assertIn("no unresolved comments", buf.getvalue().lower())

    def test_config_error_returns_1(self):
        with mock.patch.object(bb_comments, "load_config",
                               side_effect=bb_comments.ConfigError("no creds")):
            rc = bb_comments.main(self._args([]))
        self.assertEqual(rc, 1)


if __name__ == "__main__":
    unittest.main()
