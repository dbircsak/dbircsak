"""Compare the current cookbook style with a restrained color accent."""
import argparse
import json
import tempfile
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib.pagesizes import letter
from reportlab.lib.units import inch
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate

import create_cookbook_pdf as cookbook
import render_recipes


EXAMPLES = ('f495615cf5a4aab7', '6996384d26e82c46')


def create_sample(root, output, image_root=None):
    cookbook.setup_fonts()
    styles = cookbook.make_styles()
    # Keep the first half as the original neutral style for comparison.
    neutral_styles = dict(styles)
    neutral_styles['review'] = styles['label']
    with tempfile.TemporaryDirectory() as temp:
        path = Path(temp) / 'cookbook.json'
        render_recipes.render(root, path, output_format='json')
        data = json.loads(path.read_text(encoding='utf-8'))
    recipes = {r['recipe_id']: r for section in data['sections'] for r in section['recipes'] if r.get('recipe_id')}
    missing = [rid for rid in EXAMPLES if rid not in recipes]
    if missing:
        raise ValueError('Example recipes are missing: ' + ', '.join(missing))
    photos = {r['recipe_id']: r['_image_path'] for r in cookbook.recipes_with_pictures(data, image_root or root / 'candidate_images') if r['recipe_id'] in EXAMPLES}
    story = []
    for label, use_accents in [('Current style', False), ('Color accents', True)]:
        for rid in EXAMPLES:
            if story:
                story.append(PageBreak())
            story.append(Paragraph(label, styles['subsection']))
            flow = cookbook.recipe_flowables(recipes[rid], styles if use_accents else neutral_styles, with_qr=True, photo_path=photos.get(rid))
            if not use_accents:
                neutral_flow = []
                for item in flow:
                    if isinstance(item, Paragraph) and item.style is styles['direction']:
                        item = Paragraph(escape(item.getPlainText()), styles['direction'])
                    neutral_flow.append(item)
                flow = neutral_flow
            story.extend(flow)
    output.parent.mkdir(parents=True, exist_ok=True)
    tmp = output.with_name(output.name + '.tmp')
    document = SimpleDocTemplate(str(tmp), pagesize=letter, leftMargin=.8 * inch, rightMargin=.8 * inch,
                                 topMargin=.75 * inch, bottomMargin=.7 * inch, title='Cookbook Color Sample')
    document.build(story, onFirstPage=cookbook.draw_footer, onLaterPages=cookbook.draw_footer)
    tmp.replace(output)
    print('Created', output)
    print('Examples:', ', '.join(recipes[rid]['title'] for rid in EXAMPLES))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, default=Path('cookbook_data'))
    parser.add_argument('--images', type=Path, help='Candidate image directory')
    parser.add_argument('--file', type=Path, help='Sample PDF path')
    args = parser.parse_args()
    create_sample(args.out, args.file or args.out / 'cookbook_color_sample.pdf', args.images)


if __name__ == '__main__':
    main()
