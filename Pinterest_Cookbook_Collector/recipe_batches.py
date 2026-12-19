"""Prepare compact recipe batches without network or API calls."""
import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path("cookbook_data")

INSTRUCTIONS = """Write a concise original introduction and clear numbered directions for each recipe.
Never remove explicit ingredient quantities from directions. Preserve ingredient types and
preparation descriptions, whether ingredients are required or optional, pan sizes, yields,
portion sizes, cooking techniques, temperatures, timing, order, and storage and refrigeration
instructions. Do not introduce unsupported ingredients or techniques. Use Fahrenheit as
the primary temperature unit; flag missing or ambiguous temperature units rather than guessing.
Flag conflicting source information and other missing or uncertain details instead of guessing.
Remove conversational filler, not cooking information. Keep ingredients unchanged in the
source data. Return JSON objects with recipe_id, introduction, directions, needs_review
(boolean), and review_notes (array of concise reasons)."""

def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limit", type=int, default=10)
    args = parser.parse_args()
    if args.limit < 1:
        parser.error("--limit must be positive")
    recipes = read(ROOT / "ai_input.json")
    drafts_path = ROOT / "recipe_drafts.json"
    drafts = read(drafts_path) if drafts_path.exists() else []
    completed = {r["recipe_id"] for r in drafts}
    pending = [r for r in recipes if r["recipe_id"] not in completed]
    batch = pending[:args.limit]
    result = {"instructions": INSTRUCTIONS, "recipes": batch}
    payload = json.dumps(result, ensure_ascii=False, separators=(",", ":")) + "\n"
    target = ROOT / "recipe_batch.json"
    target.write_text(payload, encoding="utf-8")
    print(f"Prepared {len(batch)} recipes; {len(pending)} remain, including this batch.")
    print(f"{len(payload)} characters. Offline estimate only: roughly {len(payload)//4} input tokens; actual usage varies.")
    print("Saved", target)
    print("Completed drafts are read from recipe_drafts.json.")

if __name__ == "__main__":
    main()
