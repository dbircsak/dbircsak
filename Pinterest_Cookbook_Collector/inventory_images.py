"""Inventory candidate images and estimate print resolution for common sizes."""
import argparse
import csv
import json
import re
import statistics
import warnings
from collections import Counter
from pathlib import Path

from PIL import Image, UnidentifiedImageError


PRINT_SIZES = ((3, 2.25), (4, 3), (6, 4.5))
FIELDS = ('path', 'recipe_id', 'recipe_title', 'format', 'width_px', 'height_px',
          'orientation', 'aspect_ratio', 'file_size_bytes', 'color_mode', 'frames',
          'exif_orientation', 'embedded_dpi_x', 'embedded_dpi_y', 'ppi_3x2_25',
          'ppi_4x3', 'ppi_6x4_5', 'error')


def load_titles(root):
    source = root / 'standardized_recipes.json'
    drafts_file = root / 'recipe_drafts.json'
    if not source.exists():
        return {}
    recipes = json.loads(source.read_text(encoding='utf-8-sig'))
    titles = {r['recipe_id']: r.get('title', '') for r in recipes}
    if drafts_file.exists():
        for draft in json.loads(drafts_file.read_text(encoding='utf-8-sig')):
            if draft.get('title'):
                titles[draft['recipe_id']] = draft['title']
    return titles


def recipe_id(relative):
    for part in reversed(relative.parts[:-1]):
        match = re.search(r'(?:^|-)([0-9a-f]{16})$', part, re.I)
        if match:
            return match.group(1).lower()
    return ''


def inspect_image(path, relative, titles):
    rid = recipe_id(relative)
    row = {key: '' for key in FIELDS}
    row.update(path=relative.as_posix(), recipe_id=rid, recipe_title=titles.get(rid, ''),
               file_size_bytes=path.stat().st_size)
    try:
        with warnings.catch_warnings():
            warnings.simplefilter('error', Image.DecompressionBombWarning)
            with Image.open(path) as image:
                orientation = image.getexif().get(274, 1)
                width, height = image.size
                if orientation in (5, 6, 7, 8):
                    width, height = height, width
                if width < 1 or height < 1:
                    raise ValueError('Invalid image dimensions')
                dpi = image.info.get('dpi')
                row.update(format=image.format or '', width_px=width, height_px=height,
                           orientation='landscape' if width > height else 'portrait' if height > width else 'square',
                           aspect_ratio=round(width / height, 3), color_mode=image.mode,
                           frames=getattr(image, 'n_frames', 1), exif_orientation=orientation)
                if isinstance(dpi, (tuple, list)) and len(dpi) >= 2:
                    row['embedded_dpi_x'], row['embedded_dpi_y'] = str(dpi[0]), str(dpi[1])
                for (w, h), field in zip(PRINT_SIZES, ('ppi_3x2_25', 'ppi_4x3', 'ppi_6x4_5')):
                    row[field] = round(min(width / w, height / h), 1)
            # Some formats require verify immediately after opening, before EXIF reads.
            with Image.open(path) as image:
                image.verify()
    except (OSError, ValueError, SyntaxError, RuntimeError, UnidentifiedImageError,
            Image.DecompressionBombWarning, Image.DecompressionBombError) as exc:
        row['error'] = f'{type(exc).__name__}: {exc}'
    return row


def percentile(values, percent):
    if not values:
        return None
    values = sorted(values)
    pos = (len(values) - 1) * percent / 100
    lo, hi = int(pos), min(int(pos) + 1, len(values) - 1)
    return round(values[lo] + (values[hi] - values[lo]) * (pos - lo), 1)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input', type=Path, default=Path('cookbook_data/candidate_images'))
    parser.add_argument('--data', type=Path, default=Path('cookbook_data'), help='Recipe data directory')
    parser.add_argument('--output', type=Path, default=Path('cookbook_data/image_inventory'))
    args = parser.parse_args()
    if not args.input.is_dir():
        parser.error('Input folder does not exist')
    if args.output.resolve() == args.input.resolve() or args.output.resolve().is_relative_to(args.input.resolve()):
        parser.error('Output directory must be outside the input folder')
    titles = load_titles(args.data)
    rows = []
    for path in sorted(args.input.rglob('*')):
        if not path.is_file():
            continue
        rows.append(inspect_image(path, path.relative_to(args.input), titles))
        if len(rows) % 250 == 0:
            print(f'Inspected {len(rows)} files...', flush=True)
    good = [r for r in rows if not r['error']]
    errors = [r for r in rows if r['error']]
    counts = Counter(r['recipe_id'] for r in good if r['recipe_id'])
    matched = [r for r in good if r['recipe_id'] in titles]
    matched_ids = {r['recipe_id'] for r in matched}
    missing = sorted(({'recipe_id': rid, 'title': title} for rid, title in titles.items() if rid not in matched_ids), key=lambda r: r['title'].casefold())
    summary = {
        'input_directory': str(args.input), 'files_inspected': len(rows),
        'readable_images': len(good), 'unreadable_or_non_image_files': len(errors),
        'recipe_ids_with_images': len(counts),
        'recipe_ids_with_one_image': sum(n == 1 for n in counts.values()),
        'recipe_ids_with_multiple_images': sum(n > 1 for n in counts.values()),
        'images_without_known_recipe': sum(not r['recipe_id'] or not r['recipe_title'] for r in good),
        'cookbook_recipes_with_images': len(matched_ids), 'cookbook_recipes_without_images': len(missing),
        'images_for_cookbook_recipes': len(matched),
        'orientations': dict(Counter(r['orientation'] for r in good)),
        'formats': dict(Counter(r['format'] for r in good)),
        'width_px': {f'p{p}': percentile([r['width_px'] for r in good], p) for p in (0, 10, 50, 90, 100)},
        'height_px': {f'p{p}': percentile([r['height_px'] for r in good], p) for p in (0, 10, 50, 90, 100)},
        'print_sizes': [],
        'print_resolution_note': 'PPI estimates assume each image fills the stated landscape 4:3 box with center cropping; no upscaling. Embedded DPI does not determine image quality.',
    }
    for (w, h), field in zip(PRINT_SIZES, ('ppi_3x2_25', 'ppi_4x3', 'ppi_6x4_5')):
        ppis = [r[field] for r in good]
        summary['print_sizes'].append({'width_inches': w, 'height_inches': h,
                                       'at_least_150_ppi': sum(x >= 150 for x in ppis),
                                       'at_least_300_ppi': sum(x >= 300 for x in ppis),
                                       'cookbook_images_at_least_150_ppi': sum(r[field] >= 150 for r in matched),
                                       'cookbook_images_at_least_300_ppi': sum(r[field] >= 300 for r in matched),
                                       'median_ppi': round(statistics.median(ppis), 1) if ppis else None})
    args.output.mkdir(parents=True, exist_ok=True)
    with (args.output / 'image_inventory.csv').open('w', encoding='utf-8-sig', newline='') as file:
        writer = csv.DictWriter(file, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    with (args.output / 'recipes_without_images.csv').open('w', encoding='utf-8-sig', newline='') as file:
        writer = csv.DictWriter(file, fieldnames=('recipe_id', 'title'))
        writer.writeheader()
        writer.writerows(missing)
    (args.output / 'image_inventory.json').write_text(json.dumps({'summary': summary, 'images': rows}, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    (args.output / 'image_summary.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(f"Inspected {len(rows)} files: {len(good)} readable images, {len(errors)} unreadable or non-image files.")
    print(f"Images cover {len(counts)} recipe IDs; {summary['recipe_ids_with_multiple_images']} have multiple candidates.")
    print(f"Current cookbook: {len(matched_ids)} recipes have images; {len(missing)} do not.")
    for size in summary['print_sizes']:
        print(f"{size['width_inches']} x {size['height_inches']} inches: {size['at_least_150_ppi']}/{len(good)} at 150 PPI; {size['at_least_300_ppi']}/{len(good)} at 300 PPI.")
    print(f'Reports saved in {args.output}')


if __name__ == '__main__':
    main()
