import tempfile
import unittest
from pathlib import Path

from PIL import Image

import inventory_images


class InventoryTests(unittest.TestCase):
    def test_dimensions_and_resolution_use_exif_orientation(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            folder = root / 'Recipe-0123456789abcdef'
            folder.mkdir()
            image = Image.new('RGB', (1200, 800), 'white')
            exif = image.getexif()
            exif[274] = 6
            path = folder / 'image.jpg'
            image.save(path, exif=exif)
            row = inventory_images.inspect_image(path, path.relative_to(root), {'0123456789abcdef': 'Recipe'})
            self.assertEqual((row['width_px'], row['height_px']), (800, 1200))
            self.assertEqual(row['orientation'], 'portrait')
            self.assertEqual(row['recipe_title'], 'Recipe')
            self.assertEqual(row['ppi_4x3'], 200)
            self.assertFalse(row['error'])

    def test_invalid_file_is_reported(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / 'bad.jpg'
            path.write_text('not an image', encoding='ascii')
            row = inventory_images.inspect_image(path, Path('bad.jpg'), {})
            self.assertTrue(row['error'])


if __name__ == '__main__':
    unittest.main()
