import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


class TestManifests(unittest.TestCase):
    def test_marketplace_lists_plugin(self):
        data = json.loads((ROOT / ".claude-plugin" / "marketplace.json").read_text())
        self.assertEqual(data["name"], "claude-custom-plugins")
        names = [p["name"] for p in data["plugins"]]
        self.assertIn("bb_tool", names)

    def test_plugin_manifest_valid(self):
        data = json.loads(
            (ROOT / "bb_tool" / ".claude-plugin" / "plugin.json").read_text()
        )
        self.assertEqual(data["name"], "bb_tool")
        self.assertRegex(data["version"], r"^\d+\.\d+\.\d+$")
        self.assertTrue(data["description"])


if __name__ == "__main__":
    unittest.main()
