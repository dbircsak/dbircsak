import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

import render_recipes


class RenderTests(unittest.TestCase):
    def test_corrected_ingredient_fractions_are_ascii_in_all_formats(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            original = '\u00bc tsp freshly cracked black pepper ($0.02)'
            recipe = {'recipe_id': 'one', 'title': 'Salad', 'ingredients': [original]}
            draft = {'recipe_id': 'one', 'directions': ['Mix.'],
                     'ingredient_corrections': {original: '\u00bc tsp freshly cracked black pepper'}}
            for name, value in [('standardized_recipes.json', [recipe]), ('recipe_drafts.json', [draft])]:
                (root / name).write_text(json.dumps(value), encoding='utf-8')
            for fmt in ('markdown', 'text', 'json'):
                with self.subTest(format=fmt):
                    output = root / (fmt + '.out')
                    render_recipes.render(root, output, output_format=fmt, include_qr=False)
                    text = output.read_text(encoding='utf-8')
                    self.assertIn('1/4 tsp freshly cracked black pepper', text)
                    self.assertNotIn('\u00bc', text)
                    self.assertNotIn('$0.02', text)

    def test_reader_notes_are_numbered_and_kept_separate_from_review_flags(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            recipe = {'recipe_id': 'one', 'title': 'Casserole', 'ingredients': ['sausage']}
            draft = {'recipe_id': 'one', 'directions': ['Bake.'],
                     'ingredient_corrections': {'sausage': 'cooked sausage [1]'},
                     'recipe_notes': [{'marker': '1', 'text': 'Cook sausage first, or use cooked ham.'}],
                     'source_notes': ['The source gives conflicting amounts.']}
            for name, value in [('standardized_recipes.json', [recipe]), ('recipe_drafts.json', [draft])]:
                (root / name).write_text(json.dumps(value), encoding='utf-8')
            for fmt, suffix in [('markdown', 'md'), ('text', 'txt'), ('json', 'json')]:
                output = root / ('book.' + suffix)
                render_recipes.render(root, output, output_format=fmt, include_qr=False)
                if fmt == 'json':
                    actual = json.loads(output.read_text(encoding='utf-8'))['sections'][0]['recipes'][0]
                    self.assertEqual(actual['recipe_notes'], draft['recipe_notes'])
                    self.assertEqual(actual['source_notes'], draft['source_notes'])
                    self.assertFalse(actual['needs_review'])
                else:
                    text = output.read_text(encoding='utf-8')
                    self.assertIn('cooked sausage [1]', text)
                    self.assertIn('[1] Cook sausage first, or use cooked ham.', text)
                    self.assertGreater(text.index('Notes'), text.index('Bake.'))
                    self.assertGreater(text.index('Source note'), text.index('[1] Cook sausage'))
                    self.assertIn('The source gives conflicting amounts.', text)
            draft['recipe_notes'].append({'marker': '1', 'text': 'Duplicate'})
            (root / 'recipe_drafts.json').write_text(json.dumps([draft]), encoding='utf-8')
            with self.assertRaisesRegex(ValueError, 'Invalid recipe note'):
                render_recipes.render(root, root / 'bad.json', output_format='json')

    def test_indexed_heading_and_total_time_override(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            recipe = {'recipe_id': 'one', 'title': 'Salad', 'ingredients': ['oil', 'oil'], 'total_time': '1 hr'}
            draft = {'recipe_id': 'one', 'directions': ['Mix.'], 'total_time_override': 'Two days',
                     'cook_time_override': '40-50 min', 'servings_override': '30 cookies',
                     'ingredient_headings_by_index': [{'index': 1, 'expected': 'oil', 'heading': 'Dressing'}]}
            for name, value in [('standardized_recipes.json', [recipe]), ('recipe_drafts.json', [draft])]:
                (root / name).write_text(json.dumps(value), encoding='utf-8')
            render_recipes.render(root, root / 'book.json', output_format='json')
            actual = json.loads((root / 'book.json').read_text(encoding='utf-8'))['sections'][0]['recipes'][0]
            self.assertEqual(actual['ingredients'], ['oil', '## Dressing', 'oil'])
            self.assertEqual(actual['total_time'], 'Two days')
            self.assertEqual(actual['cook_time'], '40-50 min')
            self.assertEqual(actual['servings'], '30 cookies')
            recipe['ingredients'][1] = 'vinegar'
            (root / 'standardized_recipes.json').write_text(json.dumps([recipe]), encoding='utf-8')
            with self.assertRaisesRegex(ValueError, 'no longer matches'):
                render_recipes.render(root, root / 'book.json', output_format='json')

    def test_ingredient_headings_render_in_json_and_markdown(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            recipe = {'recipe_id': 'one', 'title': 'Cake', 'ingredients': ['flour', 'sugar']}
            draft = {'recipe_id': 'one', 'directions': ['Mix.'],
                     'ingredient_headings': {'flour': 'Cake', 'sugar': 'Icing (Optional)'}}
            for name, value in [('standardized_recipes.json', [recipe]), ('recipe_drafts.json', [draft])]:
                (root / name).write_text(json.dumps(value), encoding='utf-8')
            render_recipes.render(root, root / 'book.json', output_format='json')
            actual = json.loads((root / 'book.json').read_text(encoding='utf-8'))['sections'][0]['recipes'][0]
            self.assertEqual(actual['ingredients'], ['## Cake', 'flour', '## Icing (Optional)', 'sugar'])
            render_recipes.render(root, root / 'book.md', include_qr=False)
            self.assertIn('**Icing (Optional)**\n\n- sugar', (root / 'book.md').read_text(encoding='utf-8'))
            draft['ingredient_headings'] = {'missing': 'Icing'}
            (root / 'recipe_drafts.json').write_text(json.dumps([draft]), encoding='utf-8')
            with self.assertRaisesRegex(ValueError, 'no longer matches'):
                render_recipes.render(root, root / 'book.json', output_format='json')

    def test_subcategories_group_all_formats_and_validate_categories(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            recipes = [{'recipe_id': rid, 'title': title, 'ingredients': []} for rid, title in
                       [('a', 'Ziti'), ('b', 'Apple Pie'), ('c', 'Alfredo')]]
            drafts = [{'recipe_id': r['recipe_id'], 'directions': ['Mix.']} for r in recipes]
            assignments = {'a': 'Main Dishes', 'b': 'Main Dishes', 'c': 'Main Dishes'}
            subcategories = [{'recipe_id': rid, 'category': 'Main Dishes', 'subcategory': category}
                             for rid, category in [('a', 'Pasta'), ('b', 'Baking'), ('c', 'Pasta')]]
            for filename, value in [('standardized_recipes.json', recipes), ('recipe_drafts.json', drafts),
                                    ('recipe_sections.json', assignments), ('recipe_subcategory_assignments.json', subcategories)]:
                (root / filename).write_text(json.dumps(value), encoding='utf-8')
            render_recipes.render(root, root / 'book.md')
            book = (root / 'book.md').read_text(encoding='utf-8')
            self.assertLess(book.index('## Baking'), book.index('### Apple Pie'))
            self.assertLess(book.index('## Pasta'), book.index('### Alfredo'))
            self.assertLess(book.index('### Alfredo'), book.index('### Ziti'))
            render_recipes.render(root, root / 'book.txt', output_format='text')
            self.assertIn('Pasta\n', (root / 'book.txt').read_text(encoding='utf-8'))
            render_recipes.render(root, root / 'book.json', output_format='json')
            entries = json.loads((root / 'book.json').read_text(encoding='utf-8'))['sections'][0]['recipes']
            self.assertEqual([(r['title'], r['subcategory']) for r in entries],
                             [('Apple Pie', 'Baking'), ('Alfredo', 'Pasta'), ('Ziti', 'Pasta')])
            subcategories[0]['category'] = 'Sides'
            (root / 'recipe_subcategory_assignments.json').write_text(json.dumps(subcategories), encoding='utf-8')
            with self.assertRaisesRegex(ValueError, 'does not match section'):
                render_recipes.render(root, root / 'book.md')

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
            render_recipes.render(root, root / 'book.json', output_format='json', include_family=True)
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

    def test_plain_text_converts_family_to_ascii_and_shows_source_url(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            family = 'Family recipe\nBake at 350\u00b0F.\n'
            (root / 'family_recipes.txt').write_text(family, encoding='utf-8')
            recipe = {'recipe_id': 'one', 'title': 'Soup', 'ingredients': ['Water'],
                      'author': 'Cook', 'final_url': 'https://example.com/soup'}
            draft = {'recipe_id': 'one', 'directions': ['Mix.']}
            (root / 'standardized_recipes.json').write_text(json.dumps([recipe]), encoding='utf-8')
            (root / 'recipe_drafts.json').write_text(json.dumps([draft]), encoding='utf-8')
            render_recipes.render(root, root / 'book.txt', output_format='text', include_family=True)
            output = (root / 'book.txt').read_text(encoding='utf-8')
            self.assertIn('Family recipe\nBake at 350 degrees F.\n', output)
            self.assertTrue(output.isascii())
            self.assertIn('Adapted from Cook: https://example.com/soup', output)
            self.assertNotIn('```', output)
            self.assertNotIn('![QR code', output)
            self.assertFalse((root / 'recipe_qr_codes').exists())

    def test_indexed_heading_expected_is_not_printed_and_metadata_is_ascii(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            ingredient = '\u00bd cup all-purpose flour'
            recipe = {'recipe_id': 'one', 'title': 'Toast', 'ingredients': [ingredient],
                      'servings': '1\u00bd servings', 'author': 'Jos\u00e9'}
            draft = {'recipe_id': 'one', 'directions': ['Mix.'],
                     'ingredient_headings_by_index': [{'index': 0, 'expected': ingredient, 'heading': 'Topping'}]}
            for name, value in [('standardized_recipes.json', [recipe]), ('recipe_drafts.json', [draft])]:
                (root / name).write_text(json.dumps(value), encoding='utf-8')
            render_recipes.render(root, root / 'book.json', output_format='json')
            result = json.loads((root / 'book.json').read_text(encoding='utf-8'))['sections'][0]['recipes'][0]
            self.assertEqual(result['ingredients'], ['## Topping', '1/2 cup all-purpose flour'])
            self.assertEqual(result['servings'], '1 1/2 servings')
            self.assertEqual(result['author'], 'Jose')
            render_recipes.render(root, root / 'book.txt', output_format='text')
            text = (root / 'book.txt').read_text(encoding='utf-8')
            self.assertTrue(text.isascii())
            self.assertIn('1/2 cup all-purpose flour', text)
            self.assertNotIn('expected', text)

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

    def test_family_text_is_ascii_and_first_only_in_full_cookbook(self):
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
            render_recipes.render(root, root / 'all.md', include_family=True)
            output = (root / 'all.md').read_text(encoding='utf-8')
            converted = render_recipes.ascii_text(family)
            self.assertIn(converted, output)
            self.assertLess(output.index(converted), output.index('## Other Recipe'))
            render_recipes.render(root, root / 'default.md')
            self.assertNotIn(converted, (root / 'default.md').read_text(encoding='utf-8'))
            render_recipes.render(root, root / 'review.md', review_only=True)
            self.assertNotIn(converted, (root / 'review.md').read_text(encoding='utf-8'))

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
