import hashlib
import json
import tempfile
import unittest
import zipfile
from pathlib import Path

import backup_cookbook


class BackupTests(unittest.TestCase):
    def test_backup_preserves_work_and_excludes_environment_files(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / 'project'
            files = {
                'cookbook_data/recipe_drafts.json': b'[{"title":"Soup"}]',
                'cookbook_data/pages/one.json': b'cached source',
                'cookbook_data/candidate_images/recipe-a/photo.jpg': b'original photo bytes',
                'cookbook_data/image_candidates.json': b'selection history',
                'cookbook_data/my_review.json': b'personal notes',
                'cookbook_data/personal_notes.txt': b'personal recipe notes',
                'cookbook_data/cookbook.pdf': b'%PDF-1.4 example',
                'manual_imports/saved.html': b'saved page',
                'render_recipes.py': b'print(1)',
                '.env': b'secret',
                '.browser-packages/browser.dat': b'browser',
                '.git/config': b'git data',
                'backups/old.zip': b'old backup',
            }
            for name, content in files.items():
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(content)
            target = root / 'backups' / 'book.zip'
            backup_cookbook.create_backup(root, target)
            with zipfile.ZipFile(target) as archive:
                self.assertIsNone(archive.testzip())
                names = set(archive.namelist())
                for name in list(files)[:9]:
                    self.assertIn(name, names)
                    self.assertEqual(archive.read(name), files[name])
                for name in list(files)[9:]:
                    self.assertNotIn(name, names)
                self.assertNotIn('backups/book.zip', names)
                metadata = json.loads(archive.read(backup_cookbook.METADATA_NAME))
                recorded = {item['path']: item for item in metadata['files']}
                self.assertEqual(recorded['cookbook_data/my_review.json']['sha256'], hashlib.sha256(b'personal notes').hexdigest())
            with self.assertRaises(FileExistsError):
                backup_cookbook.create_backup(root, target)
            self.assertTrue(target.is_file())

    def test_workspace_without_cookbook_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            with self.assertRaisesRegex(ValueError, 'does not contain cookbook_data'):
                backup_cookbook.create_backup(root, root / 'backup.zip')

    def test_restored_backup_can_be_backed_up_again(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / 'original'
            image = root / 'cookbook_data' / 'candidate_images' / 'recipe' / 'selected.jpg'
            image.parent.mkdir(parents=True)
            image.write_bytes(b'original photo')
            first = Path(temp) / 'first.zip'
            backup_cookbook.create_backup(root, first)
            restored = Path(temp) / 'restored'
            with zipfile.ZipFile(first) as archive:
                archive.extractall(restored)
            second = Path(temp) / 'second.zip'
            backup_cookbook.create_backup(restored, second)
            with zipfile.ZipFile(second) as archive:
                self.assertEqual(archive.read('cookbook_data/candidate_images/recipe/selected.jpg'), b'original photo')
                self.assertEqual(archive.namelist().count(backup_cookbook.METADATA_NAME), 1)


if __name__ == '__main__':
    unittest.main()
