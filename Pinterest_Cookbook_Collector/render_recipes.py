"""Generate a readable Markdown cookbook from locally saved recipe drafts."""
import argparse
import json
import re
import unicodedata
from pathlib import Path


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def ascii_text(text):
    fractions = {"\u00bd":"1/2", "\u00bc":"1/4", "\u00be":"3/4", "\u2153":"1/3", "\u2154":"2/3", "\u215b":"1/8", "\u215c":"3/8", "\u215d":"5/8", "\u215e":"7/8"}
    text = re.sub(r"(\d)([" + "".join(fractions) + r"])", r"\1 \2", text)
    for old, new in fractions.items():
        text = text.replace(old, new)
    for old, new in {"\u2013":"-", "\u2014":" - ", "\u2019":"'", "\u2018":"'", "\u201c":'"', "\u201d":'"', "\u00b0":" degrees ", "\u00ae":"(R)", "\u2122":"(TM)", "\u00b9":"1", "\u00b2":"2", "\u00b3":"3"}.items():
        text = text.replace(old, new)
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c))
    return text.encode("ascii", "strict").decode("ascii")


def review_notes(draft):
    notes = list(draft.get("review_notes") or [])
    if any("?" in step or "\ufffd" in step for step in draft["directions"]):
        notes.append("Possible damaged character in directions. Compare with the original source.")
    if draft.get("needs_review") and not notes:
        notes.append("Review flagged. No reason was recorded.")
    return notes


def render(root, output, review_only=False):
    recipes = read(root / "standardized_recipes.json")
    drafts = read(root / "recipe_drafts.json")
    index = {r["recipe_id"]: r for r in recipes}
    if len(index) != len(recipes) or len({d["recipe_id"] for d in drafts}) != len(drafts):
        raise ValueError("Duplicate recipe IDs; generation stopped.")
    missing = [d["recipe_id"] for d in drafts if d["recipe_id"] not in index]
    if missing:
        raise ValueError("Missing standardized recipes: " + ", ".join(missing))
    sections = ["# Recipes needing review" if review_only else "# Cookbook recipes"]
    flagged = 0
    for d in drafts:
        notes = review_notes(d)
        if review_only and not notes:
            continue
        r = index[d["recipe_id"]]
        lines = ["## " + d.get("title", r["title"]), "", d.get("introduction", ""), ""]
        details = [f"{label} {r[field]}" for label, field in (("Prep", "prep_time"), ("Cook", "cook_time"), ("Total", "total_time")) if r.get(field)]
        if r.get("servings"):
            details.append(r["servings"])
        if details:
            lines.extend([" | ".join(details), ""])
        lines.extend(["### Ingredients", ""])
        corrections = d.get("ingredient_corrections", {})
        omitted = d.get("omitted_ingredients", [])
        for original in list(corrections) + omitted:
            if r["ingredients"].count(original) != 1:
                raise ValueError("Ingredient correction no longer matches recipe " + d["recipe_id"] + ": " + original)
        for original in r["ingredients"]:
            if original in omitted:
                continue
            ingredient = corrections.get(original, original)
            if ingredient.startswith("## "):
                lines.extend(["", "**" + ingredient[3:] + "**", ""])
            else:
                lines.append("- " + ingredient)
        for ingredient in d.get("additional_ingredients", []):
            if ingredient.startswith("## "):
                lines.extend(["", "**" + ingredient[3:] + "**", ""])
            else:
                lines.append("- " + ingredient)
        lines.extend(["", "### Directions", ""])
        lines.extend(f"{i}. {step}" for i, step in enumerate(d["directions"], 1))
        credit = ", ".join(dict.fromkeys(x for x in (r.get("author"), r.get("publisher")) if x))
        url = r.get("final_url") or r.get("source_url")
        if credit and url:
            lines.extend(["", "Adapted from [" + credit + "](" + url + ")."])
        elif credit:
            lines.extend(["", "Adapted from " + credit + "."])
        if notes:
            flagged += 1
            lines.extend(["", "**Needs review**", ""] + ["- " + n for n in notes])
        sections.append("\n".join(lines))
    output.parent.mkdir(parents=True, exist_ok=True)
    tmp = output.with_name(output.name + ".tmp")
    tmp.write_text(ascii_text("\n\n---\n\n".join(sections) + "\n"), encoding="ascii")
    tmp.replace(output)
    print(f"Generated {len(sections) - 1} recipes in {output}. {flagged} need review.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("cookbook_data"))
    parser.add_argument("--file", type=Path, default=None)
    parser.add_argument("--needs-review", action="store_true", help="Only recipes with review flags or detected damaged text.")
    args = parser.parse_args()
    name = "cookbook_needs_review.md" if args.needs_review else "cookbook_recipes.md"
    render(args.out, args.file or args.out / name, args.needs_review)


if __name__ == "__main__":
    main()
