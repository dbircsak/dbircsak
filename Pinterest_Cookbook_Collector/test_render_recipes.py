import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

import render_recipes


class RenderTests(unittest.TestCase):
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
