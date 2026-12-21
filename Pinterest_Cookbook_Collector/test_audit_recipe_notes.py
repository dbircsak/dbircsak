import json
import tempfile
import unittest
from pathlib import Path

import audit_recipe_notes


class NoteInventoryTests(unittest.TestCase):
    def test_scans_effective_ingredients_and_numbered_notes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            records = [{'recipe_id': 'one', 'title': 'Cake',
                        'ingredients': ['flour*', 'yogurt1', 'salt', '1 tsp yeast']}]
            drafts = [{'recipe_id': 'one', 'ingredient_corrections': {'flour*': 'flour [1]'},
                       'omitted_ingredients': ['salt'], 'directions': ['Mix; see notes below.'],
                       'recipe_notes': [{'marker': '1', 'text': 'Use plain flour.'}]}]
            for name, value in [('standardized_recipes.json', records), ('recipe_drafts.json', drafts)]:
                (root / name).write_text(json.dumps(value), encoding='utf-8')
            result = audit_recipe_notes.inventory(root)['recipes'][0]['references']
            self.assertEqual([ref['marker'] for ref in result], ['[1]', '1', 'see notes'])
            self.assertEqual([ref['resolved'] for ref in result], [True, False, False])


if __name__ == '__main__':
    unittest.main()
