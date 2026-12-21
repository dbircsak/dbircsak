"""Build a print-ready PDF from the current cookbook drafts."""
import argparse
import hashlib
import io
import json
import os
import tempfile
from functools import partial
from pathlib import Path
from urllib.parse import quote
from xml.sax.saxutils import escape

import segno
import reportlab
from PIL import Image as PILImage, ImageOps
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib.utils import ImageReader
from reportlab.platypus import Flowable, KeepTogether, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from reportlab.platypus.flowables import ImageAndFlowables
from reportlab.platypus.tableofcontents import TableOfContents

import render_recipes
import inventory_images

DEFAULT_COVER = Path(__file__).resolve().parent / 'assets' / 'cookbook_cover.png'
SIDEBAR_COLORS = {
    'Breakfast and Brunch': ('#65733d', '#4c5c2d'),
    'Appetizers and Snacks': ('#8a4e35', '#6d3b2b'),
    'Soups and Stews': ('#8a6138', '#684a2a'),
    'Salads': ('#3d705a', '#2d5745'),
    'Main Dishes': ('#3e6276', '#2e4c5d'),
    'Sides': ('#766744', '#594d32'),
    'Breads': ('#805b47', '#634434'),
    'Desserts and Sweets': ('#815369', '#633e50'),
    'Sauces and Drinks': ('#546b78', '#3d515d'),
    'Other': ('#62676a', '#484e50'),
}
COVER_VERSES = (
    ('Ecclesiastes 3:13', 'Moreover, that every person who eats and drinks sees good in all his labor - this is the gift of God.'),
    ('1 Corinthians 10:31', 'Therefore, whether you eat or drink, or whatever you do, do all things for the glory of God.'),
)


def setup_fonts():
    fonts = Path(reportlab.__file__).parent / 'fonts'
    pdfmetrics.registerFont(TTFont('Cookbook', str(fonts / 'Vera.ttf')))
    pdfmetrics.registerFont(TTFont('Cookbook-Bold', str(fonts / 'VeraBd.ttf')))
    pdfmetrics.registerFontFamily('Cookbook', normal='Cookbook', bold='Cookbook-Bold', italic='Cookbook', boldItalic='Cookbook-Bold')


def make_styles():
    base = getSampleStyleSheet()
    return {
        'cover': ParagraphStyle('BookCover', parent=base['Title'], fontName='Cookbook-Bold', fontSize=28, leading=36, alignment=TA_CENTER, textColor=colors.HexColor('#3c4437'), spaceAfter=18),
        'subtitle': ParagraphStyle('BookSubtitle', fontName='Cookbook', fontSize=11, leading=16, alignment=TA_CENTER, textColor=colors.HexColor('#5e6858')),
        'section': ParagraphStyle('BookSection', fontName='Cookbook-Bold', fontSize=21, leading=27, textColor=colors.HexColor('#3c4437'), spaceAfter=16, keepWithNext=True),
        'subsection': ParagraphStyle('BookSubsection', fontName='Cookbook-Bold', fontSize=15, leading=20, textColor=colors.HexColor('#607052'), spaceBefore=12, spaceAfter=10, keepWithNext=True),
        'recipe': ParagraphStyle('BookRecipe', fontName='Times-Bold', fontSize=20, leading=24, textColor=colors.HexColor('#273126'), spaceAfter=8, keepWithNext=True),
        'label': ParagraphStyle('BookLabel', fontName='Cookbook-Bold', fontSize=10.5, leading=15, textColor=colors.HexColor('#244e61'), backColor=colors.HexColor('#e0ebed'), borderPadding=3, spaceBefore=10, spaceAfter=5, keepWithNext=True),
        'ingredient_group': ParagraphStyle('BookIngredientGroup', fontName='Cookbook-Bold', fontSize=10.5, leading=14, textColor=colors.HexColor('#3f6370'), spaceBefore=10, spaceAfter=4, keepWithNext=True),
        'review': ParagraphStyle('BookReview', fontName='Cookbook-Bold', fontSize=10.5, leading=14, textColor=colors.HexColor('#9b482d'), spaceBefore=10, spaceAfter=4, keepWithNext=True),
        'body': ParagraphStyle('BookBody', fontName='Cookbook', fontSize=10, leading=14, spaceAfter=4, splitLongWords=True),
        'lookup_body': ParagraphStyle('LookupBody', fontName='Cookbook', fontSize=10, leading=15, spaceAfter=5, splitLongWords=True),
        'ingredient': ParagraphStyle('BookIngredient', fontName='Cookbook', fontSize=10, leading=13, leftIndent=12, firstLineIndent=-9, spaceAfter=1),
        'direction': ParagraphStyle('BookDirection', fontName='Cookbook', fontSize=10, leading=14, leftIndent=16, firstLineIndent=-16, spaceAfter=3),
        'meta': ParagraphStyle('BookMeta', fontName='Cookbook', fontSize=9, leading=13, textColor=colors.HexColor('#596458'), spaceAfter=8),
        'source': ParagraphStyle('BookSource', fontName='Cookbook', fontSize=8, leading=11, textColor=colors.HexColor('#485b44'), splitLongWords=True),
        'toc0': ParagraphStyle('BookTOCSection', fontName='Cookbook-Bold', fontSize=10, leading=16, leftIndent=0, firstLineIndent=0, spaceBefore=4),
        'toc1': ParagraphStyle('BookTOCSubsection', fontName='Cookbook', fontSize=9, leading=14, leftIndent=14, firstLineIndent=0),
    }


class TocHeading(Flowable):
    def __init__(self, text, style, level, key):
        super().__init__()
        self.width = self.height = 0
        self.keepWithNext = True
        self.toc_text = text
        self.toc_level = level
        self.bookmark = key

    def draw(self):
        pass


def progress(message):
    print(message, flush=True)


class ProgressDocument(SimpleDocTemplate):
    def __init__(self, *args, progress_label='PDF', **kwargs):
        super().__init__(*args, **kwargs)
        self.progress_label = progress_label
        self.build_pass = 0

    def beforeDocument(self):
        self.build_pass += 1
        progress(f'{self.progress_label}: starting layout pass {self.build_pass}.')

    def afterPage(self):
        if self.page % 25 == 0:
            progress(f'{self.progress_label}: laid out {self.page} pages (pass {self.build_pass}).')


class CookbookDocument(ProgressDocument):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.recipe_pages = {}
        self.sidebar_category = None
        self.sidebar_subcategory = None

    def beforeDocument(self):
        super().beforeDocument()
        self.sidebar_category = None
        self.sidebar_subcategory = None
        self.recipe_pages = {}

    def afterPage(self):
        if self.sidebar_category:
            draw_sidebar(self.canv, self.sidebar_category, self.sidebar_subcategory, self.page)
        super().afterPage()

    def afterFlowable(self, flowable):
        if isinstance(flowable, TocHeading):
            if flowable.toc_level == 0:
                self.sidebar_category = flowable.toc_text
                self.sidebar_subcategory = None
            else:
                self.sidebar_subcategory = flowable.toc_text
            self.canv.bookmarkPage(flowable.bookmark)
            self.notify('TOCEntry', (flowable.toc_level, flowable.toc_text, self.page, flowable.bookmark))
        elif isinstance(flowable, RecipeHeading):
            key = 'recipe-' + flowable.recipe_id
            self.canv.bookmarkPage(key)
            self.recipe_pages[flowable.recipe_id] = self.page


class RecipeHeading(Paragraph):
    def __init__(self, recipe, style):
        super().__init__(escape(recipe['title']), style)
        self.recipe_id = recipe['recipe_id']


class QRCode(Flowable):
    def __init__(self, url, size=1.15 * inch):
        super().__init__()
        self.url = url
        self.width = self.height = size
        self.matrix = tuple(tuple(row) for row in segno.make_qr(url, error='m').matrix_iter(border=4))

    def _restrictSize(self, avail_width, avail_height):
        return self.width, self.height

    def _unRestrictSize(self):
        pass

    def draw(self):
        cell = self.width / len(self.matrix)
        self.canv.setFillColor(colors.white)
        self.canv.rect(0, 0, self.width, self.height, stroke=0, fill=1)
        self.canv.setFillColor(colors.black)
        for y, row in enumerate(self.matrix):
            for x, dark in enumerate(row):
                if dark:
                    self.canv.rect(x * cell, self.height - (y + 1) * cell, cell, cell, stroke=0, fill=1)
        self.canv.linkURL(self.url, (0, 0, self.width, self.height), relative=1)


class PhotoThumbnail(Flowable):
    def __init__(self, path, width=1.05 * inch, height=1.05 * inch):
        super().__init__()
        self.width, self.height = width, height
        with PILImage.open(path) as source:
            photo = ImageOps.exif_transpose(source)
            if photo.mode in ('RGBA', 'LA') or 'transparency' in photo.info:
                rgba = photo.convert('RGBA')
                photo = PILImage.new('RGB', rgba.size, 'white')
                photo.paste(rgba, mask=rgba.getchannel('A'))
            else:
                photo = photo.convert('RGB')
            photo.thumbnail((540, 420), PILImage.Resampling.LANCZOS)
            buffer = io.BytesIO()
            photo.save(buffer, format='JPEG', quality=85)
        buffer.seek(0)
        self.image = ImageReader(buffer)

    def draw(self):
        self.canv.drawImage(self.image, 0, 0, self.width, self.height,
                            preserveAspectRatio=True, anchor='c', mask='auto')


class RecipePhoto(Flowable):
    """A centered 4:3 crop at the selected print size, without upscaling."""
    def __init__(self, path):
        super().__init__()
        self.width, self.height = 3 * inch, 2.25 * inch
        with PILImage.open(path) as source:
            photo = ImageOps.exif_transpose(source)
            if photo.mode in ('RGBA', 'LA') or 'transparency' in photo.info:
                rgba = photo.convert('RGBA')
                photo = PILImage.new('RGB', rgba.size, 'white')
                photo.paste(rgba, mask=rgba.getchannel('A'))
            else:
                photo = photo.convert('RGB')
            width, height = photo.size
            if width / height > 4 / 3:
                target_width = round(height * 4 / 3)
                left = (width - target_width) // 2
                photo = photo.crop((left, 0, left + target_width, height))
            else:
                target_height = round(width * 3 / 4)
                top = (height - target_height) // 2
                photo = photo.crop((0, top, width, top + target_height))
            photo.thumbnail((1200, 900), PILImage.Resampling.LANCZOS)
            buffer = io.BytesIO()
            photo.save(buffer, format='JPEG', quality=85, optimize=True)
        buffer.seek(0)
        self.image = ImageReader(buffer)

    def draw(self):
        self.canv.drawImage(self.image, 0, 0, self.width, self.height, mask='auto')


class PhotoAndSource(Flowable):
    """Optional photo with its source QR and credit, beside ingredients."""
    def __init__(self, path, recipe, styles, with_qr):
        super().__init__()
        self.photo = RecipePhoto(path) if path else None
        self.width = 3 * inch
        self._oldDrawSize = None
        url = recipe.get('source_url') or ''
        paragraph = source_paragraph(recipe, styles)
        if with_qr and url.lower().startswith(('https://', 'http://')):
            self.source = Table([[QRCode(url, size=.95 * inch), paragraph or '']], colWidths=[1.05 * inch, 1.95 * inch])
        elif paragraph:
            self.source = Table([[paragraph]], colWidths=[3 * inch])
        else:
            self.source = None
        if self.source:
            self.source.setStyle(TableStyle([('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
                                             ('LEFTPADDING', (0, 0), (-1, -1), 0),
                                             ('RIGHTPADDING', (0, 0), (-1, -1), 0)]))

    def wrap(self, avail_width, avail_height):
        self.source_height = self.source.wrapOn(self.canv, self.width, avail_height)[1] if self.source else 0
        self.height = (self.photo.height if self.photo else 0) + self.source_height + (6 if self.photo and self.source else 0)
        return self.width, self.height

    def _restrictSize(self, avail_width, avail_height):
        return self.width, self.height

    def _unRestrictSize(self):
        pass

    def draw(self):
        if self.photo:
            self.photo.drawOn(self.canv, 0, self.height - self.photo.height)
        if self.source:
            self.source.drawOn(self.canv, 0, 0)


class RecipeImageAndFlowables(ImageAndFlowables):
    def wrap(self, avail_width, avail_height):
        self._I.canv = self.canv
        return super().wrap(avail_width, avail_height)


class PictureLookup(Flowable):
    """Lay out photo thumbnails and page numbers from the completed cookbook."""
    def __init__(self, recipes, pages, styles, with_qr):
        super().__init__()
        self.recipes = recipes
        self.styles = styles
        self.with_qr = with_qr
        self.pages = pages
        self.codes = {}
        self.photos = {}
        for i, recipe in enumerate(recipes, 1):
            rid = recipe['recipe_id']
            if with_qr and (recipe.get('source_url') or '').lower().startswith(('https://', 'http://')):
                self.codes[rid] = QRCode(recipe['source_url'], size=1.05 * inch)
            self.photos[rid] = PhotoThumbnail(recipe['_image_path'])
            if i % 50 == 0 or i == len(recipes):
                progress(f'Picture lookup: prepared {i}/{len(recipes)} photos and QR codes.')

    def wrap(self, available_width, available_height):
        if not self.recipes:
            rows = [[Paragraph('No candidate pictures were found for current cookbook recipes.', self.styles['lookup_body'])]]
            widths = [available_width]
        else:
            rows = []
            group_rows = []
            if self.with_qr:
                rows.append([Paragraph('Source QR', self.styles['label']), Paragraph('Recipe', self.styles['label']), Paragraph('Picture', self.styles['label']), Paragraph('Page', self.styles['label']), Paragraph('Source QR', self.styles['label'])])
                widths = [1.25 * inch, available_width - 4.5 * inch, 1.25 * inch, .75 * inch, 1.25 * inch]
            else:
                rows.append([Paragraph('Recipe', self.styles['label']), Paragraph('Picture', self.styles['label']), Paragraph('Page', self.styles['label'])])
                widths = [available_width - 2 * inch, 1.25 * inch, .75 * inch]
            previous_section = previous_subcategory = None
            for index, recipe in enumerate(self.recipes):
                section = recipe['_section']
                subcategory = recipe.get('subcategory')
                if section != previous_section:
                    rows.append([Paragraph(escape(section), self.styles['label'])] + [''] * (4 if self.with_qr else 2))
                    group_rows.append((len(rows) - 1, 'section'))
                    previous_section, previous_subcategory = section, None
                if subcategory and subcategory != previous_subcategory:
                    rows.append([Paragraph(escape(subcategory), self.styles['meta'])] + [''] * (4 if self.with_qr else 2))
                    group_rows.append((len(rows) - 1, 'subcategory'))
                previous_subcategory = subcategory
                rid = recipe['recipe_id']
                url = recipe.get('source_url') or ''
                title = escape(recipe['title'])
                text_cell = [Paragraph(title, self.styles['lookup_body'])]
                if url.lower().startswith(('http://', 'https://')):
                    safe_url = escape(url, {'"': '&quot;'})
                    text_cell = [Paragraph('<link href="' + safe_url + '">' + title + '</link>', self.styles['lookup_body']),
                                 Paragraph('<link href="' + safe_url + '">' + escape(url) + '</link>', self.styles['source'])]
                if self.with_qr:
                    code = self.codes.get(rid) or Paragraph('No source URL', self.styles['source'])
                    row = [code if index % 2 == 0 else '', text_cell, self.photos[rid],
                           Paragraph(str(self.pages[rid]), self.styles['lookup_body']), code if index % 2 else '']
                else:
                    row = [text_cell, self.photos[rid], Paragraph(str(self.pages[rid]), self.styles['lookup_body'])]
                rows.append(row)
        self.table = Table(rows, colWidths=widths, repeatRows=1, hAlign='LEFT')
        self.table.setStyle(TableStyle([
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
            ('LINEBELOW', (0, 0), (-1, 0), .6, colors.HexColor('#b9c3b5')),
            ('LINEBELOW', (0, 1), (-1, -1), .3, colors.HexColor('#e0e5de')),
            ('TOPPADDING', (0, 0), (-1, -1), 2), ('BOTTOMPADDING', (0, 0), (-1, -1), 2),
        ]))
        if self.recipes:
            for row_number, kind in group_rows:
                self.table.setStyle(TableStyle([
                    ('SPAN', (0, row_number), (-1, row_number)),
                    ('BACKGROUND', (0, row_number), (-1, row_number), colors.HexColor('#e9eee6') if kind == 'section' else colors.HexColor('#f6f8f4')),
                    ('NOSPLIT', (0, row_number), (-1, min(row_number + 1, len(rows) - 1))),
                ]))
        self.width, self.height = self.table.wrapOn(self.canv, available_width, available_height)
        return self.width, self.height

    def split(self, available_width, available_height):
        return self.table.splitOn(self.canv, available_width, available_height)

    def drawOn(self, canvas, x, y, _sW=0):
        self.table.drawOn(canvas, x, y, _sW)


def recipes_with_pictures(data, image_root):
    recipes = {r['recipe_id']: {**r, '_section': section['name']} for section in data['sections'] for r in section['recipes'] if r.get('recipe_id')}
    found = {}
    if image_root.is_dir():
        for path in sorted(image_root.rglob('*')):
            if not path.is_file():
                continue
            relative = path.relative_to(image_root)
            rid = inventory_images.recipe_id(relative)
            if rid not in recipes or rid in found:
                continue
            if not inventory_images.inspect_image(path, relative, {})['error']:
                found[rid] = path
                if len(found) % 100 == 0:
                    progress(f'Image scan: matched {len(found)} recipes with readable pictures.')
    return [{**recipe, '_image_path': found[rid]} for rid, recipe in recipes.items() if rid in found]


def source_paragraph(recipe, styles):
    url = recipe.get('source_url') or ''
    credit = ', '.join(dict.fromkeys(x for x in (recipe.get('author'), recipe.get('publisher')) if x))
    text = ('Adapted from ' + escape(credit) + '<br/>' if credit else '')
    if url:
        safe = escape(url, {'"': '&quot;'})
        display_url = quote(url, safe=":/?#[]@!$&'()*+,;=%")
        text += '<link href="' + safe + '">' + escape(display_url) + '</link>'
    if not text:
        return None
    return Paragraph(text, styles['source'])


def source_block(recipe, styles, with_qr):
    url = recipe.get('source_url') or ''
    paragraph = source_paragraph(recipe, styles)
    if paragraph is None:
        return []
    if not with_qr or not url or not url.lower().startswith(('https://', 'http://')):
        return [Spacer(1, 8), paragraph]
    table = Table([[QRCode(url), paragraph]], colWidths=[1.3 * inch, 5.0 * inch], hAlign='LEFT')
    table.setStyle(TableStyle([('VALIGN', (0, 0), (-1, -1), 'MIDDLE'), ('LEFTPADDING', (0, 0), (-1, -1), 0), ('RIGHTPADDING', (0, 0), (-1, -1), 6)]))
    return [Spacer(1, 8), table]


def recipe_flowables(recipe, styles, with_qr, photo_path=None):
    flow = [RecipeHeading(recipe, styles['recipe'])]
    if recipe.get('introduction'):
        flow.append(Paragraph(escape(recipe['introduction']), styles['body']))
    details = [label + ' ' + str(recipe[key]) for key, label in [('prep_time', 'Prep'), ('cook_time', 'Cook'), ('total_time', 'Total')] if recipe.get(key)]
    if recipe.get('servings'):
        details.append(str(recipe['servings']))
    if details:
        flow.append(Paragraph(escape(' | '.join(details)), styles['meta']))
    flow.append(Paragraph('Ingredients', styles['label']))
    ingredients = []
    for ingredient in recipe.get('ingredients', []):
        if ingredient.startswith('## '):
            ingredients.append(Paragraph(escape(ingredient[3:]), styles['ingredient_group']))
        else:
            ingredients.append(Paragraph('- ' + escape(ingredient), styles['ingredient']))
    beside_ingredients = bool(photo_path or (ingredients and source_paragraph(recipe, styles)))
    if beside_ingredients:
        image = PhotoAndSource(photo_path, recipe, styles, with_qr)
        flow.append(RecipeImageAndFlowables(image, ingredients, imageSide='right', imageLeftPadding=12, imageRightPadding=0))
    else:
        flow.extend(ingredients)
    flow.append(Paragraph('Directions', styles['label']))
    for number, step in enumerate(recipe.get('directions', []), 1):
        flow.append(Paragraph('<font color="#ad4f27"><b>' + str(number) + '.</b></font> ' + escape(step), styles['direction']))
    if recipe.get('recipe_notes'):
        flow.append(Paragraph('Notes', styles['label']))
        flow.extend(Paragraph('[' + escape(note['marker']) + '] ' + escape(note['text']), styles['ingredient'])
                    for note in recipe['recipe_notes'])
    if recipe.get('source_notes'):
        flow.append(Paragraph('Source note', styles['review']))
        flow.extend(Paragraph(escape(note), styles['body']) for note in recipe['source_notes'])
    if recipe.get('review_notes'):
        flow.append(Paragraph('Needs review', styles['review']))
        flow.extend(Paragraph('- ' + escape(note), styles['ingredient']) for note in recipe['review_notes'])
    if not beside_ingredients:
        flow.extend(source_block(recipe, styles, with_qr))
    return flow


def draw_footer(canvas, document):
    canvas.saveState()
    canvas.setFont('Cookbook', 8)
    canvas.setFillColor(colors.HexColor('#6b7569'))
    canvas.drawRightString(letter[0] - document.rightMargin, 0.42 * inch, str(document.page))
    canvas.restoreState()


def draw_sidebar(canvas, category, subcategory, page_number):
    canvas.saveState()
    width = 30
    x = 8 if page_number % 2 == 0 else letter[0] - 8 - width
    category_color, subcategory_color = SIDEBAR_COLORS.get(category, SIDEBAR_COLORS['Other'])
    canvas.setFillColor(colors.HexColor(category_color))
    canvas.rect(x, 0, width, letter[1], stroke=0, fill=1)

    def vertical_label(text, bottom, height, background):
        canvas.setFillColor(colors.HexColor(background))
        canvas.rect(x, bottom, width, height, stroke=0, fill=1)
        text = render_recipes.ascii_text(text).upper()
        font_size = min(9, 9 * (height - 20) / max(pdfmetrics.stringWidth(text, 'Cookbook-Bold', 9), 1))
        canvas.saveState()
        canvas.translate(x + width / 2 + font_size * .35, bottom + height / 2)
        canvas.rotate(90)
        canvas.setFillColor(colors.white)
        canvas.setFont('Cookbook-Bold', font_size)
        canvas.drawCentredString(0, 0, text)
        canvas.restoreState()

    if subcategory:
        vertical_label(category, letter[1] / 2, letter[1] / 2, category_color)
        vertical_label(subcategory, 0, letter[1] / 2, subcategory_color)
    else:
        vertical_label(category, 0, letter[1], category_color)
    canvas.restoreState()


def draw_cover(canvas, document, cover_path=DEFAULT_COVER):
    windows_fonts = Path(os.environ.get('WINDIR', 'C:/Windows')) / 'Fonts'
    candidates = [
        (windows_fonts / 'arial.ttf', windows_fonts / 'arialbd.ttf'),
        (Path('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'), Path('/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf')),
        (Path('/System/Library/Fonts/Supplemental/Arial.ttf'), Path('/System/Library/Fonts/Supplemental/Arial Bold.ttf')),
    ]
    for regular_path, bold_path in candidates:
        if regular_path.is_file():
            regular = TTFont('CoverUnicode', str(regular_path))
            if 0x2014 in regular.face.charWidths:
                pdfmetrics.registerFont(regular)
                pdfmetrics.registerFont(TTFont('CoverUnicode-Bold', str(bold_path if bold_path.is_file() else regular_path)))
                break
    else:
        raise RuntimeError('A Unicode font with an em dash is needed for the exact cover verses (Arial or DejaVu Sans).')
    canvas.saveState()
    canvas.drawImage(str(cover_path), 0, 0, width=letter[0], height=letter[1])
    title_style = ParagraphStyle('CoverTitleArt', fontName='Cookbook-Bold', fontSize=32, leading=39,
                                 alignment=TA_CENTER, textColor=colors.HexColor('#3c4437'))
    dedication_style = ParagraphStyle('CoverDedicationArt', fontName='Cookbook', fontSize=13, leading=19,
                                      alignment=TA_CENTER, textColor=colors.HexColor('#455341'))
    reference_style = ParagraphStyle('CoverVerseReference', fontName='CoverUnicode-Bold', fontSize=10, leading=13,
                                     alignment=TA_CENTER, textColor=colors.HexColor('#855038'))
    verse_style = ParagraphStyle('CoverVerseText', fontName='CoverUnicode', fontSize=10, leading=13,
                                 alignment=TA_CENTER, textColor=colors.HexColor('#374035'))
    width = 3.8 * inch
    left = (letter[0] - width) / 2

    def draw_centered(text, style, top):
        paragraph = Paragraph(escape(text), style)
        _, height = paragraph.wrap(width, letter[1])
        paragraph.drawOn(canvas, left, top - height)

    draw_centered('Cookbook', title_style, 8.9 * inch)
    for text, top in [('To Jacqueline', 7.9), ('From Darrell', 7.5), ('December 2026', 7.1)]:
        draw_centered(text, dedication_style, top * inch)
    paragraphs = []
    for reference, verse in COVER_VERSES:
        ref = Paragraph(escape(reference), reference_style)
        text = Paragraph(escape(verse), verse_style)
        ref_height = ref.wrap(width, letter[1])[1]
        text_height = text.wrap(width, letter[1])[1]
        paragraphs.append((ref, ref_height, text, text_height))
    top = 1.3 * inch + sum(ref_height + 3 + text_height + 11 for _, ref_height, _, text_height in paragraphs)
    for ref, ref_height, text, text_height in paragraphs:
        top -= ref_height
        ref.drawOn(canvas, left, top)
        top -= 3 + text_height
        text.drawOn(canvas, left, top)
        top -= 11
    canvas.restoreState()


def create_pdf(root, output, with_qr=True, image_root=None, lookup_output=None, with_photos=True, cover_path=DEFAULT_COVER, per_category=None):
    if not cover_path.is_file():
        raise FileNotFoundError('Cookbook cover image is missing: ' + str(cover_path))
    progress('Preparing current cookbook data...')
    setup_fonts()
    styles = make_styles()
    with tempfile.TemporaryDirectory() as directory:
        source = Path(directory) / 'cookbook.json'
        render_recipes.render(root, source, output_format='json', per_category=per_category)
        data = json.loads(source.read_text(encoding='utf-8'))
    progress('Scanning candidate images...')
    pictures = recipes_with_pictures(data, image_root or root / 'candidate_images')
    progress(f'Image scan complete: {len(pictures)} cookbook recipes have readable pictures.')
    photo_paths = {r['recipe_id']: r['_image_path'] for r in pictures}
    lookup_output = lookup_output or output.with_name(output.stem + '_picture_lookup.pdf')
    if lookup_output.resolve() == output.resolve():
        raise ValueError('Cookbook and picture lookup must have different output paths')
    output.parent.mkdir(parents=True, exist_ok=True)
    temp_pdf = output.with_name(output.name + '.tmp')
    document = CookbookDocument(str(temp_pdf), pagesize=letter, leftMargin=.8 * inch, rightMargin=.8 * inch, topMargin=.5 * inch, bottomMargin=.5 * inch, title='Cookbook', progress_label='Cookbook PDF')
    toc = TableOfContents()
    toc.levelStyles = [styles['toc0'], styles['toc1']]
    story = [Spacer(1, 1), PageBreak(), Paragraph('Contents', styles['section']), toc]
    recipe_total = sum(len(section['recipes']) for section in data['sections'])
    prepared = 0
    progress(f'Preparing {recipe_total} recipes and their pictures...')
    for section_number, section in enumerate(data['sections']):
        story.append(PageBreak())
        section_name = section['name']
        key = 's-' + hashlib.sha256(section_name.encode('utf-8')).hexdigest()[:16]
        story.append(TocHeading(section_name, styles['section'], 0, key))
        has_subcategories = any(recipe.get('subcategory') for recipe in section['recipes'])
        previous = object()
        for recipe in section['recipes']:
            subcategory = recipe.get('subcategory')
            if subcategory != previous:
                if isinstance(previous, (str, type(None))):
                    story.append(PageBreak())
                if subcategory:
                    key = 'sub-' + hashlib.sha256((section_name + '\0' + subcategory).encode('utf-8')).hexdigest()[:16]
                    story.append(TocHeading(subcategory, styles['subsection'], 1, key))
                elif has_subcategories:
                    story.append(TocHeading('Other', styles['subsection'], 1, 'sub-' + hashlib.sha256((section_name + '\0').encode('utf-8')).hexdigest()[:16]))
            previous = subcategory
            path = photo_paths.get(recipe['recipe_id']) if with_photos else None
            flow = recipe_flowables(recipe, styles, with_qr, path)
            ingredients_index = next(i for i, item in enumerate(flow) if isinstance(item, Paragraph) and item.getPlainText() == 'Ingredients')
            story.append(KeepTogether(flow[:ingredients_index + 1]))
            story.extend(flow[ingredients_index + 1:])
            story.append(Spacer(1, 18))
            prepared += 1
            if prepared % 25 == 0 or prepared == recipe_total:
                progress(f'Prepared {prepared}/{recipe_total} cookbook recipes.')
    progress('Laying out the cookbook PDF; page numbers may require multiple passes...')
    document.multiBuild(story, onFirstPage=partial(draw_cover, cover_path=cover_path), onLaterPages=draw_footer)
    progress(f'Cookbook layout complete: {document.page} pages.')
    missing_pages = [r['recipe_id'] for r in pictures if r['recipe_id'] not in document.recipe_pages]
    if missing_pages:
        raise ValueError('Could not find cookbook pages for: ' + ', '.join(missing_pages))
    lookup_output.parent.mkdir(parents=True, exist_ok=True)
    temp_lookup = lookup_output.with_name(lookup_output.name + '.tmp')
    lookup_intro = 'Recipes with pictures, grouped by category and subcategory. Page numbers refer to the accompanying cookbook.'
    if with_qr:
        lookup_intro += ' Scan the QR code or select the recipe title to open its original page.'
    else:
        lookup_intro += ' Select the recipe title to open its original page.'
    progress('Preparing the separate picture lookup...')
    lookup_story = [Paragraph('Recipes with Pictures', styles['section']),
                    Paragraph(lookup_intro, styles['body']),
                    PictureLookup(pictures, document.recipe_pages, styles, with_qr)]
    lookup_document = ProgressDocument(str(temp_lookup), pagesize=letter, leftMargin=.8 * inch, rightMargin=.8 * inch,
                                       topMargin=.4 * inch, bottomMargin=.55 * inch, title='Recipes with Pictures', progress_label='Picture lookup')
    lookup_document.build(lookup_story, onFirstPage=draw_footer, onLaterPages=draw_footer)
    progress(f'Picture lookup layout complete: {lookup_document.page} pages.')
    progress('Saving both finished PDFs...')
    temp_pdf.replace(output)
    temp_lookup.replace(lookup_output)
    print(f"Created {output}")
    print(f"Created {lookup_output} with {len(pictures)} recipes.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, default=Path('cookbook_data'), help='Cookbook data directory')
    parser.add_argument('--file', type=Path, help='Output path (PDF by default, or text with --text)')
    parser.add_argument('--text', action='store_true', help='Write a plain-text cookbook instead of creating PDFs')
    parser.add_argument('--no-qr', action='store_true', help='Omit source QR codes')
    parser.add_argument('--no-photos', action='store_true', help='Omit photos from recipe pages')
    parser.add_argument('--images', type=Path, help='Candidate image directory (default: <data directory>/candidate_images)')
    parser.add_argument('--lookup-file', type=Path, help='Output path for the separate picture lookup PDF')
    parser.add_argument('--cover', type=Path, default=DEFAULT_COVER, help='Cover background image')
    parser.add_argument('--per-category', type=render_recipes.positive_integer, help='Include at most this many recipes per category, in cookbook order')
    args = parser.parse_args()
    if args.text:
        name = 'cookbook.txt' if args.per_category is None else f'cookbook_sample_{args.per_category}.txt'
        render_recipes.render(args.out, args.file or args.out / name, include_qr=False,
                              output_format='text', per_category=args.per_category)
    else:
        name = 'cookbook.pdf' if args.per_category is None else f'cookbook_sample_{args.per_category}.pdf'
        create_pdf(args.out, args.file or args.out / name, not args.no_qr, args.images, args.lookup_file, not args.no_photos, args.cover, args.per_category)


if __name__ == '__main__':
    main()
