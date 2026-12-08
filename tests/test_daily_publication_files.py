import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import daily_publication_files as files


class PublicationFilesTests(unittest.TestCase):
    def test_missing_archive_is_staged_and_index_drift_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            subprocess.run(['git', 'init', '-q', directory], check=True)
            subprocess.run(['git', '-C', directory, '-c', 'user.name=Test', '-c', 'user.email=test@example.com',
                            'commit', '-q', '--allow-empty', '-m', 'init'], check=True)
            archive = root / 'archive/lessons/2026-12-08.json'
            archive.parent.mkdir(parents=True)
            archive.write_text('validated archive')
            with patch.object(files, 'required_files', return_value=['archive/lessons/2026-12-08.json']):
                with self.assertRaises(ValueError):
                    files.check_tree(root, '2026-12-08', 'index')
                files.stage(root, '2026-12-08')
                archive.write_text('changed after staging')
                with self.assertRaisesRegex(ValueError, 'differs'):
                    files.check_tree(root, '2026-12-08', 'index')

    def test_stage_rejects_unrelated_work_before_mutating_index(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            subprocess.run(['git', 'init', '-q', directory], check=True)
            subprocess.run(['git', '-C', directory, '-c', 'user.name=Test', '-c', 'user.email=test@example.com',
                            'commit', '-q', '--allow-empty', '-m', 'init'], check=True)
            (root / 'private.txt').write_text('unrelated')
            with self.assertRaisesRegex(ValueError, 'Unrelated'):
                files.stage(root, '2026-12-08')
            self.assertEqual(files.git(root, 'diff', '--cached', '--name-only'), b'')
