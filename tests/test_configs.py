import json
import os
import sys
import unittest

HERE = os.path.dirname(__file__)
sys.path.insert(0, os.path.join(HERE, "..", "unreal", "BIMjaViz", "Plugins", "BIMjaArchViz", "Content", "Python"))
from bimja_unreal.core import library, rules, job  # noqa: E402


class ConfigTests(unittest.TestCase):
    def test_example_rules_validate(self):
        r = json.load(open(os.path.join(HERE, "..", "config", "material-rules.example.json")))
        r["library"] = library.library_paths()
        rules.validate_rules(r)
        for rule in r["rules"]:
            self.assertIn(rule["material"], library.LIBRARY)
        self.assertIn(r["default"], library.LIBRARY)

    def test_example_job_options(self):
        o = json.load(open(os.path.join(HERE, "..", "config", "job-options.example.json")))
        plan = job.plan_job(r"D:\Exports\Hall.udatasmith", o)
        self.assertEqual(plan["name"], "Hall")
        self.assertIsNone(plan["render"])
        self.assertEqual(plan["optimise"], {"preset": "auto"})

    def test_mcp_json(self):
        m = json.load(open(os.path.join(HERE, "..", ".mcp.json")))
        self.assertEqual(m["mcpServers"]["unreal"]["url"], "http://127.0.0.1:8000/mcp")


if __name__ == "__main__":
    unittest.main()
