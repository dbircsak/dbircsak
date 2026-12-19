import argparse
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import collect_images


class ImageCollectionTests(unittest.TestCase):
    def test_unchanged_recipe_does_not_rewrite_manifest(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            url = 'https://example.com/recipe.jpg'
            recipe = {'recipe_id': 'one', 'title': 'Recipe', 'source_url': 'https://example.com/recipe',
                      'status': 'extracted', 'photo_urls': [url]}
            manifest = {'one': {'title': 'Recipe', 'source_url': recipe['source_url'],
                                'page_checked': True, 'items': {url: {'file': 'image.jpg'}}}}
            (root / 'recipes.json').write_text(json.dumps([recipe]), encoding='utf-8')
            (root / 'image_candidates.json').write_text(json.dumps(manifest), encoding='utf-8')
            args = argparse.Namespace(out=root, manual=root / 'manual', limit=0, delay=0, workers=1, max_images=12)
            with patch.object(collect_images.app, 'save_json') as save, \
                    patch.object(collect_images.ImageFetcher, 'fetch') as fetch:
                collect_images.collect(args)
            save.assert_not_called()
            fetch.assert_not_called()

    def test_new_recipe_without_images_is_saved(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            recipe = {'recipe_id': 'one', 'title': 'Recipe', 'source_url': 'https://example.com/recipe',
                      'status': 'extracted', 'photo_urls': []}
            (root / 'recipes.json').write_text(json.dumps([recipe]), encoding='utf-8')
            args = argparse.Namespace(out=root, manual=root / 'manual', limit=0, delay=0, workers=1, max_images=12)
            with patch.object(collect_images.ImageFetcher, 'fetch', side_effect=OSError('unavailable')):
                collect_images.collect(args)
            saved = json.loads((root / 'image_candidates.json').read_text(encoding='utf-8'))
            self.assertEqual(saved['one']['page_error'], 'unavailable')


if __name__ == '__main__':
    unittest.main()
