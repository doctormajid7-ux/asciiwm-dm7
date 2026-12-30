#!/usr/bin/python3
"""Unit tests for the widget catalog and API 1 manifests (no GTK, no display)."""
import json
import os
import pathlib
import sys
import tempfile
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'lib'))

import awmlib as dl  # noqa: E402
import widget_catalog as wc  # noqa: E402


def manifest(**overrides):
    data = {
        'api': 1,
        'id': 'my-widget',
        'name': 'My widget',
        'icon': 'widgets',
        'kind': 'text',
        'sizes': ['small', 'medium'],
        'entry': 'run',
    }
    data.update(overrides)
    return data


def write_user(folder, data, entry_name='run', body=b'#!/bin/sh\necho hi\n'):
    folder.mkdir(parents=True, exist_ok=True)
    raw = json.dumps(data).encode('utf-8')
    (folder / 'widget.json').write_bytes(raw)
    (folder / entry_name).write_bytes(body)
    return raw, body


class BuiltinCatalog(unittest.TestCase):
    def test_every_current_widget_has_a_generated_manifest(self):
        manifests = wc.builtin_manifests()
        self.assertEqual(list(manifests), list(dl.WIDGET_NAMES))
        for name, item in manifests.items():
            with self.subTest(widget=name):
                self.assertEqual(item['api'], 1)
                self.assertEqual(item['id'], name)
                self.assertEqual(item['kind'], 'card')
                self.assertEqual(item['entry'], dl.WIDGET_SCRIPTS[name])
                self.assertEqual(item['settings'], [])
                self.assertEqual(set(item['sizes']), {'small', 'medium', 'large'})
                self.assertEqual(item['sizes']['small']['width'], 208)
                self.assertEqual(item['sizes']['medium']['width'], 432)
                self.assertEqual(item['sizes']['large']['width'], 432)
                height = dl.WIDGET_SIZES[name][1]
                for size in item['sizes'].values():
                    self.assertEqual(size['height'], height)
                self.assertEqual(wc.validate_manifest(item, origin='builtin'), item)

    def test_titles_become_name_and_description(self):
        manifests = wc.builtin_manifests()
        self.assertEqual(manifests['cat']['name'], 'Cat')
        self.assertEqual(manifests['cat']['description'], 'Ink, the goo cat from goo-shell')
        self.assertEqual(manifests['clock']['name'], 'Clock and date')
        self.assertEqual(manifests['clock']['description'], 'canvas card')
        self.assertNotIn('description', manifests['todo'])
        self.assertEqual(manifests['weather']['name'], 'Weather')
        self.assertTrue(all(name in wc.BUILTIN_ICONS for name in dl.WIDGET_NAMES))

    def test_manifest_generation_is_deterministic_and_fresh(self):
        first = wc.builtin_manifest('clock')
        first['name'] = 'changed'
        second = wc.builtin_manifest('clock')
        self.assertEqual(second['name'], 'Clock and date')
        self.assertEqual(wc.canonical_manifest_bytes(second),
                         wc.canonical_manifest_bytes(wc.builtin_manifest('clock')))
        with self.assertRaises(wc.CatalogError):
            wc.builtin_manifest('not-a-widget')

    def test_scan_builtins_finds_script_and_fingerprint(self):
        with tempfile.TemporaryDirectory() as tmp:
            entries = wc.scan_widgets(user_dir=pathlib.Path(tmp))
        built = [e for e in entries if e['origin'] == 'builtin']
        self.assertEqual([e['id'] for e in built], list(dl.WIDGET_NAMES))
        for item in built:
            with self.subTest(widget=item['id']):
                self.assertIsNone(item['error'])
                self.assertEqual(item['folder'], wc.builtin_widgets_dir())
                self.assertEqual(item['size'], dl.WIDGET_SIZES[item['id']])
                self.assertTrue(item['entry_path'].is_file())
                self.assertTrue(item['entry_path'].is_relative_to(wc.builtin_widgets_dir()))
                expected = wc.manifest_fingerprint(
                    wc.canonical_manifest_bytes(item['manifest']),
                    item['entry_path'].read_bytes())
                self.assertEqual(item['fingerprint'], expected)
                self.assertEqual(len(item['fingerprint']), 64)

    def test_missing_builtin_script_is_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = pathlib.Path(tmp)
            (folder / 'clock.py').write_text('# clock\n')
            entries = wc.builtin_entries(builtin_dir=folder)
        by_id = {e['id']: e for e in entries}
        self.assertIsNone(by_id['clock']['error'])
        self.assertIn('missing', by_id['sessions']['error'])
        self.assertIsNone(by_id['sessions']['manifest'])
        self.assertIsNone(by_id['sessions']['fingerprint'])


class UserCatalog(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = pathlib.Path(self._tmp.name)
        self.user = self.tmp / 'widgets'

    def tearDown(self):
        self._tmp.cleanup()

    def test_valid_text_widget_is_loaded_and_fingerprinted(self):
        folder = self.user / 'hello-world'
        data = manifest(id='hello-world', sizes=['small', 'large'], description='  Says hello  ',
                        settings=[
                            {'key': 'loud', 'label': 'Loud', 'type': 'bool', 'default': True},
                            {'key': 'greeting', 'label': 'Greeting', 'type': 'text'},
                        ])
        raw, body = write_user(folder, data)
        item = wc.load_user_widget(folder)
        self.assertIsNone(item['error'])
        self.assertEqual(item['manifest']['id'], 'hello-world')
        self.assertEqual(item['manifest']['description'], 'Says hello')
        self.assertEqual(item['manifest']['sizes'], {
            'small': {'width': 208, 'height': None},
            'large': {'width': 432, 'height': None},
        })
        self.assertEqual(item['manifest']['settings'], [
            {'key': 'loud', 'label': 'Loud', 'type': 'bool', 'default': True},
            {'key': 'greeting', 'label': 'Greeting', 'type': 'text', 'default': ''},
        ])
        self.assertEqual(item['entry_path'], folder / 'run')
        self.assertEqual(item['fingerprint'], wc.manifest_fingerprint(raw, body))
        self.assertEqual(item['origin'], 'user')
        self.assertIsNone(item['size'])

        entries = wc.scan_widgets(user_dir=self.user)
        found = [e for e in entries if e['origin'] == 'user']
        self.assertEqual([e['id'] for e in found], ['hello-world'])
        self.assertEqual(found[0]['fingerprint'], item['fingerprint'])
        self.assertEqual(len([e for e in entries if e['origin'] == 'builtin']), len(dl.WIDGET_NAMES))

    def test_valid_card_widget_with_declared_heights(self):
        folder = self.user / 'card-widget'
        data = manifest(id='card-widget', kind='card', entry='widget.py',
                        sizes={'medium': {'height': 220}, 'small': {'width': 208, 'height': 140}},
                        settings=[{'key': 'title', 'type': 'text', 'default': 'Hi'}])
        write_user(folder, data, entry_name='widget.py', body=b'print("card")\n')
        item = wc.load_user_widget(folder)
        self.assertIsNone(item['error'])
        self.assertEqual(item['manifest']['sizes'], {
            'small': {'width': 208, 'height': 140},
            'medium': {'width': 432, 'height': 220},
        })
        self.assertEqual(item['manifest']['entry'], 'widget.py')
        self.assertEqual(item['manifest']['settings'][0]['label'], 'title')

    def test_settings_defaults_and_six_limit(self):
        folder = self.user / 'many-settings'
        settings = [{'key': f'k{i}', 'type': 'bool' if i % 2 else 'text'} for i in range(6)]
        settings[0]['default'] = 'text'
        settings[1]['default'] = True
        data = manifest(id='many-settings', settings=settings)
        write_user(folder, data)
        item = wc.load_user_widget(folder)
        self.assertIsNone(item['error'])
        got = item['manifest']['settings']
        self.assertEqual(len(got), 6)
        self.assertEqual(got[0]['default'], 'text')
        self.assertEqual(got[1]['default'], True)
        self.assertEqual(got[2]['default'], '')
        self.assertEqual(got[3]['default'], False)
        self.assertEqual(got[4]['label'], 'k4')

    def test_fingerprint_changes_with_manifest_or_entry(self):
        folder = self.user / 'fp-widget'
        data = manifest(id='fp-widget')
        raw, body = write_user(folder, data)
        first = wc.load_user_widget(folder)['fingerprint']
        self.assertEqual(len(first), 64)
        (folder / 'widget.json').write_bytes(raw + b'\n')
        second = wc.load_user_widget(folder)['fingerprint']
        self.assertNotEqual(first, second)
        (folder / 'widget.json').write_bytes(raw)
        (folder / 'run').write_bytes(body + b'# changed\n')
        third = wc.load_user_widget(folder)['fingerprint']
        self.assertNotEqual(first, third)
        self.assertNotEqual(wc.manifest_fingerprint(b'a', b'b'), wc.manifest_fingerprint(b'a', b'bc'))
        self.assertNotEqual(wc.manifest_fingerprint(b'ab', b''), wc.manifest_fingerprint(b'a', b'b'))

    def test_scan_ignores_flat_files_and_folders_without_manifest(self):
        write_user(self.user / 'real-one', manifest(id='real-one'))
        (self.user / 'clock.py').write_text('# installed built-in style file\n')
        (self.user / '__pycache__').mkdir(parents=True)
        (self.user / '__pycache__' / 'x.pyc').write_bytes(b'0')
        no_manifest = self.user / 'draft'
        no_manifest.mkdir()
        (no_manifest / 'README').write_text('draft\n')
        hidden = self.user / '.hidden'
        write_user(hidden, manifest(id='hidden'))
        entries = wc.scan_widgets(user_dir=self.user)
        user_ids = [e['id'] for e in entries if e['origin'] == 'user']
        self.assertEqual(user_ids, ['real-one'])
        self.assertEqual(len([e for e in entries if e['origin'] == 'builtin']), len(dl.WIDGET_NAMES))

    def test_invalid_user_widgets_are_listed_with_errors(self):
        bad_json = self.user / 'bad-json'
        bad_json.mkdir(parents=True)
        (bad_json / 'widget.json').write_text('{not json')
        write_user(self.user / 'bad-kind', manifest(id='bad-kind', kind='js'))
        write_user(self.user / 'good-one', manifest(id='good-one'))
        entries = wc.scan_widgets(user_dir=self.user)
        users = {e['id']: e for e in entries if e['origin'] == 'user'}
        self.assertIn('JSON', users['bad-json']['error'])
        self.assertIsNone(users['bad-json']['manifest'])
        self.assertIsNone(users['bad-json']['fingerprint'])
        self.assertIn('kind', users['bad-kind']['error'])
        self.assertIsNone(users['good-one']['error'])
        self.assertIsNotNone(users['good-one']['manifest'])

    def test_id_must_match_folder_name(self):
        folder = self.user / 'folder-name'
        write_user(folder, manifest(id='other-name'))
        item = wc.load_user_widget(folder)
        self.assertIn('folder name', item['error'])
        self.assertIsNone(item['manifest'])

    def test_manifest_16kib_boundary(self):
        folder = self.user / 'big-manifest'
        data = manifest(id='big-manifest')
        raw = json.dumps(data).encode('utf-8')
        padded = raw + b' ' * (wc.MANIFEST_MAX - len(raw))
        self.assertEqual(len(padded), wc.MANIFEST_MAX)
        write_user(folder, data, body=b'#!/bin/sh\n')
        (folder / 'widget.json').write_bytes(padded)
        self.assertIsNone(wc.load_user_widget(folder)['error'])
        (folder / 'widget.json').write_bytes(padded + b' ')
        item = wc.load_user_widget(folder)
        self.assertIn('16 KiB', item['error'])
        self.assertIsNone(item['manifest'])
        self.assertIsNone(item['fingerprint'])

    def test_entry_256kib_boundary(self):
        folder = self.user / 'big-entry'
        data = manifest(id='big-entry')
        write_user(folder, data, body=b'x' * wc.ENTRY_MAX)
        self.assertIsNone(wc.load_user_widget(folder)['error'])
        (folder / 'run').write_bytes(b'x' * (wc.ENTRY_MAX + 1))
        item = wc.load_user_widget(folder)
        self.assertIn('256 KiB', item['error'])
        self.assertIsNone(item['fingerprint'])

    def test_missing_entry_and_entry_outside_folder(self):
        folder = self.user / 'no-entry'
        folder.mkdir(parents=True)
        (folder / 'widget.json').write_text(json.dumps(manifest(id='no-entry')))
        item = wc.load_user_widget(folder)
        self.assertIn('missing', item['error'])
        self.assertIsNone(item['manifest'])

        folder2 = self.user / 'escape-entry'
        write_user(folder2, manifest(id='escape-entry'))
        outside = self.tmp / 'outside.sh'
        outside.write_text('#!/bin/sh\necho outside\n')
        (folder2 / 'run').unlink()
        try:
            os.symlink(outside, folder2 / 'run')
        except OSError:
            self.skipTest('symlinks unavailable')
        item = wc.load_user_widget(folder2)
        self.assertIn('outside', item['error'])
        self.assertIsNone(item['fingerprint'])

    def test_manifest_symlink_outside_folder_is_refused(self):
        outside = self.tmp / 'outside.json'
        outside.write_text(json.dumps(manifest(id='linked')))
        folder = self.user / 'linked'
        folder.mkdir(parents=True)
        (folder / 'run').write_text('#!/bin/sh\n')
        try:
            os.symlink(outside, folder / 'widget.json')
        except OSError:
            self.skipTest('symlinks unavailable')
        item = wc.load_user_widget(folder)
        self.assertIn('outside', item['error'])
        self.assertEqual([e['id'] for e in wc.scan_widgets(user_dir=self.user)
                          if e['origin'] == 'user'], ['linked'])
        self.assertIn('outside', wc.scan_widgets(user_dir=self.user)[-1]['error'])

    def test_duplicate_of_builtin_keeps_builtin_and_flags_user_copy(self):
        folder = self.user / 'clock'
        write_user(folder, manifest(id='clock', kind='text', entry='run'))
        entries = wc.scan_widgets(user_dir=self.user)
        clocks = [e for e in entries if e['id'] == 'clock']
        self.assertEqual(len(clocks), 2)
        builtin = next(e for e in clocks if e['origin'] == 'builtin')
        user = next(e for e in clocks if e['origin'] == 'user')
        self.assertIsNone(builtin['error'])
        self.assertIn('already used', user['error'])
        self.assertIsNone(user['fingerprint'])

    def test_default_user_folder_comes_from_root(self):
        write_user(self.tmp / 'widgets' / 'root-widget', manifest(id='root-widget'))
        with mock.patch.object(dl, 'root', return_value=self.tmp):
            self.assertEqual(wc.user_widgets_dir(), self.tmp / 'widgets')
            entries = wc.scan_widgets()
        user_ids = [e['id'] for e in entries if e['origin'] == 'user']
        self.assertEqual(user_ids, ['root-widget'])


class ManifestValidation(unittest.TestCase):
    def test_minimal_manifest_and_defaults(self):
        data = manifest()
        before = json.dumps(data, sort_keys=True)
        got = wc.validate_manifest(data)
        self.assertEqual(json.dumps(data, sort_keys=True), before)
        self.assertEqual(set(got), {'api', 'id', 'name', 'icon', 'kind', 'sizes', 'entry', 'settings'})
        self.assertEqual(got['settings'], [])
        self.assertEqual(got['sizes'], {
            'small': {'width': 208, 'height': None},
            'medium': {'width': 432, 'height': None},
        })

    def test_icon_validation_without_gtk(self):
        old = wc._ICON_CACHE
        wc._ICON_CACHE = None
        try:
            with mock.patch.dict(sys.modules, {'dotmatrix': None}):
                symbols = wc.icon_symbols()
            self.assertIn('widgets', symbols)
            self.assertNotIn('nosuchiconxyz', symbols)
            self.assertEqual(wc.validate_manifest(manifest(icon='widgets'))['icon'], 'widgets')
            with self.assertRaises(wc.CatalogError):
                wc.validate_manifest(manifest(icon='nosuchiconxyz'))
        finally:
            wc._ICON_CACHE = old

    def test_aliases_and_optional_sizes(self):
        got = wc.validate_manifest(manifest(icon='power', sizes=['large'],
                                            description='   ', settings=None))
        self.assertEqual(got['icon'], 'power')
        self.assertNotIn('description', got)
        self.assertEqual(got['sizes'], {'large': {'width': 432, 'height': None}})
        self.assertEqual(got['settings'], [])
        self.assertEqual(wc.validate_manifest(manifest(sizes={'small': None}))['sizes'],
                         {'small': {'width': 208, 'height': None}})
        with self.assertRaises(wc.CatalogError):
            wc.validate_manifest(manifest(entry='clock.py'))
        self.assertEqual(wc.validate_manifest(manifest(entry='clock.py'), origin='builtin')['entry'],
                         'clock.py')

    def test_invalid_manifests(self):
        long_settings = [{'key': f'k{i}', 'type': 'bool'} for i in range(7)]
        cases = [
            ({'api': 2}, 'api must be 1'),
            ({'api': True}, 'api must be 1'),
            ({'id': 'Bad'}, 'id must use'),
            ({'id': '-bad'}, 'id must use'),
            ({'id': 'a_b'}, 'id must use'),
            ({'id': 'a' * 65}, 'id must use'),
            ({'name': ''}, 'name must not be empty'),
            ({'name': '   '}, 'name must not be empty'),
            ({'name': 'x' * 81}, 'name is longer'),
            ({'name': 'a\nb'}, 'name must not contain control'),
            ({'description': 'x' * 241}, 'description is longer'),
            ({'icon': 'nosuchiconxyz'}, 'unknown icon symbol'),
            ({'icon': 'no-such-icon'}, 'icon must be'),
            ({'icon': 'Bad Icon'}, 'icon must be'),
            ({'kind': 'js'}, "kind must be 'card' or 'text'"),
            ({'sizes': []}, 'sizes must not be empty'),
            ({'sizes': ['small', 'small']}, 'duplicate size'),
            ({'sizes': ['huge']}, 'unknown size'),
            ({'sizes': {'huge': 100}}, 'unknown size'),
            ({'sizes': {'small': 0}}, 'height must be'),
            ({'sizes': {'small': -2}}, 'height must be'),
            ({'sizes': {'small': True}}, 'height must be'),
            ({'sizes': {'small': {'height': 'tall'}}}, 'height must be'),
            ({'sizes': {'small': {'width': 100}}}, 'width must be 208'),
            ({'sizes': {'small': {'depth': 5}}}, 'unknown field'),
            ({'sizes': 'small'}, 'sizes must be a list'),
            ({'sizes': {}}, 'sizes must not be empty'),
            ({'entry': '../run'}, 'entry must be a simple file name'),
            ({'entry': '/bin/sh'}, 'entry must be a simple file name'),
            ({'entry': 'other.py'}, 'entry for a text widget must be run'),
            ({'kind': 'card', 'entry': 'run'}, 'entry for a card widget must be widget.py'),
            ({'settings': long_settings}, 'at most 6 entries'),
            ({'settings': [{'key': 'x', 'type': 'number'}]}, "type must be 'bool' or 'text'"),
            ({'settings': [{'key': 'x', 'type': 'bool', 'default': 'yes'}]},
             'default must be true or false'),
            ({'settings': [{'key': 'x', 'type': 'text', 'default': True}]},
             'default must be a string'),
            ({'settings': [{'key': 'x', 'type': 'text', 'default': 'x' * 201}]},
             'default is longer'),
            ({'settings': [{'key': 'Bad', 'type': 'bool'}]}, 'key must use'),
            ({'settings': [{'key': 'x', 'type': 'bool'}, {'key': 'x', 'type': 'text'}]},
             'duplicate key'),
            ({'settings': [{'key': 'x', 'type': 'bool', 'extra': 1}]}, 'unknown field'),
            ({'settings': {}}, 'settings must be a list'),
            ({'extra': 1}, 'unknown manifest field'),
        ]
        for overrides, fragment in cases:
            with self.subTest(overrides=overrides), self.assertRaises(wc.CatalogError) as caught:
                wc.validate_manifest(manifest(**overrides))
            self.assertIn(fragment, str(caught.exception))

    def test_not_an_object_and_folder_mismatch(self):
        for bad in ([], 'text', 3, None):
            with self.assertRaises(wc.CatalogError):
                wc.validate_manifest(bad)
        with self.assertRaises(wc.CatalogError) as caught:
            wc.validate_manifest(manifest(id='one'), folder_name='two')
        self.assertIn('folder name', str(caught.exception))
        self.assertEqual(wc.validate_manifest(manifest(id='one'), folder_name='one')['id'], 'one')

    def test_builtin_entry_rule(self):
        with self.assertRaises(wc.CatalogError) as caught:
            wc.validate_manifest(manifest(kind='card', entry='run'), origin='builtin')
        self.assertIn('.py', str(caught.exception))
        with self.assertRaises(wc.CatalogError) as caught:
            wc.validate_manifest(manifest(kind='card', entry='widget.py'), origin='weird')
        self.assertIn('origin', str(caught.exception))


if __name__ == '__main__':
    unittest.main()
