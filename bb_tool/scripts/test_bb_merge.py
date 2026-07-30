import io
import json
import unittest
import urllib.error
from unittest import mock

import bb_merge


def _resp(payload):
    r = io.BytesIO(json.dumps(payload).encode())
    r.__enter__ = lambda s: s
    r.__exit__ = lambda s, *a: False
    return r


class TestBuildMergePayload(unittest.TestCase):
    def test_default_strategy(self):
        self.assertEqual(
            bb_merge.build_merge_payload("merge_commit"),
            {"merge_strategy": "merge_commit"},
        )

    def test_squash(self):
        self.assertEqual(
            bb_merge.build_merge_payload("squash"),
            {"merge_strategy": "squash"},
        )

    def test_close_source_true(self):
        p = bb_merge.build_merge_payload("merge_commit", close_source=True)
        self.assertEqual(p, {"merge_strategy": "merge_commit", "close_source_branch": True})

    def test_close_source_false(self):
        p = bb_merge.build_merge_payload("merge_commit", close_source=False)
        self.assertEqual(p, {"merge_strategy": "merge_commit", "close_source_branch": False})

    def test_close_source_none_omitted(self):
        self.assertNotIn("close_source_branch", bb_merge.build_merge_payload("merge_commit"))


class TestMergePr(unittest.TestCase):
    def test_posts_to_merge_endpoint(self):
        captured = {}

        def fake_urlopen(req):
            captured["url"] = req.full_url
            captured["auth"] = req.get_header("Authorization")
            captured["method"] = req.get_method()
            captured["body"] = req.data
            return _resp({"id": 42, "state": "MERGED"})

        result = bb_merge.merge_pr(
            "me@x.com", "TOKEN", "ws", "slug", 42,
            {"merge_strategy": "squash"}, urlopen=fake_urlopen,
        )
        self.assertEqual(result["state"], "MERGED")
        self.assertEqual(
            captured["url"],
            "https://api.bitbucket.org/2.0/repositories/ws/slug/pullrequests/42/merge",
        )
        self.assertTrue(captured["auth"].startswith("Basic "))
        self.assertEqual(captured["method"], "POST")
        self.assertEqual(json.loads(captured["body"].decode()), {"merge_strategy": "squash"})

    def test_409_maps_to_not_mergeable(self):
        def fake_urlopen(req):
            raise urllib.error.HTTPError(
                "u", 409, "Conflict", {}, io.BytesIO(b'{"error": "merge conflict"}')
            )

        with self.assertRaises(bb_merge.PRError) as ctx:
            bb_merge.merge_pr("me@x.com", "T", "ws", "slug", 9, {}, urlopen=fake_urlopen)
        msg = str(ctx.exception).lower()
        self.assertIn("409", msg)
        self.assertTrue("merge" in msg or "conflict" in msg)

    def test_404_maps_to_not_found(self):
        def fake_urlopen(req):
            raise urllib.error.HTTPError("u", 404, "Not Found", {}, io.BytesIO(b"nope"))

        with self.assertRaises(bb_merge.PRError) as ctx:
            bb_merge.merge_pr("me@x.com", "T", "ws", "slug", 9, {}, urlopen=fake_urlopen)
        self.assertIn("not found", str(ctx.exception).lower())

    def test_401_maps_to_scope(self):
        def fake_urlopen(req):
            raise urllib.error.HTTPError("u", 401, "Unauthorized", {}, io.BytesIO(b"bad"))

        with self.assertRaises(bb_merge.PRError) as ctx:
            bb_merge.merge_pr("me@x.com", "T", "ws", "slug", 9, {}, urlopen=fake_urlopen)
        msg = str(ctx.exception).lower()
        self.assertIn("401", msg)
        self.assertTrue("scope" in msg or "api token" in msg or "pullrequest" in msg)


class TestParseArgs(unittest.TestCase):
    def _base(self):
        return ["--workspace", "ws", "--slug", "slug", "--pr-id", "42"]

    def test_default_strategy(self):
        ns = bb_merge.parse_args(self._base())
        self.assertEqual(ns.strategy, "merge_commit")
        self.assertIsNone(ns.close_source)

    def test_strategy_choice(self):
        ns = bb_merge.parse_args(self._base() + ["--strategy", "fast_forward"])
        self.assertEqual(ns.strategy, "fast_forward")

    def test_invalid_strategy_rejected(self):
        with self.assertRaises(SystemExit):
            bb_merge.parse_args(self._base() + ["--strategy", "rebase"])

    def test_close_source_flags(self):
        self.assertTrue(bb_merge.parse_args(self._base() + ["--close-source"]).close_source)
        self.assertFalse(bb_merge.parse_args(self._base() + ["--no-close-source"]).close_source)


class TestMain(unittest.TestCase):
    def _args(self, extra):
        return ["--workspace", "ws", "--slug", "slug", "--pr-id", "42"] + extra

    def test_dry_run_no_network(self):
        buf = io.StringIO()
        with mock.patch.object(bb_merge, "merge_pr") as mp, mock.patch("sys.stdout", buf):
            rc = bb_merge.main(self._args(["--strategy", "squash", "--dry-run"]))
        self.assertEqual(rc, 0)
        mp.assert_not_called()
        out = buf.getvalue()
        self.assertIn("/pullrequests/42/merge", out)
        self.assertIn("squash", out)

    def test_invalid_pr_id_returns_1(self):
        rc = bb_merge.main(["--workspace", "ws", "--slug", "slug", "--pr-id", "nope"])
        self.assertEqual(rc, 1)

    def test_prints_merged_summary(self):
        buf = io.StringIO()
        with mock.patch.object(bb_merge, "load_config",
                               return_value=bb_merge.Creds("e", "t", None)), \
             mock.patch.object(bb_merge, "merge_pr",
                               return_value={"id": 42, "state": "MERGED", "title": "T"}), \
             mock.patch("sys.stdout", buf):
            rc = bb_merge.main(self._args([]))
        self.assertEqual(rc, 0)
        self.assertIn("MERGED", buf.getvalue())

    def test_config_error_returns_1(self):
        with mock.patch.object(bb_merge, "load_config",
                               side_effect=bb_merge.ConfigError("no creds")):
            rc = bb_merge.main(self._args([]))
        self.assertEqual(rc, 1)


if __name__ == "__main__":
    unittest.main()
