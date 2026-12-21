import json
import importlib.util
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch
from PIL import Image

import create_cookbook_pdf


class PdfTests(unittest.TestCase):
    def test_sidebar_palette_covers_categories_with_readable_colors(self):
        self.assertEqual(set(create_cookbook_pdf.SIDEBAR_COLORS), set(create_cookbook_pdf.render_recipes.SECTION_ORDER))
        self.assertEqual(len({pair[0] for pair in create_cookbook_pdf.SIDEBAR_COLORS.values()}), len(create_cookbook_pdf.SIDEBAR_COLORS))
        for pair in create_cookbook_pdf.SIDEBAR_COLORS.values():
            self.assertNotEqual(*pair)
            for color in pair:
                rgb = [int(color[i:i + 2], 16) / 255 for i in (1, 3, 5)]
                linear = [c / 12.92 if c <= .04045 else ((c + .055) / 1.055) ** 2.4 for c in rgb]
                luminance = sum(a * b for a, b in zip(linear, (.2126, .7152, .0722)))
                self.assertGreaterEqual(1.05 / (luminance + .05), 4.5)

    def test_sidebar_uses_outer_edge_of_printed_page(self):
        create_cookbook_pdf.setup_fonts()
        for page_number, expected_x in ((2, 8), (3, 612 - 8 - 30)):
            canvas = MagicMock()
            create_cookbook_pdf.draw_sidebar(canvas, 'Breakfast', 'Muffins', page_number)
            self.assertEqual(canvas.rect.call_args_list[0].args[0], expected_x)
            self.assertEqual(canvas.rect.call_args_list[1].args[0], expected_x)
            self.assertEqual(canvas.rect.call_args_list[2].args[0], expected_x)

    @unittest.skipUnless(importlib.util.find_spec('pypdf'), 'pypdf needed to inspect the PDF')
    def test_sidebars_follow_subcategories_and_continuation_pages(self):
        from pypdf import PdfReader
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            recipes = [{'recipe_id': rid, 'title': title, 'ingredients': ['Salt']}
                       for rid, title in [('a', 'Long Soup'), ('b', 'Short Soup')]]
            drafts = [{'recipe_id': 'a', 'directions': ['Simmer gently until ready. ' * 18] * 20},
                      {'recipe_id': 'b', 'directions': ['Mix.']}]
            rows = [{'recipe_id': 'a', 'category': 'Soups and Stews', 'subcategory': 'Chicken'},
                    {'recipe_id': 'b', 'category': 'Soups and Stews', 'subcategory': 'Vegetables'}]
            for name, value in [('standardized_recipes.json', recipes), ('recipe_drafts.json', drafts),
                                ('recipe_sections.json', {'a': 'Soups and Stews', 'b': 'Soups and Stews'}),
                                ('recipe_subcategory_assignments.json', rows)]:
                (root / name).write_text(json.dumps(value), encoding='utf-8')
            output = root / 'sample.pdf'
            create_cookbook_pdf.create_pdf(root, output, with_qr=False, with_photos=False)
            pages = [page.extract_text() for page in PdfReader(output).pages]
            first = next(i for i, page in enumerate(pages) if 'Long Soup' in page)
            second = next(i for i, page in enumerate(pages) if 'Short Soup' in page)
            self.assertGreater(second - first, 1)
            for page in pages[first:second]:
                self.assertIn('SOUPS AND STEWS', page)
                self.assertIn('CHICKEN', page)
                self.assertNotIn('VEGETABLES', page)
            self.assertIn('VEGETABLES', pages[second])
            self.assertNotIn('CHICKEN', pages[second])

    def test_qr_for_recipe_without_photo_sits_next_to_ingredients(self):
        create_cookbook_pdf.setup_fonts()
        styles = create_cookbook_pdf.make_styles()
        recipe = {'recipe_id': 'one', 'title': 'Soup', 'ingredients': ['1 cup water'],
                  'directions': ['Mix.'], 'author': 'Cook', 'source_url': 'https://example.com/soup/'}
        flow = create_cookbook_pdf.recipe_flowables(recipe, styles, True)
        image = next(item for item in flow if isinstance(item, create_cookbook_pdf.RecipeImageAndFlowables))
        source = image._I.source._cellvalues[0]
        self.assertIsInstance(source[0], create_cookbook_pdf.QRCode)
        self.assertEqual(source[0].url, recipe['source_url'])
        self.assertIn('Adapted from Cook', source[1].getPlainText())
        self.assertIn(recipe['source_url'], source[1].getPlainText())
        self.assertNotIn(recipe['source_url'], [item.getPlainText() for item in flow if hasattr(item, 'getPlainText')])
        without_qr = create_cookbook_pdf.recipe_flowables(recipe, styles, False)
        image_without_qr = next(item for item in without_qr if isinstance(item, create_cookbook_pdf.RecipeImageAndFlowables))
        self.assertIn(recipe['source_url'], image_without_qr._I.source._cellvalues[0][0].getPlainText())

    def test_sample_pdf_flag_uses_separate_filename_and_passes_limit(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            with patch('sys.argv', ['create_cookbook_pdf.py', '--out', str(root), '--per-category', '2']), \
                    patch.object(create_cookbook_pdf, 'create_pdf') as create_pdf:
                create_cookbook_pdf.main()
            self.assertEqual(create_pdf.call_args.args[1], root / 'cookbook_sample_2.pdf')
            self.assertEqual(create_pdf.call_args.args[-1], 2)

    def test_sample_text_flag_uses_separate_filename(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            recipes = [{'recipe_id': rid, 'title': title, 'ingredients': []} for rid, title in [('1', 'Ziti'), ('2', 'Alfredo')]]
            drafts = [{'recipe_id': r['recipe_id'], 'directions': ['Mix.']} for r in recipes]
            for name, data in [('standardized_recipes.json', recipes), ('recipe_drafts.json', drafts)]:
                (root / name).write_text(json.dumps(data), encoding='utf-8')
            with patch('sys.argv', ['create_cookbook_pdf.py', '--out', str(root), '--text', '--per-category', '1']):
                create_cookbook_pdf.main()
            text = (root / 'cookbook_sample_1.txt').read_text(encoding='utf-8')
            self.assertIn('Alfredo', text)
            self.assertNotIn('Ziti', text)
            self.assertFalse((root / 'cookbook.txt').exists())

    def test_ingredient_group_labels_have_distinct_color(self):
        create_cookbook_pdf.setup_fonts()
        styles = create_cookbook_pdf.make_styles()
        recipe = {'recipe_id': 'one', 'title': 'Casserole',
                  'ingredients': ['## Egg Mixture', '1 egg', '## Biscuits', 'flour'],
                  'directions': ['Bake.']}
        flow = create_cookbook_pdf.recipe_flowables(recipe, styles, False)
        self.assertIsInstance(flow[0], create_cookbook_pdf.RecipeHeading)
        paragraphs = {item.getPlainText(): item for item in flow if hasattr(item, 'getPlainText')}
        self.assertEqual(paragraphs['Ingredients'].style.textColor, paragraphs['Directions'].style.textColor)
        self.assertEqual(paragraphs['Egg Mixture'].style.textColor, paragraphs['Biscuits'].style.textColor)
        self.assertNotEqual(paragraphs['Egg Mixture'].style.textColor, paragraphs['Ingredients'].style.textColor)

    def test_recipe_notes_follow_directions_in_pdf_flow(self):
        create_cookbook_pdf.setup_fonts()
        styles = create_cookbook_pdf.make_styles()
        recipe = {'recipe_id': 'one', 'title': 'Casserole', 'ingredients': ['sausage [1]'], 'directions': ['Bake.'],
                  'recipe_notes': [{'marker': '1', 'text': 'Use cooked sausage.'}],
                  'source_notes': ['The source gives conflicting amounts.']}
        flow = create_cookbook_pdf.recipe_flowables(recipe, styles, False)
        text = [item.getPlainText() for item in flow if hasattr(item, 'getPlainText')]
        self.assertLess(text.index('1. Bake.'), text.index('Notes'))
        self.assertIn('[1] Use cooked sausage.', text)
        self.assertLess(text.index('Notes'), text.index('Source note'))
        self.assertIn('The source gives conflicting amounts.', text)
        labels = {item.getPlainText(): item for item in flow if hasattr(item, 'getPlainText')}
        self.assertNotEqual(labels['Source note'].style.textColor, labels['Notes'].style.textColor)

    def test_text_flag_writes_text_without_creating_pdfs(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            recipe = {'recipe_id': 'one', 'title': 'Example Soup', 'ingredients': ['1 tsp salt']}
            draft = {'recipe_id': 'one', 'directions': ['Mix.']}
            for name, value in [('standardized_recipes.json', [recipe]), ('recipe_drafts.json', [draft])]:
                (root / name).write_text(json.dumps(value), encoding='utf-8')
            with patch('sys.argv', ['create_cookbook_pdf.py', '--out', str(root), '--text']), \
                    patch.object(create_cookbook_pdf, 'create_pdf') as create_pdf:
                create_cookbook_pdf.main()
            book = (root / 'cookbook.txt').read_text(encoding='utf-8')
            self.assertIn('Example Soup', book)
            self.assertIn('1 tsp salt', book)
            self.assertFalse(list(root.glob('*.pdf')))
            create_pdf.assert_not_called()

    @unittest.skipUnless(importlib.util.find_spec('pypdf'), 'pypdf needed to inspect the PDF')
    def test_cover_preserves_dedication_and_exact_verse_text(self):
        from pypdf import PdfReader
        from reportlab.lib.pagesizes import letter
        from reportlab.pdfgen import canvas
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / 'cover.pdf'
            create_cookbook_pdf.setup_fonts()
            page = canvas.Canvas(str(output), pagesize=letter)
            create_cookbook_pdf.draw_cover(page, None)
            page.showPage()
            page.save()
            text = ' '.join(PdfReader(output).pages[0].extract_text().split())
            for name in ('To Jacqueline', 'From Darrell', 'December 2026'):
                self.assertIn(name, text)
            for reference, verse in create_cookbook_pdf.COVER_VERSES:
                self.assertIn(reference, text)
                self.assertIn(' '.join(verse.split()), text)
            self.assertNotIn('Proverbs 15:17', text)

    @unittest.skipUnless(importlib.util.find_spec('pypdf'), 'pypdf needed to inspect the PDF')
    def test_lookup_qr_codes_alternate_left_and_right(self):
        from pypdf import PdfReader
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            ids = ['0123456789abcdef', 'fedcba9876543210']
            recipes = [{'recipe_id': rid, 'title': title, 'ingredients': ['Salt'], 'final_url': url}
                       for rid, title, url in zip(ids, ['First', 'Second'], ['https://example.com/one', 'https://example.com/two'])]
            drafts = [{'recipe_id': rid, 'directions': ['Mix.']} for rid in ids]
            for name, value in [('standardized_recipes.json', recipes), ('recipe_drafts.json', drafts),
                                ('recipe_sections.json', {rid: 'Soups and Stews' for rid in ids})]:
                (root / name).write_text(json.dumps(value), encoding='utf-8')
            for rid in ids:
                folder = root / 'candidate_images' / ('Recipe-' + rid)
                folder.mkdir(parents=True)
                Image.new('RGB', (30, 30), 'white').save(folder / 'photo.png')
            create_cookbook_pdf.create_pdf(root, root / 'book.pdf')
            page = PdfReader(root / 'book_picture_lookup.pdf').pages[0]
            rectangles = []
            for reference in page.get('/Annots', []):
                annotation = reference.get_object()
                rect = annotation['/Rect']
                if float(rect[2]) - float(rect[0]) > 70 and float(rect[3]) - float(rect[1]) > 70:
                    rectangles.append(float(rect[0]))
            self.assertEqual(len(rectangles), 2)
            self.assertLess(rectangles[0], 160)
            self.assertGreater(rectangles[1], 400)

    @unittest.skipUnless(importlib.util.find_spec('pypdf'), 'pypdf needed to inspect the PDF')
    def test_picture_lookup_links_to_actual_recipe_page(self):
        from pypdf import PdfReader
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            rid = '0123456789abcdef'
            recipe = {'recipe_id': rid, 'title': 'Example Soup', 'ingredients': ['Salt'],
                      'final_url': 'https://example.com/soup'}
            draft = {'recipe_id': rid, 'directions': ['Mix.']}
            for name, value in [('standardized_recipes.json', [recipe]), ('recipe_drafts.json', [draft]),
                                ('recipe_sections.json', {rid: 'Soups and Stews'})]:
                (root / name).write_text(json.dumps(value), encoding='utf-8')
            folder = root / 'candidate_images' / ('Example-Soup-' + rid)
            folder.mkdir(parents=True)
            Image.new('RGB', (30, 30), 'white').save(folder / 'photo.png')
            output = root / 'test.pdf'
            create_cookbook_pdf.create_pdf(root, output)
            pages = PdfReader(output).pages
            lookup_pages = PdfReader(root / 'test_picture_lookup.pdf').pages
            lookup = lookup_pages[0].extract_text()
            self.assertIn('Recipes with Pictures', lookup)
            self.assertIn('Soups and Stews', lookup)
            import re
            match = re.search(r'Example Soup\s+https://example\.com/soup\s+(\d+)', lookup)
            self.assertIsNotNone(match)
            self.assertIn('Example Soup', pages[int(match.group(1)) - 1].extract_text())
            self.assertGreaterEqual(len(lookup_pages[0].get('/Annots', [])), 2)
            self.assertGreaterEqual(len(lookup_pages[0].images), 1)
            self.assertGreaterEqual(len(pages[int(match.group(1)) - 1].images), 1)
            self.assertIn('https://example.com/soup', lookup)
            self.assertNotIn('Recipes with Pictures', pages[0].extract_text())

    def test_builds_pdf_from_live_data_and_preserves_source_file(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            recipe = {'recipe_id': 'one', 'title': 'Soup', 'ingredients': ['Salt'],
                      'author': 'A & B', 'final_url': 'https://example.com/?a=1&b=2'}
            draft = {'recipe_id': 'one', 'directions': ['Mix.'], 'title': 'Homestyle Soup'}
            for name, value in [('standardized_recipes.json', [recipe]), ('recipe_drafts.json', [draft]),
                                ('recipe_sections.json', {'one': 'Soups and Stews'})]:
                (root / name).write_text(json.dumps(value), encoding='utf-8')
            output = root / 'test.pdf'
            create_cookbook_pdf.create_pdf(root, output)
            self.assertTrue(output.read_bytes().startswith(b'%PDF-'))
            if importlib.util.find_spec('pypdf'):
                from pypdf import PdfReader
                text = ' '.join(page.extract_text() for page in PdfReader(output).pages)
                self.assertIn('Homestyle Soup', text)
            self.assertFalse((root / 'test.pdf.tmp').exists())


if __name__ == '__main__':
    unittest.main()
