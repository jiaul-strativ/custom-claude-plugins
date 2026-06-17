import tempfile
import unittest
from pathlib import Path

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


if __name__ == "__main__":
    unittest.main()
