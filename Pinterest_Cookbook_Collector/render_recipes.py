"""Generate a readable Markdown cookbook from locally saved recipe drafts."""
import argparse
import hashlib
import json
import os
import re
import unicodedata
from pathlib import Path
from urllib.parse import quote, urlsplit

SECTION_ORDER = (
    "Breakfast and Brunch", "Appetizers and Snacks", "Soups and Stews",
    "Salads", "Main Dishes", "Sides", "Breads", "Desserts and Sweets",
    "Sauces and Drinks", "Other",
)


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


def recipe_notes(draft):
    """Return numbered, reader-facing notes, separate from editorial review flags."""
    notes = draft.get('recipe_notes', [])
    if not isinstance(notes, list):
        raise ValueError('Recipe notes must be a list for recipe ' + draft['recipe_id'])
    seen = set()
    for note in notes:
        if not isinstance(note, dict):
            raise ValueError('Invalid recipe note for recipe ' + draft['recipe_id'])
        marker, text = note.get('marker'), note.get('text')
        if (not isinstance(marker, str) or not re.fullmatch(r'[1-9]\d*', marker)
                or marker in seen or not isinstance(text, str) or not text.strip()):
            raise ValueError('Invalid recipe note for recipe ' + draft['recipe_id'])
        seen.add(marker)
    return notes


def qr_image(root, output, url):
    try:
        parsed = urlsplit(url)
        if parsed.scheme not in ("http", "https") or not parsed.hostname or parsed.username or parsed.password:
            return None
    except ValueError:
        return None
    try:
        import segno
    except ImportError as exc:
        raise RuntimeError("QR code generation requires Segno. Run: python -m pip install segno") from exc
    folder = root / "recipe_qr_codes"
    folder.mkdir(parents=True, exist_ok=True)
    filename = hashlib.sha256(url.encode("utf-8")).hexdigest() + ".svg"
    target = folder / filename
    if not target.exists():
        segno.make_qr(url, error="m").save(target, scale=4, border=4)
    return quote(Path(os.path.relpath(target, output.parent)).as_posix(), safe="/.-_")


def markdown_as_text(text):
    text = re.sub(r"(?m)^#{1,6} +", "", text)
    text = re.sub(r"\*\*(.*?)\*\*", r"\1", text)
    text = re.sub(r"(?m)^- \[([^\]]+)\]\(#[^)]+\)$", r"- \1", text)
    text = re.sub(r"(?m)^Adapted from \[(.*?)\]\((.*)\)\.$", r"Adapted from \1: \2", text)
    return text


def format_family_markdown(family):
    """Add Markdown structure without changing the supplied recipe wording."""
    headings = {'Ingredients:', 'Directions:', 'Dressing:', 'Raisin filling:',
                'Crumb mixture:', 'Glaze:'}
    formatted = []
    for line in family.splitlines(keepends=True):
        content = line.rstrip('\r\n')
        if content == 'FAMILY RECIPE COLLECTION':
            line = '# ' + line
        elif re.fullmatch(r'=+', content):
            continue
        elif content == 'CONTENTS':
            line = '## ' + line
        elif re.fullmatch(r'\d+\. [A-Z][A-Z -]*', content):
            line = '## ' + line
        elif content in headings:
            line = '### ' + line
        formatted.append(line)
    return ''.join(formatted)


def render(root, output, review_only=False, include_qr=True, output_format="markdown", include_family=False):
    if output_format not in ("markdown", "text", "json"):
        raise ValueError("Unknown output format: " + output_format)
    # Plain text can show source URLs but cannot embed QR images.
    include_qr = include_qr and output_format == "markdown"
    recipes = read(root / "standardized_recipes.json")
    drafts = read(root / "recipe_drafts.json")
    index = {r["recipe_id"]: r for r in recipes}
    if len(index) != len(recipes) or len({d["recipe_id"] for d in drafts}) != len(drafts):
        raise ValueError("Duplicate recipe IDs; generation stopped.")
    missing = [d["recipe_id"] for d in drafts if d["recipe_id"] not in index]
    if missing:
        raise ValueError("Missing standardized recipes: " + ", ".join(missing))
    sections = ["# Recipes needing review" if review_only else "# Cookbook recipes"]
    grouped = {name: [] for name in SECTION_ORDER}
    grouped_json = {name: [] for name in SECTION_ORDER}
    assignments_path = root / "recipe_sections.json"
    assignments = read(assignments_path) if assignments_path.exists() else {}
    if not isinstance(assignments, dict):
        raise ValueError("Recipe section assignments must be a JSON object")
    invalid = sorted({v for v in assignments.values() if v not in SECTION_ORDER})
    if invalid:
        raise ValueError("Unknown recipe sections: " + ", ".join(invalid))
    subcategory_path = root / "recipe_subcategory_assignments.json"
    subcategories = {}
    if subcategory_path.exists():
        rows = read(subcategory_path)
        if not isinstance(rows, list):
            raise ValueError("Subcategory assignments must be a JSON array")
        for row in rows:
            if not isinstance(row, dict):
                raise ValueError("Each subcategory assignment must be an object")
            rid = row.get("recipe_id")
            if rid is None and row.get("category") == "Family Recipes":
                continue
            if not isinstance(rid, str) or rid not in index:
                raise ValueError("Unknown recipe ID in subcategory assignments: " + str(rid))
            if rid in subcategories:
                raise ValueError("Duplicate subcategory assignment: " + rid)
            if row.get("category") != assignments.get(rid, "Other"):
                raise ValueError("Subcategory category does not match section for recipe " + rid)
            subcategory = row.get("subcategory")
            if subcategory is not None and (not isinstance(subcategory, str) or not subcategory.strip()):
                raise ValueError("Invalid subcategory for recipe " + rid)
            subcategories[rid] = subcategory.strip() if subcategory else None
    sections_with_subcategories = {assignments.get(rid, "Other") for rid, value in subcategories.items() if value}
    flagged = 0
    for d in drafts:
        notes = review_notes(d)
        reader_notes = recipe_notes(d)
        source_notes = d.get('source_notes', [])
        if not isinstance(source_notes, list) or any(not isinstance(note, str) or not note.strip() for note in source_notes):
            raise ValueError('Invalid source notes for recipe ' + d['recipe_id'])
        if review_only and not notes:
            continue
        r = dict(index[d["recipe_id"]])
        for field in ("prep_time", "cook_time", "total_time", "servings"):
            key = field + "_override"
            if key in d:
                override = d[key]
                if not isinstance(override, str) or not override.strip():
                    raise ValueError("Invalid " + field + " override for recipe " + d["recipe_id"])
                r[field] = override
        subcategory = subcategories.get(d["recipe_id"])
        nested = not review_only and assignments.get(d["recipe_id"], "Other") in sections_with_subcategories
        recipe_heading = "### " if nested else "## "
        ingredient_heading = "#### " if nested else "### "
        lines = [recipe_heading + d.get("title", r["title"]), "", d.get("introduction", ""), ""]
        details = [f"{label} {r[field]}" for label, field in (("Prep", "prep_time"), ("Cook", "cook_time"), ("Total", "total_time")) if r.get(field)]
        if r.get("servings"):
            details.append(r["servings"])
        if details:
            lines.extend([" | ".join(details), ""])
        lines.extend([ingredient_heading + "Ingredients", ""])
        corrections = d.get("ingredient_corrections", {})
        omitted = d.get("omitted_ingredients", [])
        ingredient_headings = d.get("ingredient_headings", {})
        indexed_headings = {}
        for item in d.get("ingredient_headings_by_index", []):
            position = item.get("index")
            if (not isinstance(position, int) or isinstance(position, bool) or position < 0
                    or position >= len(r["ingredients"]) or position in indexed_headings
                    or r["ingredients"][position] != item.get("expected")):
                raise ValueError("Ingredient heading no longer matches recipe " + d["recipe_id"])
            indexed_headings[position] = item.get("heading")
        for original in list(corrections) + omitted + list(ingredient_headings):
            if r["ingredients"].count(original) != 1:
                raise ValueError("Ingredient correction no longer matches recipe " + d["recipe_id"] + ": " + original)
        json_ingredients = []
        for position, original in enumerate(r["ingredients"]):
            if original in omitted:
                continue
            if original in ingredient_headings or position in indexed_headings:
                if original in ingredient_headings and position in indexed_headings:
                    raise ValueError("Duplicate ingredient heading for recipe " + d["recipe_id"])
                heading = ingredient_headings.get(original) if original in ingredient_headings else indexed_headings[position]
                if not isinstance(heading, str) or not heading.strip():
                    raise ValueError("Invalid ingredient heading for recipe " + d["recipe_id"])
                json_ingredients.append(ascii_text("## " + heading))
                lines.extend(["", "**" + heading + "**", ""])
            ingredient = corrections.get(original, original)
            json_ingredients.append(ascii_text(ingredient))
            if ingredient.startswith("## "):
                lines.extend(["", "**" + ingredient[3:] + "**", ""])
            else:
                lines.append("- " + ingredient)
        for ingredient in d.get("additional_ingredients", []):
            json_ingredients.append(ascii_text(ingredient))
            if ingredient.startswith("## "):
                lines.extend(["", "**" + ingredient[3:] + "**", ""])
            else:
                lines.append("- " + ingredient)
        lines.extend(["", ingredient_heading + "Directions", ""])
        lines.extend(f"{i}. {step}" for i, step in enumerate(d["directions"], 1))
        if reader_notes:
            lines.extend(["", ingredient_heading + "Notes", ""])
            lines.extend(f"[{note['marker']}] {note['text']}" for note in reader_notes)
        if source_notes:
            lines.extend(["", ingredient_heading + "Source note", ""])
            lines.extend(source_notes)
        credit = ", ".join(dict.fromkeys(x for x in (r.get("author"), r.get("publisher")) if x))
        url = r.get("final_url") or r.get("source_url")
        if credit and url:
            lines.extend(["", "Adapted from [" + credit + "](" + url + ")."])
        elif credit:
            lines.extend(["", "Adapted from " + credit + "."])
        if include_qr and url:
            qr = qr_image(root, output, url)
            if qr:
                lines.extend(["", "![QR code: original recipe page](" + qr + ")"])
        if notes:
            flagged += 1
            lines.extend(["", "**Needs review**", ""] + ["- " + n for n in notes])
        if output_format == "json":
            grouped_json[assignments.get(d["recipe_id"], "Other")].append({
                "recipe_id": d["recipe_id"],
                "subcategory": ascii_text(subcategory) if subcategory else subcategory,
                "title": ascii_text(d.get("title", r["title"])),
                "introduction": ascii_text(d.get("introduction", "")),
                "prep_time": ascii_text(r["prep_time"]) if r.get("prep_time") else r.get("prep_time"),
                "cook_time": ascii_text(r["cook_time"]) if r.get("cook_time") else r.get("cook_time"),
                "total_time": ascii_text(r["total_time"]) if r.get("total_time") else r.get("total_time"),
                "servings": ascii_text(r["servings"]) if r.get("servings") else r.get("servings"),
                "ingredients": json_ingredients,
                "directions": [ascii_text(step) for step in d["directions"]],
                "author": ascii_text(r["author"]) if r.get("author") else r.get("author"),
                "publisher": ascii_text(r["publisher"]) if r.get("publisher") else r.get("publisher"),
                "source_url": url, "needs_review": bool(notes),
                "recipe_notes": [{"marker": note["marker"], "text": ascii_text(note["text"])} for note in reader_notes],
                "source_notes": [ascii_text(note) for note in source_notes],
                "review_notes": [ascii_text(note) for note in notes],
            })
        if review_only:
            sections.append("\n".join(lines))
        else:
            title = d.get("title", r["title"])
            grouped[assignments.get(d["recipe_id"], "Other")].append((subcategory, title, "\n".join(lines)))
    output.parent.mkdir(parents=True, exist_ok=True)
    tmp = output.with_name(output.name + ".tmp")
    if output_format == "json":
        json_sections = []
        family_path = root / "family_recipes.txt"
        if include_family and not review_only and family_path.exists():
            family = family_path.read_text(encoding="utf-8-sig")
            matches = list(re.finditer(r"(?m)^\d+\. [A-Z][A-Z -]*$", family))
            if not matches:
                raise ValueError("No family recipe headings found; family text was not exported")
            family_recipes = []
            for i, match in enumerate(matches):
                end = matches[i + 1].start() if i + 1 < len(matches) else len(family)
                family_recipes.append({"title": match.group().partition(". ")[2],
                                       "text": family[match.start():end]})
            json_sections.append({"name": "Family Recipes", "source_text": family,
                                  "recipes": family_recipes})
        for name in SECTION_ORDER:
            if grouped_json[name]:
                entries = sorted(grouped_json[name], key=lambda item: (item["subcategory"] is None, (item["subcategory"] or "").casefold(), item["title"].casefold()))
                json_sections.append({"name": name, "recipes": entries})
        tmp.write_text(json.dumps({"sections": json_sections}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        tmp.replace(output)
        count = sum(len(section["recipes"]) for section in json_sections)
        print(f"Generated {count} recipes in {output}. {flagged} need review.")
        return
    body = ascii_text("\n\n---\n\n".join(sections) + "\n")
    if review_only and output_format == "text":
        body = markdown_as_text(body)
    family_path = root / "family_recipes.txt"
    if not review_only:
        body = "# Cookbook recipes\n\n" if output_format == "markdown" else "Cookbook recipes\n\n"
        if include_family and family_path.exists():
            family = family_path.read_text(encoding="utf-8-sig")
            if output_format == "markdown":
                body += format_family_markdown(family)
            else:
                body += family
            if not family.endswith("\n"):
                body += "\n"
            body += "\n---\n\n"
        present = [name for name in SECTION_ORDER if grouped[name]]
        contents = "## Contents\n\n" + "\n".join(
            "- [" + name + "](#" + name.lower().replace(" ", "-") + ")" for name in present
        ) + "\n\n"
        body += contents if output_format == "markdown" else markdown_as_text(contents)
        for name in present:
            entries = sorted(grouped[name], key=lambda item: (item[0] is None, ascii_text(item[0] or "").casefold(), ascii_text(item[1]).casefold()))
            parts = []
            previous = object()
            for subcategory, _, text in entries:
                if subcategory != previous:
                    if subcategory:
                        parts.append("## " + subcategory)
                    elif any(item[0] is not None for item in entries):
                        parts.append("## Other")
                    previous = subcategory
                parts.append(text)
            section = ascii_text("\n\n---\n\n# " + name + "\n\n" + "\n\n---\n\n".join(parts))
            body += section if output_format == "markdown" else markdown_as_text(section)
        body += "\n"
    tmp.write_text(ascii_text(body), encoding="utf-8")
    tmp.replace(output)
    count = len(sections) - 1 if review_only else sum(map(len, grouped.values()))
    print(f"Generated {count} recipes in {output}. {flagged} need review.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("cookbook_data"))
    parser.add_argument("--file", type=Path, default=None)
    parser.add_argument("--needs-review", action="store_true", help="Only recipes with review flags or detected damaged text.")
    parser.add_argument("--no-qr", action="store_true", help="Omit QR codes and do not require Segno.")
    parser.add_argument("--include-family", action="store_true", help="Include the saved family recipes at the front.")
    parser.add_argument("--format", choices=("markdown", "text", "json"), default="markdown", help="Output format (default: markdown).")
    args = parser.parse_args()
    name = "cookbook_needs_review" if args.needs_review else "cookbook_recipes"
    name += {"text": ".txt", "markdown": ".md", "json": ".json"}[args.format]
    render(args.out, args.file or args.out / name, args.needs_review, not args.no_qr, args.format, args.include_family)


if __name__ == "__main__":
    main()
