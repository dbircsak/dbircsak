"""Create a single-page cookbook cover preview without rebuilding the book."""
import argparse
from pathlib import Path

from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas

import create_cookbook_pdf as cookbook


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cover', type=Path, default=cookbook.DEFAULT_COVER)
    parser.add_argument('--file', type=Path, default=Path('cookbook_data/cookbook_cover_preview.pdf'))
    args = parser.parse_args()
    if not args.cover.is_file():
        parser.error('Cover image not found: ' + str(args.cover))
    args.file.parent.mkdir(parents=True, exist_ok=True)
    tmp = args.file.with_name(args.file.name + '.tmp')
    cookbook.setup_fonts()
    page = canvas.Canvas(str(tmp), pagesize=letter, pageCompression=1)
    cookbook.draw_cover(page, None, cover_path=args.cover)
    page.showPage()
    page.save()
    tmp.replace(args.file)
    print('Created', args.file)


if __name__ == '__main__':
    main()
