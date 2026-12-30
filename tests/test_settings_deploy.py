"""Settings files: they compile, and the copies installed for the session match the repository."""
import os
from pathlib import Path
import py_compile
import tempfile
import unittest

REPO = Path(__file__).resolve().parent.parent
FILES = ('settings.py', 'gallery.py', 'lang.py', 'lang_fr.py', 'lang_ar.py')
SOURCE = REPO / 'lib' / 'widgets'
ROOT = Path(os.environ.get('AWM_ROOT') or Path.home() / '.local' / 'share' / 'asciiwm')
INSTALLED = ROOT / 'widgets'


class SettingsDeployment(unittest.TestCase):
    def test_settings_files_compile(self):
        with tempfile.TemporaryDirectory() as tmp:
            for name in FILES:
                with self.subTest(name=name):
                    py_compile.compile(str(SOURCE / name), cfile=str(Path(tmp) / (name + 'c')), doraise=True)

    @unittest.skipUnless(INSTALLED.is_dir(), f'no installed copy in {INSTALLED}')
    def test_installed_copies_match_the_repository(self):
        for name in FILES:
            with self.subTest(name=name):
                copy = INSTALLED / name
                self.assertTrue(copy.is_file(), f'{copy} is missing')
                self.assertEqual(copy.read_bytes(), (SOURCE / name).read_bytes(),
                                 f'{copy} differs from {SOURCE / name}')


if __name__ == '__main__':
    unittest.main()
