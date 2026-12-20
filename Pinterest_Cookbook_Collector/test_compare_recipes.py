import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import compare_recipes


class ComparisonTests(unittest.TestCase):
    def test_json_uses_rendered_ingredients_and_preserves_source_evidence(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "pages").mkdir()
            draft = {"recipe_id": "one", "directions": ["Bake."],
                     "ingredient_corrections": {"1 tsp salt": "1 tbsp salt"}}
            record = {"recipe_id": "one", "title": "Example", "ingredients": ["1 tsp salt"]}
            page = {"page_text": "Original page text", "text_truncated": True,
                    "recipe_data": [{"name": "Example", "recipeIngredient": ["1 tsp salt"],
                                     "recipeInstructions": ["Bake."]}, {"name": "Other"}]}
            for name, value in (("recipe_drafts.json", [draft]), ("recipes.json", [record]),
                                ("standardized_recipes.json", [record]), ("pages/one.json", page)):
                (root / name).write_text(json.dumps(value), encoding="utf-8")
            with patch("sys.argv", ["compare_recipes.py", "--out", str(root), "--all", "--format", "json"]):
                compare_recipes.main()
            result = json.loads((root / "recipe_comparisons.json").read_text(encoding="utf-8"))
            item = result["recipes"][0]
            self.assertEqual(item["cookbook"]["ingredients"], ["1 tbsp salt"])
            self.assertEqual(item["source"]["candidates"][0]["ingredients"], ["1 tsp salt"])
            self.assertEqual(item["source"]["page_text"], "Original page text")
            self.assertTrue(any("Multiple" in w for w in item["warnings"]))
            self.assertTrue(any("truncated" in w for w in item["warnings"]))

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
