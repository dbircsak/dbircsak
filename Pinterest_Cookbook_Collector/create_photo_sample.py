"""Create a small PDF comparing cropped and uncropped cookbook photos."""
import argparse
import io
import json
import tempfile
from pathlib import Path
from xml.sax.saxutils import escape

from PIL import Image as PILImage, ImageOps
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.units import inch
from reportlab.platypus import Image, PageBreak, Paragraph, SimpleDocTemplate, Spacer

import create_cookbook_pdf as cookbook
import inventory_images
import render_recipes


def select_examples(data, image_root):
    recipes = {r['recipe_id']: r for section in data['sections'] for r in section['recipes'] if r.get('recipe_id')}
    choices = {'portrait': [], 'square': [], 'landscape': []}
    for path in sorted(image_root.rglob('*')):
        if not path.is_file():
            continue
        relative = path.relative_to(image_root)
        rid = inventory_images.recipe_id(relative)
        if rid not in recipes:
            continue
        info = inventory_images.inspect_image(path, relative, {})
        if info['error']:
            continue
        recipe = recipes[rid]
        # Favor clear, reasonably sized photographs and concise complete recipes.
        complexity = len(recipe.get('ingredients', [])) + sum(len(s) for s in recipe.get('directions', [])) / 100
        score = (min(info['width_px'], info['height_px']) < 700, complexity, recipe['title'].casefold())
        choices[info['orientation']].append((score, recipe, path, info))
    missing = [name for name, items in choices.items() if not items]
    if missing:
        raise ValueError('No matched candidate image for: ' + ', '.join(missing))
    return [(name, *min(choices[name], key=lambda item: item[0])[1:]) for name in ('portrait', 'square', 'landscape')]


def photo_image(path, treatment):
    with PILImage.open(path) as source:
        image = ImageOps.exif_transpose(source).convert('RGB')
        if treatment == 'crop':
            image = ImageOps.fit(image, (1200, 900), method=PILImage.Resampling.LANCZOS)
        else:
            fitted = ImageOps.contain(image, (1200, 900), method=PILImage.Resampling.LANCZOS)
            image = PILImage.new('RGB', (1200, 900), 'white')
            image.paste(fitted, ((1200 - fitted.width) // 2, (900 - fitted.height) // 2))
        buffer = io.BytesIO()
        image.save(buffer, format='JPEG', quality=90)
        buffer.seek(0)
    return Image(buffer, width=3 * inch, height=2.25 * inch, hAlign='LEFT')


def create_sample(root, image_root, output):
    if not image_root.is_dir():
        raise FileNotFoundError('Candidate image directory does not exist: ' + str(image_root))
    cookbook.setup_fonts()
    styles = cookbook.make_styles()
    with tempfile.TemporaryDirectory() as temp:
        source = Path(temp) / 'cookbook.json'
        render_recipes.render(root, source, output_format='json')
        data = json.loads(source.read_text(encoding='utf-8'))
    examples = select_examples(data, image_root)
    story = []
    for treatment, label in [('crop', 'Option A: Cropped to fill 3 x 2.25 inches'),
                             ('fit', 'Option B: Entire image fitted within 3 x 2.25 inches')]:
        for orientation, recipe, path, info in examples:
            if story:
                story.append(PageBreak())
            story.append(Paragraph(escape(label), styles['subsection']))
            story.append(Paragraph(escape(orientation.title() + ' original: ' + str(info['width_px']) + ' x ' + str(info['height_px']) + ' pixels'), styles['meta']))
            flow = cookbook.recipe_flowables(recipe, styles, with_qr=True)
            ingredients = next(i for i, item in enumerate(flow) if isinstance(item, Paragraph) and item.getPlainText() == 'Ingredients')
            flow[ingredients:ingredients] = [photo_image(path, treatment), Spacer(1, 8)]
            story.extend(flow)
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = output.with_name(output.name + '.tmp')
    document = SimpleDocTemplate(str(temporary), pagesize=letter, leftMargin=.8 * inch, rightMargin=.8 * inch,
                                 topMargin=.75 * inch, bottomMargin=.7 * inch, title='Cookbook Photo Layout Sample')
    document.build(story, onFirstPage=cookbook.draw_footer, onLaterPages=cookbook.draw_footer)
    temporary.replace(output)
    print('Created', output)
    for orientation, recipe, path, _ in examples:
        print(f"{orientation}: {recipe['title']} ({path})")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, default=Path('cookbook_data'))
    parser.add_argument('--images', type=Path, help='Candidate image directory')
    parser.add_argument('--file', type=Path, help='Output PDF path')
    args = parser.parse_args()
    create_sample(args.out, args.images or args.out / 'candidate_images', args.file or args.out / 'cookbook_photo_sample.pdf')


if __name__ == '__main__':
    main()
