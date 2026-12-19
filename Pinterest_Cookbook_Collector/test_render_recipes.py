import json
import tempfile
import unittest
from pathlib import Path

import render_recipes


class RenderTests(unittest.TestCase):
    def test_additional_ingredients_appear_in_cookbook(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            recipe = {'recipe_id': 'one', 'title': 'Salad', 'ingredients': ['Pasta', 'Unused duplicate']}
            draft = {'recipe_id': 'one', 'directions': ['Mix.'],
                     'omitted_ingredients': ['Unused duplicate'],
                     'additional_ingredients': ['## Dressing', '1 tbsp vinegar']}
            (root / 'standardized_recipes.json').write_text(json.dumps([recipe]), encoding='utf-8')
            (root / 'recipe_drafts.json').write_text(json.dumps([draft]), encoding='utf-8')
            render_recipes.render(root, root / 'output.md')
            output = (root / 'output.md').read_text(encoding='ascii')
            self.assertIn('**Dressing**', output)
            self.assertIn('- 1 tbsp vinegar', output)
            self.assertNotIn('Unused duplicate', output)


if __name__ == '__main__':
    unittest.main()
