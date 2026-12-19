import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import compare_recipes


class ComparisonTests(unittest.TestCase):
    def test_fahrenheit_temperature_after_oven_reduction_is_detected(self):
        self.assertIn("350", compare_recipes.temperatures("Lower oven to 350 F."))
        self.assertIn("425", compare_recipes.temperatures("Preheat oven to 425 degrees."))

    def test_report_matches_cookbook_review_criteria(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            drafts = [
                {"recipe_id": "clean", "directions": ["Bake."], "needs_review": False},
                {"recipe_id": "flag", "directions": ["Cook."], "needs_review": True},
                {"recipe_id": "note", "directions": ["Mix."], "review_notes": ["Check timing."]},
                {"recipe_id": "damaged", "directions": ["Bake at ? degrees."]},
            ]
            records = [{"recipe_id": d["recipe_id"], "title": d["recipe_id"]} for d in drafts]
            for name, value in (("recipe_drafts.json", drafts), ("recipes.json", records)):
                (root / name).write_text(json.dumps(value), encoding="utf-8")
            with patch("sys.argv", ["compare_recipes.py", "--out", str(root)]):
                compare_recipes.main()
            report = (root / "recipe_comparisons.html").read_text(encoding="utf-8")
            self.assertNotIn("<h2>clean</h2>", report)
            for rid in ("flag", "note", "damaged"):
                self.assertIn(f"<h2>{rid}</h2>", report)
            self.assertIn("Possible damaged character", report)
            with patch("sys.argv", ["compare_recipes.py", "--out", str(root), "--all"]):
                compare_recipes.main()
            report = (root / "recipe_comparisons.html").read_text(encoding="utf-8")
            for rid in ("clean", "flag", "note", "damaged"):
                self.assertIn(f"<h2>{rid}</h2>", report)


if __name__ == "__main__":
    unittest.main()
