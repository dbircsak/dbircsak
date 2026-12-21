import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import recipe_audit_tracker as audit


class TrackerTests(unittest.TestCase):
    def test_detects_changed_inputs_and_preserves_existing_tracker(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'pages').mkdir()
            recipe = {'recipe_id': 'one', 'title': 'Soup', 'ingredients': ['water']}
            draft = {'recipe_id': 'one', 'directions': ['Mix.']}
            for name, value in [('recipe_drafts.json', [draft]), ('standardized_recipes.json', [recipe])]:
                (root / name).write_text(json.dumps(value), encoding='utf-8')
            (root / 'pages' / 'one.json').write_text('{}', encoding='utf-8')
            target = root / 'tracker.json'
            with patch.object(audit, 'SEED', {'one': ('report.md', [])}):
                audit.initialize(root, target)
                with self.assertRaises(FileExistsError):
                    audit.initialize(root, target)
                draft['directions'] = ['Cook.']
                (root / 'recipe_drafts.json').write_text(json.dumps([draft]), encoding='utf-8')
                (root / 'pages' / 'one.json').write_text('{"changed": true}', encoding='utf-8')
                output = io.StringIO()
                with contextlib.redirect_stdout(output):
                    audit.summarize(root, target)
                self.assertIn('Reviewed recipes with changed inputs: one', output.getvalue())
                self.assertIn('Reviewed recipes with changed source page: one', output.getvalue())


if __name__ == '__main__':
    unittest.main()
