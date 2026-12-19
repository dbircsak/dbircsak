"""Apply edited title CSV entries to persistent cookbook drafts."""
import argparse
import csv
from pathlib import Path

import collect_recipes as app
from render_recipes import ascii_text


def apply_titles(root, csv_path):
    recipes = app.read_rows(root / "standardized_recipes.json")
    drafts = app.read_rows(root / "recipe_drafts.json")
    source = {r["recipe_id"]: r for r in recipes}
    by_id = {d["recipe_id"]: d for d in drafts}
    if len(source) != len(recipes) or len(by_id) != len(drafts):
        raise ValueError("Duplicate recipe IDs in recipe data")
    with csv_path.open(encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)
        if not {"recipe_id", "current_title", "corrected_title"}.issubset(reader.fieldnames or []):
            raise ValueError("CSV must include recipe_id, current_title, and corrected_title columns")
        rows = list(reader)
    seen = set()
    changes = []
    for row in rows:
        rid = row["recipe_id"].strip()
        if rid in seen:
            raise ValueError("Duplicate recipe ID in CSV: " + rid)
        seen.add(rid)
        if rid not in by_id or rid not in source:
            raise ValueError("Recipe ID not found in both drafts and source data: " + rid)
        source_title = ascii_text(source[rid]["title"])
        previous_title = ascii_text(by_id[rid].get("title", source_title))
        csv_title = ascii_text(row["current_title"].strip())
        if csv_title not in (source_title, previous_title):
            raise ValueError("Current title does not match recipe " + rid + ": " + csv_title)
        replacement = row["corrected_title"].strip()
        if replacement:
            replacement = ascii_text(replacement)
            if not replacement.strip():
                raise ValueError("Corrected title is empty after conversion: " + rid)
            if replacement != previous_title:
                changes.append((rid, replacement))
    for rid, replacement in changes:
        by_id[rid]["title"] = replacement
    if changes:
        app.save_json(root / "recipe_drafts.json", drafts)
    return len(rows), len(changes)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path, help="CSV containing edited titles")
    parser.add_argument("--out", type=Path, default=Path("cookbook_data"), help="Directory containing recipe data")
    args = parser.parse_args()
    try:
        rows, changed = apply_titles(args.out, args.file)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    print(f"Checked {rows} titles; updated {changed} cookbook titles.")
    print("Regenerate the cookbook and comparison report to see the changes.")


if __name__ == "__main__":
    main()
