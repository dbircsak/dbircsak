import json
import importlib.util
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image

import create_cookbook_pdf


class PdfTests(unittest.TestCase):
    def test_ingredient_group_labels_have_distinct_color(self):
        create_cookbook_pdf.setup_fonts()
        styles = create_cookbook_pdf.make_styles()
        recipe = {'recipe_id': 'one', 'title': 'Casserole',
                  'ingredients': ['## Egg Mixture', '1 egg', '## Biscuits', 'flour'],
                  'directions': ['Bake.']}
        flow = create_cookbook_pdf.recipe_flowables(recipe, styles, False)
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
            (root / 'family_recipes.txt').write_text('Family favorite\n', encoding='utf-8')
            with patch('sys.argv', ['create_cookbook_pdf.py', '--out', str(root), '--text', '--include-family']), \
                    patch.object(create_cookbook_pdf, 'create_pdf') as create_pdf:
                create_cookbook_pdf.main()
            book = (root / 'cookbook.txt').read_text(encoding='utf-8')
            self.assertIn('Family favorite', book)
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
            draft = {'recipe_id': 'one', 'directions': ['Mix.'], 'title': 'Family-Style Soup'}
            family = 'FAMILY RECIPE COLLECTION\n\n1. FAMILY CAKE\nBake at 350\u00b0F.\n'
            for name, value in [('standardized_recipes.json', [recipe]), ('recipe_drafts.json', [draft]),
                                ('recipe_sections.json', {'one': 'Soups and Stews'})]:
                (root / name).write_text(json.dumps(value), encoding='utf-8')
            (root / 'family_recipes.txt').write_text(family, encoding='utf-8')
            output = root / 'test.pdf'
            create_cookbook_pdf.create_pdf(root, output, include_family=True)
            self.assertTrue(output.read_bytes().startswith(b'%PDF-'))
            self.assertEqual((root / 'family_recipes.txt').read_text(encoding='utf-8'), family)
            if importlib.util.find_spec('pypdf'):
                from pypdf import PdfReader
                text = ' '.join(page.extract_text() for page in PdfReader(output).pages)
                self.assertIn('Bake at 350 degrees F.', text)
            self.assertFalse((root / 'test.pdf.tmp').exists())

    def test_missing_family_file_fails_if_requested(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            with self.assertRaisesRegex(FileNotFoundError, 'Family recipes'):
                create_cookbook_pdf.create_pdf(root, root / 'book.pdf', include_family=True)


if __name__ == '__main__':
    unittest.main()
