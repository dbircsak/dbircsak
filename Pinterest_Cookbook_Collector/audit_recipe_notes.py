"""Inventory possible recipe note references without generating a cookbook."""
import argparse
import json
import re
from pathlib import Path

REFERENCE = re.compile(
    r'\*+|\[[1-9]\d*\]|(?<=[A-Za-z)])[1-9]\d?(?=\s|$|[.,;])'
    r'|\bsee\s+(?:the\s+)?(?:notes?|FAQs)\b|\b(?:notes?|FAQs)\s+(?:above|below)\b', re.I)


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def inventory(root):
    drafts = read(root / 'recipe_drafts.json')
    records = {r['recipe_id']: r for r in read(root / 'standardized_recipes.json')}
    if len(records) != len(read(root / 'standardized_recipes.json')):
        raise ValueError('Duplicate standardized recipe IDs')
    results = []
    for draft in drafts:
        rid = draft['recipe_id']
        recipe = records[rid]
        corrections = draft.get('ingredient_corrections', {})
        omitted = draft.get('omitted_ingredients', [])
        ingredients = [corrections.get(item, item) for item in recipe['ingredients'] if item not in omitted]
        ingredients.extend(draft.get('additional_ingredients', []))
        notes = draft.get('recipe_notes', [])
        defined = {note['marker'] for note in notes}
        references = []
        for field, lines in (('ingredients', ingredients), ('directions', draft['directions'])):
            for index, text in enumerate(lines):
                for match in REFERENCE.finditer(text):
                    marker = match.group()
                    resolved = marker.startswith('[') and marker[1:-1] in defined
                    references.append({'field': field, 'index': index, 'text': text,
                                       'marker': marker, 'resolved': resolved})
        if references:
            results.append({'recipe_id': rid, 'title': draft.get('title', recipe['title']),
                            'source_url': recipe.get('final_url') or recipe.get('source_url'),
                            'cached_page_available': (root / 'pages' / (rid + '.json')).exists(),
                            'references': references})
    return {'description': 'Candidate references require source review; numbered markers are resolved only when a matching recipe note exists.',
            'recipes': results}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, default=Path('cookbook_data'), help='Cookbook data directory')
    parser.add_argument('--file', type=Path, help='Write JSON to this path instead of standard output')
    args = parser.parse_args()
    report = json.dumps(inventory(args.out), ensure_ascii=False, indent=2) + '\n'
    if args.file:
        args.file.write_text(report, encoding='utf-8')
    else:
        print(report, end='')


if __name__ == '__main__':
    main()
