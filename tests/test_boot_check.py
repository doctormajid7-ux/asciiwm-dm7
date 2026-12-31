#!/usr/bin/python3
"""The check that runs before the desktop starts: config valid, autostart complete."""
import os
from pathlib import Path
import sys
import tempfile
import tomllib
import unittest

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / 'lib'))
import boot_check  # noqa: E402


class BootCheck(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()
        self.config = self.root / 'config.toml'
        for name in ('launch', 'awm', 'eye-start'):
            path = self.root / name
            path.write_text('#!/bin/sh\nexit 0\n')
            path.chmod(0o755)
        binary = self.root / 'asciiwm'
        binary.write_text('#!/usr/bin/python3\nimport sys, tomllib\n'
                          'path = sys.argv[sys.argv.index("--config") + 1]\n'
                          'tomllib.load(open(path, "rb"))\n')
        binary.chmod(0o755)
        self.defaults = [
            f'{self.root}/launch --welcome',
            f'{self.root}/launch --dock',
            f'{self.root}/launch --bar',
            f'{self.root}/awm sign --restore',
            f'{self.root}/eye-start',
            f'{self.root}/awm helpers',
        ]

    def write_default(self, text=None):
        (self.root / 'config.default.toml').write_text(
            text if text is not None else self.default_config())

    def default_config(self):
        lines = boot_check._block(self.defaults)
        return f'# default\n{lines}\n\n[decorations]\nbg_color = "#111111"\n'

    def test_empty_autostart_gets_the_default_entries(self):
        original = ('# my config\nautostart = []\nwindow_placement = "center"\n\n'
                    '[decorations]\nbg_color = "#123456"\n')
        self.config.write_text(original)
        self.assertTrue(boot_check.check(self.root))
        data = tomllib.loads(self.config.read_text())
        self.assertEqual(data['autostart'], self.defaults)
        self.assertEqual(data['window_placement'], 'center')
        self.assertEqual(data['decorations']['bg_color'], '#123456')
        self.assertEqual((self.root / 'config.toml.broken').read_text(), original)

    def test_a_complete_config_is_left_alone(self):
        text = self.default_config()
        self.config.write_text(text)
        self.assertTrue(boot_check.check(self.root))
        self.assertEqual(self.config.read_text(), text)
        self.assertFalse((self.root / 'config.toml.broken').exists())

    def test_missing_builtins_are_added_and_custom_commands_kept(self):
        custom = f'{self.root}/launch --bar'
        self.config.write_text(
            f'autostart = ["waybar", "{custom}"]\n\n[decorations]\nbg_color = "#123456"\n')
        self.assertTrue(boot_check.check(self.root))
        entries = tomllib.loads(self.config.read_text())['autostart']
        self.assertEqual(entries[0], 'waybar')
        self.assertEqual(entries.count(custom), 1)
        self.assertEqual(set(entries[1:]), set(self.defaults))

    def test_a_broken_builtin_path_is_replaced(self):
        self.config.write_text(
            'autostart = ["/old/root/launch --bar", "/old/root/eye-start"]\n\n[zoom]\nmin = 0.03\n')
        self.assertTrue(boot_check.check(self.root))
        entries = tomllib.loads(self.config.read_text())['autostart']
        self.assertEqual(entries, self.defaults)
        self.assertNotIn('/old/root', self.config.read_text())

    def test_a_missing_autostart_key_is_added(self):
        self.config.write_text('[decorations]\nbg_color = "#123456"\n')
        self.assertTrue(boot_check.check(self.root))
        data = tomllib.loads(self.config.read_text())
        self.assertEqual(data['autostart'], self.defaults)
        self.assertEqual(data['decorations']['bg_color'], '#123456')

    def test_an_invalid_config_uses_the_default_config(self):
        original = 'this is not toml [\n'
        self.config.write_text(original)
        self.write_default()
        self.assertTrue(boot_check.check(self.root))
        self.assertEqual(self.config.read_text(), self.default_config())
        self.assertEqual((self.root / 'config.toml.broken').read_text(), original)

    def test_a_missing_config_uses_the_default_config(self):
        self.write_default()
        self.assertTrue(boot_check.check(self.root))
        self.assertEqual(self.config.read_text(), self.default_config())

    def test_no_working_config_is_reported(self):
        self.config.write_text('broken [\n')
        (self.root / 'config.default.toml').write_text('also broken [\n')
        self.assertFalse(boot_check.check(self.root))


if __name__ == '__main__':
    unittest.main(verbosity=2)
