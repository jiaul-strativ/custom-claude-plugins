import unittest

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


if __name__ == "__main__":
    unittest.main()
