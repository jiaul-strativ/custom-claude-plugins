import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


class TestManifests(unittest.TestCase):
    def test_marketplace_lists_plugin(self):
        data = json.loads((ROOT / ".claude-plugin" / "marketplace.json").read_text())
        self.assertEqual(data["name"], "strativ-claude-plugins")
        names = [p["name"] for p in data["plugins"]]
        self.assertIn("bitbucket-pr", names)

    def test_plugin_manifest_valid(self):
        data = json.loads(
            (ROOT / "bitbucket-pr" / ".claude-plugin" / "plugin.json").read_text()
        )
        self.assertEqual(data["name"], "bitbucket-pr")
        self.assertRegex(data["version"], r"^\d+\.\d+\.\d+$")
        self.assertTrue(data["description"])


if __name__ == "__main__":
    unittest.main()
