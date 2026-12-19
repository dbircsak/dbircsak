"""Export recipe titles to a CSV file for review and correction."""
import argparse
import csv
import json
from pathlib import Path

from render_recipes import ascii_text


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def export_titles(root, output):
    recipes = read_json(root / "standardized_recipes.json")
    drafts_path = root / "recipe_drafts.json"
    drafts = read_json(drafts_path) if drafts_path.exists() else []
    recipes_by_id = {recipe["recipe_id"]: recipe for recipe in recipes}
    if len(recipes_by_id) != len(recipes):
        raise ValueError("Duplicate recipe IDs in standardized recipes")
    draft_ids = [draft["recipe_id"] for draft in drafts]
    if len(set(draft_ids)) != len(draft_ids):
        raise ValueError("Duplicate recipe IDs in recipe drafts")
    missing = [recipe_id for recipe_id in draft_ids if recipe_id not in recipes_by_id]
    if missing:
        raise ValueError("Drafts missing standardized recipes: " + ", ".join(missing))
    draft_id_set = set(draft_ids)
    draft_by_id = {draft["recipe_id"]: draft for draft in drafts}
    ordered_ids = draft_ids + [r["recipe_id"] for r in recipes if r["recipe_id"] not in draft_id_set]

    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", encoding="ascii", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(["number", "recipe_id", "current_title", "corrected_title"])
        for number, recipe_id in enumerate(ordered_ids, 1):
            title = draft_by_id.get(recipe_id, {}).get("title", recipes_by_id[recipe_id]["title"])
            writer.writerow([number, recipe_id, ascii_text(title), ""])
    return len(ordered_ids)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("cookbook_data"), help="Directory containing recipe data")
    parser.add_argument("--file", type=Path, help="Output CSV path (default: cookbook_data/recipe_titles.csv)")
    args = parser.parse_args()
    output = args.file or args.out / "recipe_titles.csv"
    try:
        count = export_titles(args.out, output)
    except ValueError as exc:
        parser.error(str(exc))
    print(f"Exported {count} recipe titles to {output}")
    print("Enter suggested changes in the corrected_title column; leave unchanged titles blank.")


if __name__ == "__main__":
    main()
