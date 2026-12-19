import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

import render_recipes


class RenderTests(unittest.TestCase):
    def test_json_includes_original_family_text_and_corrected_recipes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            family = 'FAMILY RECIPE COLLECTION\n\n1. FAMILY CAKE\nBake at 350\u00b0F.\n'
            (root / 'family_recipes.txt').write_text(family, encoding='utf-8')
            recipe = {'recipe_id': 'one', 'title': 'Soup', 'ingredients': ['Salt'],
                      'author': 'Cook', 'final_url': 'https://example.com/soup'}
            draft = {'recipe_id': 'one', 'title': 'New Soup', 'directions': ['Mix.'],
                     'ingredient_corrections': {'Salt': '1 tsp salt'}, 'review_notes': ['Check timing.']}
            for filename, value in [('standardized_recipes.json', [recipe]),
                                    ('recipe_drafts.json', [draft]),
                                    ('recipe_sections.json', {'one': 'Soups and Stews'})]:
                (root / filename).write_text(json.dumps(value), encoding='utf-8')
            render_recipes.render(root, root / 'book.json', output_format='json')
            sections = json.loads((root / 'book.json').read_text(encoding='utf-8'))['sections']
            self.assertEqual(sections[0]['source_text'], family)
            self.assertEqual(sections[0]['recipes'][0]['text'], '1. FAMILY CAKE\nBake at 350\u00b0F.\n')
            self.assertEqual(sections[1]['name'], 'Soups and Stews')
            actual = sections[1]['recipes'][0]
            self.assertEqual(actual['title'], 'New Soup')
            self.assertEqual(actual['ingredients'], ['1 tsp salt'])
            self.assertEqual(actual['source_url'], 'https://example.com/soup')
            self.assertEqual(actual['review_notes'], ['Check timing.'])
            self.assertTrue(actual['needs_review'])

    def test_family_markdown_adds_structure_without_rewriting_content(self):
        family = ('FAMILY RECIPE COLLECTION\n========================\n\n'
                  '1. CRANBERRY SALAD\nRecipe from Helen.\n\nIngredients:\n'
                  '- 1 cup sugar\n\nDirections:\n1. Mix at 350\u00b0F.\n')
        formatted = render_recipes.format_family_markdown(family)
        self.assertIn('## 1. CRANBERRY SALAD\n', formatted)
        self.assertIn('### Ingredients:\n- 1 cup sugar', formatted)
        self.assertIn('### Directions:\n1. Mix at 350\u00b0F.', formatted)
        original = '\n'.join(line for line in family.splitlines() if not line.startswith('==='))
        restored = '\n'.join(line.lstrip('# ') for line in formatted.splitlines())
        self.assertEqual(original, restored)

    def test_plain_text_preserves_family_and_shows_source_url(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            family = 'Family recipe\nBake at 350\u00b0F.\n'
            (root / 'family_recipes.txt').write_text(family, encoding='utf-8')
            recipe = {'recipe_id': 'one', 'title': 'Soup', 'ingredients': ['Water'],
                      'author': 'Cook', 'final_url': 'https://example.com/soup'}
            draft = {'recipe_id': 'one', 'directions': ['Mix.']}
            (root / 'standardized_recipes.json').write_text(json.dumps([recipe]), encoding='utf-8')
            (root / 'recipe_drafts.json').write_text(json.dumps([draft]), encoding='utf-8')
            render_recipes.render(root, root / 'book.txt', output_format='text')
            output = (root / 'book.txt').read_text(encoding='utf-8')
            self.assertIn(family, output)
            self.assertIn('Adapted from Cook: https://example.com/soup', output)
            self.assertNotIn('```', output)
            self.assertNotIn('![QR code', output)
            self.assertFalse((root / 'recipe_qr_codes').exists())

    def test_groups_recipes_alphabetically_and_keeps_unassigned(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            recipes = [{'recipe_id': rid, 'title': title, 'ingredients': []} for rid, title in
                       [('a', 'Ziti'), ('b', 'Apple Pie'), ('c', 'Alfredo'), ('d', 'New Recipe')]]
            drafts = [{'recipe_id': r['recipe_id'], 'directions': ['Mix.']} for r in recipes]
            (root / 'standardized_recipes.json').write_text(json.dumps(recipes), encoding='utf-8')
            (root / 'recipe_drafts.json').write_text(json.dumps(drafts), encoding='utf-8')
            (root / 'recipe_sections.json').write_text(json.dumps({
                'a': 'Main Dishes', 'b': 'Desserts and Sweets', 'c': 'Main Dishes'
            }), encoding='utf-8')
            render_recipes.render(root, root / 'output.md')
            output = (root / 'output.md').read_text(encoding='ascii')
            self.assertIn('[Main Dishes](#main-dishes)', output)
            self.assertLess(output.index('## Alfredo'), output.index('## Ziti'))
            self.assertLess(output.index('# Main Dishes'), output.index('# Desserts and Sweets'))
            self.assertIn('# Other\n\n## New Recipe', output)
            for recipe in recipes:
                self.assertEqual(output.count('## ' + recipe['title'] + '\n'), 1)

    def test_family_text_is_verbatim_and_first_only_in_full_cookbook(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            family = 'Family recipe\nBake at 350\u00b0F for 1\u20132 hours.\n'
            (root / 'family_recipes.txt').write_text(family, encoding='utf-8')
            (root / 'standardized_recipes.json').write_text(json.dumps([
                {'recipe_id': 'one', 'title': 'Other Recipe', 'ingredients': []}
            ]), encoding='utf-8')
            (root / 'recipe_drafts.json').write_text(json.dumps([
                {'recipe_id': 'one', 'directions': ['Mix.'], 'needs_review': True}
            ]), encoding='utf-8')
            render_recipes.render(root, root / 'all.md')
            output = (root / 'all.md').read_text(encoding='utf-8')
            self.assertIn(family, output)
            self.assertLess(output.index(family), output.index('## Other Recipe'))
            render_recipes.render(root, root / 'review.md', review_only=True)
            self.assertNotIn(family, (root / 'review.md').read_text(encoding='utf-8'))

    def test_source_url_is_encoded_and_linked_relative_to_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            output = root / 'reports' / 'cookbook.md'
            url = 'https://example.com/original?recipe=1'
            recipe = {'recipe_id': 'one', 'title': 'Salad', 'ingredients': [], 'final_url': url}
            draft = {'recipe_id': 'one', 'directions': ['Mix.']}
            (root / 'standardized_recipes.json').write_text(json.dumps([recipe]), encoding='utf-8')
            (root / 'recipe_drafts.json').write_text(json.dumps([draft]), encoding='utf-8')
            segno = MagicMock()
            with patch.dict('sys.modules', {'segno': segno}):
                render_recipes.render(root, output)
            segno.make_qr.assert_called_once_with(url, error='m')
            destination = segno.make_qr.return_value.save.call_args.args[0]
            self.assertEqual(destination.parent, root / 'recipe_qr_codes')
            text = output.read_text(encoding='ascii')
            self.assertIn('../recipe_qr_codes/' + destination.name, text)

    def test_invalid_url_does_not_make_qr_code(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.assertIsNone(render_recipes.qr_image(root, root / 'out.md', 'file:///secret'))
            self.assertFalse((root / 'recipe_qr_codes').exists())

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
