import io
import json
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

import bb_update


def _resp(payload):
    r = io.BytesIO(json.dumps(payload).encode())
    r.__enter__ = lambda s: s
    r.__exit__ = lambda s, *a: False
    return r


class TestBuildUpdatePayload(unittest.TestCase):
    def test_title_only(self):
        p = bb_update.build_update_payload(title="New title")
        self.assertEqual(p, {"title": "New title"})

    def test_description_only(self):
        p = bb_update.build_update_payload(description="Body")
        self.assertEqual(p, {"description": "Body"})

    def test_dest_maps_to_destination_branch(self):
        p = bb_update.build_update_payload(dest="main")
        self.assertEqual(p, {"destination": {"branch": {"name": "main"}}})

    def test_draft_true_and_false(self):
        self.assertEqual(bb_update.build_update_payload(draft=True), {"draft": True})
        self.assertEqual(bb_update.build_update_payload(draft=False), {"draft": False})

    def test_draft_none_omitted(self):
        self.assertEqual(bb_update.build_update_payload(draft=None), {})

    def test_multiple_fields(self):
        p = bb_update.build_update_payload(title="T", description="D", dest="dev", draft=True)
        self.assertEqual(p, {
            "title": "T",
            "description": "D",
            "destination": {"branch": {"name": "dev"}},
            "draft": True,
        })

    def test_empty(self):
        self.assertEqual(bb_update.build_update_payload(), {})


class TestUpdatePr(unittest.TestCase):
    def test_puts_with_basic_auth(self):
        captured = {}

        def fake_urlopen(req):
            captured["url"] = req.full_url
            captured["auth"] = req.get_header("Authorization")
            captured["method"] = req.get_method()
            captured["body"] = req.data
            return _resp({"id": 42, "title": "New"})

        result = bb_update.update_pr(
            "me@x.com", "TOKEN", "ws", "slug", 42, {"title": "New"}, urlopen=fake_urlopen
        )
        self.assertEqual(result["title"], "New")
        self.assertEqual(
            captured["url"],
            "https://api.bitbucket.org/2.0/repositories/ws/slug/pullrequests/42",
        )
        self.assertTrue(captured["auth"].startswith("Basic "))
        self.assertEqual(captured["method"], "PUT")
        self.assertEqual(json.loads(captured["body"].decode()), {"title": "New"})

    def test_404_maps_to_not_found(self):
        def fake_urlopen(req):
            raise urllib.error.HTTPError("u", 404, "Not Found", {}, io.BytesIO(b"nope"))

        with self.assertRaises(bb_update.PRError) as ctx:
            bb_update.update_pr("me@x.com", "T", "ws", "slug", 9, {"title": "x"}, urlopen=fake_urlopen)
        self.assertIn("not found", str(ctx.exception).lower())

    def test_400_maps_to_prerror(self):
        def fake_urlopen(req):
            raise urllib.error.HTTPError(
                "u", 400, "Bad", {}, io.BytesIO(b'{"error": "bad dest"}')
            )

        with self.assertRaises(bb_update.PRError) as ctx:
            bb_update.update_pr("me@x.com", "T", "ws", "slug", 9, {"title": "x"}, urlopen=fake_urlopen)
        self.assertIn("400", str(ctx.exception))

    def test_401_maps_to_scope(self):
        def fake_urlopen(req):
            raise urllib.error.HTTPError("u", 401, "Unauthorized", {}, io.BytesIO(b"bad"))

        with self.assertRaises(bb_update.PRError) as ctx:
            bb_update.update_pr("me@x.com", "T", "ws", "slug", 9, {"title": "x"}, urlopen=fake_urlopen)
        msg = str(ctx.exception).lower()
        self.assertIn("401", msg)
        self.assertTrue("scope" in msg or "api token" in msg or "pullrequest" in msg)


class TestParseArgs(unittest.TestCase):
    def _base(self):
        return ["--workspace", "ws", "--slug", "slug", "--pr-id", "42"]

    def test_title_and_dest(self):
        ns = bb_update.parse_args(self._base() + ["--title", "T", "--dest", "main"])
        self.assertEqual(ns.title, "T")
        self.assertEqual(ns.dest, "main")
        self.assertIsNone(ns.draft)

    def test_draft_flag(self):
        ns = bb_update.parse_args(self._base() + ["--draft"])
        self.assertTrue(ns.draft)

    def test_no_draft_flag(self):
        ns = bb_update.parse_args(self._base() + ["--no-draft"])
        self.assertFalse(ns.draft)

    def test_draft_default_none(self):
        ns = bb_update.parse_args(self._base() + ["--title", "T"])
        self.assertIsNone(ns.draft)


class TestMain(unittest.TestCase):
    def _args(self, extra):
        return ["--workspace", "ws", "--slug", "slug", "--pr-id", "42"] + extra

    def test_nothing_to_update_returns_1(self):
        rc = bb_update.main(self._args([]))
        self.assertEqual(rc, 1)

    def test_invalid_pr_id_returns_1(self):
        rc = bb_update.main(["--workspace", "ws", "--slug", "slug", "--pr-id", "nope", "--title", "T"])
        self.assertEqual(rc, 1)

    def test_dry_run_no_network(self):
        buf = io.StringIO()
        with mock.patch.object(bb_update, "update_pr") as up, mock.patch("sys.stdout", buf):
            rc = bb_update.main(self._args(["--title", "New", "--dry-run"]))
        self.assertEqual(rc, 0)
        up.assert_not_called()
        out = buf.getvalue()
        self.assertIn("/pullrequests/42", out)
        self.assertIn("New", out)

    def test_description_file_read(self):
        d = tempfile.mkdtemp()
        f = Path(d) / "desc.txt"
        f.write_text("From file body")
        buf = io.StringIO()
        with mock.patch("sys.stdout", buf):
            rc = bb_update.main(self._args(["--description-file", str(f), "--dry-run"]))
        self.assertEqual(rc, 0)
        self.assertIn("From file body", buf.getvalue())

    def test_config_error_returns_1(self):
        with mock.patch.object(bb_update, "load_config",
                               side_effect=bb_update.ConfigError("no creds")):
            rc = bb_update.main(self._args(["--title", "T"]))
        self.assertEqual(rc, 1)


if __name__ == "__main__":
    unittest.main()
