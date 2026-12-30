#!/usr/bin/python3
"""Unit tests for the widget gallery model and its entry points (no GTK)."""
import json
import pathlib
import sys
import tempfile
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'lib'))

import awmlib as dl  # noqa: E402
import widget_catalog as wc  # noqa: E402
import widget_gallery as wg  # noqa: E402
import widget_tools as wt  # noqa: E402


def manifest(**overrides):
    data = {
        'api': 1,
        'id': 'my-widget',
        'name': 'My widget',
        'description': 'A small card',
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


class ModelTests(unittest.TestCase):
    def test_items_show_origin_badge_and_sizes(self):
        entries = [
            {'id': 'clock', 'origin': 'builtin', 'error': None,
             'manifest': wc.builtin_manifest('clock')},
            {'id': 'mine', 'origin': 'user', 'error': None,
             'manifest': wc.validate_manifest(manifest(id='mine'), origin='user', folder_name='mine')},
        ]
        gallery = wg.Gallery(entries)
        self.assertEqual([i['origin'] for i in gallery.items], ['builtin', 'user'])
        self.assertEqual([i['badge'] for i in gallery.items], ['built-in', 'user'])
        self.assertEqual(gallery.items[0]['sizes'], ('small', 'medium', 'large'))
        self.assertEqual(gallery.items[1]['sizes'], ('small', 'medium'))
        self.assertEqual(gallery.items[1]['name'], 'My widget')
        self.assertEqual(gallery.items[1]['description'], 'A small card')
        self.assertEqual(gallery.items[0]['copies_text'], '0 copies')

    def test_copies_come_from_layers_windows_and_pins(self):
        st = {'layers': ['awm-map', 'awm-gallery'],
              'windows': [{'app_id': 'awm-clock'}, {'app_id': 'awm-clock'},
                          {'app_id': 'awm-notes'}],
              'pinned': [{'app_id': 'awm-pin'}, {'app_id': 'asciiwm.hud'}]}
        self.assertEqual(wg.copies_for('map', st), 1)
        self.assertEqual(wg.copies_for('clock', st), 2)
        self.assertEqual(wg.copies_for('notes', st), 1)
        self.assertEqual(wg.copies_for('pin', st), 1)
        self.assertEqual(wg.copies_for('cat', st), 0)
        self.assertEqual(wg.copies_for('clock', None), 0)
        self.assertEqual(wg.copies_text(0), '0 copies')
        self.assertEqual(wg.copies_text(1), '1 copy')
        self.assertEqual(wg.copies_text(3), '3 copies')

    def test_navigation_wraps_and_remembers_size_per_widget(self):
        entries = [
            {'id': 'one', 'origin': 'user', 'error': None,
             'manifest': wc.validate_manifest(manifest(id='one'), origin='user', folder_name='one')},
            {'id': 'two', 'origin': 'user', 'error': None,
             'manifest': wc.validate_manifest(manifest(id='two', sizes=['large']), origin='user', folder_name='two')},
        ]
        gallery = wg.Gallery(entries)
        self.assertEqual(gallery.current()['id'], 'one')
        self.assertEqual(gallery.size_of(), 'medium')
        self.assertEqual(gallery.move(1)['id'], 'two')
        self.assertEqual(gallery.size_of(), 'large')
        self.assertFalse(gallery.set_size('small'))
        self.assertTrue(gallery.set_size('large'))
        self.assertEqual(gallery.move(1)['id'], 'one')
        self.assertEqual(gallery.size_of(), 'medium')
        self.assertTrue(gallery.set_size('small'))
        self.assertEqual(gallery.move(-1)['id'], 'two')
        self.assertEqual(gallery.size_of(), 'large')
        self.assertEqual(gallery.move(1)['id'], 'one')
        self.assertEqual(gallery.size_of(), 'small')
        self.assertEqual(gallery.select(99)['id'], 'two')
        self.assertEqual(gallery.current()['id'], 'two')
        self.assertTrue(gallery.select_id('two'))
        self.assertFalse(gallery.select_id('nope'))
        self.assertEqual([c[0] for c in gallery.size_choices()], ['small', 'medium', 'large'])
        self.assertEqual([c[2] for c in gallery.size_choices()], [False, False, True])

    def test_invalid_widget_is_listed_and_has_no_preview(self):
        entries = [{'id': 'broken', 'origin': 'user', 'manifest': None,
                    'error': 'widget.json is missing'}]
        gallery = wg.Gallery(entries)
        item = gallery.current()
        self.assertFalse(item['valid'])
        self.assertEqual(item['name'], 'broken')
        self.assertEqual(item['icon'], 'widgets')
        self.assertEqual(item['sizes'], ())
        self.assertIsNone(gallery.size_of())
        self.assertFalse(gallery.set_size('small'))
        layout = gallery.preview(500, 300)
        self.assertIn('widget.json', layout['error'])
        self.assertEqual(layout['scale'], 0)
        self.assertEqual(wg.dimensions_text(layout), 'No preview')

    def test_auto_height_and_fit_preview(self):
        data = wc.validate_manifest(manifest(sizes=['small', 'medium', 'large']),
                                    origin='user', folder_name='my-widget')
        self.assertEqual(wg.intrinsic_size(data, 'small'), (208, 116))
        self.assertEqual(wg.intrinsic_size(data, 'medium'), (432, 242))
        self.assertIsNone(wg.intrinsic_size(data, 'huge'))
        self.assertIsNone(wg.intrinsic_size(None, 'small'))

        small = wg.preview_layout(data, 'small', 600, 400)
        self.assertEqual((small['intrinsic_w'], small['intrinsic_h']), (208, 116))
        self.assertEqual(small['scale'], 1.0)
        self.assertEqual((small['shown_w'], small['shown_h']), (208, 116))
        self.assertAlmostEqual(small['x'], (600 - 208) / 2)
        self.assertAlmostEqual(small['y'], (400 - 116) / 2)

        bounded = wc.validate_manifest(
            manifest(sizes={'medium': {'height': 700}}), origin='user', folder_name='my-widget')
        layout = wg.preview_layout(bounded, 'medium', 500, 300, pad=12)
        self.assertLess(layout['scale'], 1.0)
        self.assertLessEqual(layout['shown_w'], 500 - 24)
        self.assertLessEqual(layout['shown_h'], 300 - 24)
        self.assertGreaterEqual(layout['x'], 0)
        self.assertGreaterEqual(layout['y'], 0)
        self.assertLessEqual(layout['x'] + layout['shown_w'], 500)
        self.assertLessEqual(layout['y'] + layout['shown_h'], 300)
        self.assertAlmostEqual(layout['x'], (500 - layout['shown_w']) / 2)
        self.assertEqual(layout['error'], None)
        self.assertIn('%', wg.dimensions_text(layout))
        self.assertIn('432 × 700', wg.dimensions_text(layout))

    def test_preview_frame_stays_inside_drawing_area(self):
        frame = wg.preview_frame(600, 400)
        self.assertEqual(frame['x'], 14)
        self.assertEqual(frame['y'], 14)
        self.assertLessEqual(frame['x'] + frame['width'], 600)
        self.assertLessEqual(frame['y'] + frame['height'] + 30, 400)
        self.assertGreater(frame['caption_y'], frame['y'] + frame['height'])
        tiny = wg.preview_frame(20, 20)
        self.assertLessEqual(tiny['x'] + tiny['width'], 20)
        self.assertLessEqual(tiny['y'] + tiny['height'], 20)

    def test_scan_includes_user_widgets_beside_builtins(self):
        with tempfile.TemporaryDirectory() as tmp:
            user = pathlib.Path(tmp)
            write_user(user / 'mine', manifest())
            write_user(user / 'bad', manifest(id='bad', kind='card', entry='run'))
            gallery = wg.scan_gallery(
                st={'windows': [{'app_id': 'awm-clock'}]},
                user_dir=user, builtin_dir=wc.builtin_widgets_dir())
        built = [item for item in gallery.items if item['origin'] == 'builtin']
        users = [item for item in gallery.items if item['origin'] == 'user']
        self.assertEqual(len(built), len(dl.WIDGET_NAMES))
        self.assertEqual(sorted(item['id'] for item in users), ['bad', 'mine'])
        self.assertEqual(next(i for i in gallery.items if i['id'] == 'clock')['copies'], 1)
        bad = next(item for item in users if item['id'] == 'bad')
        self.assertFalse(bad['valid'])
        self.assertIn('entry for a card widget', bad['error'])
        self.assertIn('built-in', wg.summary_text(gallery.items))
        self.assertIn('2 user', wg.summary_text(gallery.items))

    def test_sizes_missing_gives_error_layout(self):
        entries = [{'id': 'clock', 'origin': 'builtin', 'error': None,
                    'manifest': wc.builtin_manifest('clock')}]
        gallery = wg.Gallery(entries)
        layout = wg.preview_layout({'sizes': {'small': {'height': 100}}}, 'medium', 400, 300)
        self.assertEqual(layout['error'], 'No preview available')
        self.assertEqual(wg.dimensions_text(layout), 'No preview')
        self.assertEqual(gallery.preview(400, 300)['intrinsic_w'], 432)

    def test_picker_and_layer_entry_points(self):
        import widget_tools as wt
        self.assertIn('gallery', wt.LAYERS)
        self.assertIn('gallery', wt.ALL_NAMES)
        self.assertEqual(wt.widget_script('gallery'), 'gallery.py')
        self.assertIn('gallery', wt.HELP)
        state = {'pinned': [{'app_id': 'asciiwm.hud'}, {'app_id': 'awm-pin'}],
                 'layers': ['awm-map', 'asciiwm-dock'],
                 'windows': [{'app_id': 'awm-notes'}]}
        names, rows = wt.picker_rows(state)
        self.assertIn('gallery', names)
        self.assertEqual(set(names[:5]), {'hud', 'dock', 'map', 'pin', 'notes'})
        row = rows[names.index('gallery')]
        self.assertEqual(row['mark'], '[ ]')
        self.assertTrue(row['name'].startswith('Widget gallery'))
        self.assertFalse(wt.is_open('gallery', state))
        state['layers'] = [*state['layers'], 'awm-gallery']
        self.assertTrue(wt.is_open('gallery', state))
        _, rows = wt.picker_rows(state)
        self.assertEqual(rows[names.index('gallery')]['mark'], '[x]')
        with mock.patch.object(wt, 'layer_cmd', return_value=0) as layer:
            self.assertEqual(wt.toggle_widget('gallery'), 0)
            layer.assert_called_once_with('gallery', ['toggle'])


if __name__ == '__main__':
    unittest.main()


class StoreTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = pathlib.Path(self._tmp.name)
        self.patcher = mock.patch.object(dl, 'awm_state', lambda: self.tmp)
        self.patcher.start()

    def tearDown(self):
        self.patcher.stop()
        self._tmp.cleanup()

    def test_missing_store_and_round_trip(self):
        self.assertEqual(wg.load_store(), wg.default_store())
        store = wg.default_store()
        copy = wg.add_copy(store, 'clock', 'small')
        self.assertEqual(copy['id'], 'awm-clock-1')
        self.assertEqual(copy['size'], 'small')
        self.assertEqual(copy['settings'], {})
        wg.save_store(store)
        got = wg.load_store()
        self.assertEqual(len(got['copies']), 1)
        self.assertEqual(got['copies'][0]['id'], 'awm-clock-1')
        self.assertEqual(got['order'], ['awm-clock-1'])
        self.assertFalse(got['moving'])

    def test_copy_ids_are_stable_and_never_reused(self):
        store = wg.default_store()
        self.assertEqual(wg.add_copy(store, 'clock')['id'], 'awm-clock-1')
        self.assertEqual(wg.add_copy(store, 'clock')['id'], 'awm-clock-2')
        self.assertEqual(wg.add_copy(store, 'notes')['id'], 'awm-notes-1')
        wg.remove_copy(store, 'awm-clock-1')
        self.assertEqual(wg.add_copy(store, 'clock')['id'], 'awm-clock-3')
        self.assertEqual([c['id'] for c in wg.copies_of_type(store, 'clock')],
                         ['awm-clock-2', 'awm-clock-3'])
        self.assertEqual(wg.add_copy(store, 'clock')['id'], 'awm-clock-4')

    def test_legacy_window_id_gets_next_number(self):
        store = wg.default_store()
        store['copies'].append({'id': 'awm-clock', 'type': 'clock', 'size': 'medium',
                                'position': None, 'settings': {}})
        store['order'].append('awm-clock')
        self.assertEqual(wg.next_copy_id('clock', store['copies']), 'awm-clock-2')

    def test_sanitize_store_drops_bad_records_and_repairs_order(self):
        raw = {
            'version': 99,
            'moving': True,
            'order': ['awm-clock-1', 'ghost', 3, 'awm-clock-1'],
            'copies': [
                {'id': 'awm-clock-1', 'type': 'clock', 'size': 'huge',
                 'position': [10, 'x'], 'settings': {'flag': True, 'Bad Key': 1, 'text': 'a\x00b'}},
                {'id': 'awm-clock-1', 'type': 'clock', 'size': 'small'},
                {'id': '', 'type': 'clock'},
                {'id': 'awm-clock-2', 'type': 'Bad Type'},
            ],
        }
        got = wg.sanitize_store(raw)
        self.assertEqual(len(got['copies']), 1)
        copy = got['copies'][0]
        self.assertEqual(copy['size'], wg.DEFAULT_SIZE)
        self.assertIsNone(copy['position'])
        self.assertEqual(copy['settings'], {'flag': True, 'text': 'ab'})
        self.assertEqual(got['order'], ['awm-clock-1'])
        self.assertTrue(got['moving'])
        self.assertEqual(wg.sanitize_store('nope'), wg.default_store())

    def test_corrupt_store_is_set_aside(self):
        path = self.tmp / wg.STORE_NAME
        path.write_text('{not json')
        self.assertEqual(wg.load_store(), wg.default_store())
        self.assertFalse(path.exists())
        self.assertTrue(list(self.tmp.glob(wg.STORE_NAME + '.broken-*')))

    def test_settings_defaults_and_validation(self):
        manifest = wc.validate_manifest(
            manifest_data(settings=[
                {'key': 'loud', 'label': 'Loud', 'type': 'bool', 'default': True},
                {'key': 'city', 'label': 'City', 'type': 'text', 'default': 'Paris'},
            ]), origin='user', folder_name='my-widget')
        self.assertEqual(wg.settings_defaults(manifest), {'loud': True, 'city': 'Paris'})
        self.assertEqual(wg.clean_settings(manifest, {'loud': 'yes', 'city': 'x' * 300, 'extra': 1}),
                         {'loud': True, 'city': 'x' * 200})
        self.assertEqual(wg.clean_settings(manifest, {'loud': False, 'city': 4}),
                         {'loud': False, 'city': 'Paris'})
        self.assertEqual(wg.clean_settings(manifest, None),
                         {'loud': True, 'city': 'Paris'})

    def test_update_copy_size_and_settings_are_validated(self):
        manifest = wc.validate_manifest(
            manifest_data(settings=[{'key': 'loud', 'type': 'bool', 'default': False}]),
            origin='user', folder_name='my-widget')
        store = wg.default_store()
        copy = wg.add_copy(store, 'my-widget', 'small', {'loud': True}, manifest=manifest)
        self.assertEqual(copy['settings'], {'loud': True})
        self.assertIsNone(wg.update_copy(store, copy['id'], size='huge', manifest=manifest))
        self.assertEqual(wg.copy_by_id(store, copy['id'])['size'], 'small')
        changed = wg.update_copy(store, copy['id'], size='large', settings={'loud': False},
                                 position=[12.6, -4.2], manifest=manifest)
        self.assertEqual(changed['size'], 'large')
        self.assertEqual(changed['settings'], {'loud': False})
        self.assertEqual(changed['position'], [13, -4])
        self.assertIsNone(wg.update_copy(store, 'missing', size='small'))

    def test_adopt_live_and_sync_positions(self):
        store = wg.default_store()
        state = {'windows': [
            {'app_id': 'awm-clock', 'position': [10, 20], 'size': [286, 214]},
            {'app_id': 'awm-clock-2', 'position': [30, 40], 'size': [208, 100]},
            {'app_id': 'awm-notes-1', 'position': [50, 60], 'size': [400, 300]},
            {'app_id': 'firefox', 'position': [0, 0], 'size': [800, 600]},
        ]}
        self.assertTrue(wg.adopt_live(store, state))
        self.assertEqual(sorted(c['id'] for c in store['copies']),
                         ['awm-clock', 'awm-clock-2', 'awm-notes-1'])
        by_id = {c['id']: c for c in store['copies']}
        self.assertEqual(by_id['awm-clock']['type'], 'clock')
        self.assertEqual(by_id['awm-clock']['size'], 'medium')
        self.assertEqual(by_id['awm-clock-2']['type'], 'clock')
        self.assertEqual(by_id['awm-clock-2']['size'], 'small')
        self.assertEqual(by_id['awm-clock-2']['position'], [30, 40])
        self.assertFalse(wg.adopt_live(store, state))
        state['windows'][1]['position'] = [99, 88]
        self.assertTrue(wg.sync_store_positions(store, state))
        self.assertEqual(wg.copy_by_id(store, 'awm-clock-2')['position'], [99, 88])
        wg.save_store(store)
        self.assertTrue(wg.remember_copy_position('awm-clock', 7, 8))
        self.assertEqual(wg.copy_by_id(wg.load_store(), 'awm-clock')['position'], [7, 8])
        self.assertFalse(wg.remember_copy_position('missing', 1, 2))

    def test_copy_counts_include_numbered_copies_and_store(self):
        state = {'windows': [{'app_id': 'awm-clock'}, {'app_id': 'awm-clock-2'}],
                 'layers': ['awm-jump'], 'pinned': []}
        self.assertEqual(wg.copies_for('clock', state), 2)
        self.assertEqual(wg.copies_for('jump', state), 1)
        self.assertTrue(wg.app_matches_type('awm-clock-12', 'clock'))
        self.assertFalse(wg.app_matches_type('awm-clock-12x', 'clock'))
        entry = {'id': 'clock', 'origin': 'builtin', 'error': None,
                 'manifest': wc.builtin_manifest('clock')}
        store = wg.default_store()
        wg.add_copy(store, 'clock', 'small')
        wg.add_copy(store, 'clock', 'large')
        self.assertEqual(wg.list_item(entry, {}, store)['copies'], 2)
        self.assertEqual(wg.list_item(entry, {}, store)['copies_text'], '2 copies')
        self.assertEqual(wg.list_item(entry, state, wg.default_store())['copies'], 2)


def manifest_data(**overrides):
    data = {
        'api': 1, 'id': 'my-widget', 'name': 'My widget', 'icon': 'widgets',
        'kind': 'text', 'sizes': ['small', 'medium', 'large'], 'entry': 'run',
    }
    data.update(overrides)
    return data


class CopyDraftTests(unittest.TestCase):
    def entries(self):
        return [
            {'id': 'clock', 'origin': 'builtin', 'error': None,
             'manifest': wc.builtin_manifest('clock')},
            {'id': 'my-widget', 'origin': 'user', 'error': None,
             'manifest': wc.validate_manifest(
                 manifest_data(settings=[
                     {'key': 'loud', 'label': 'Loud', 'type': 'bool', 'default': False},
                     {'key': 'city', 'label': 'City', 'type': 'text', 'default': 'Paris'},
                 ]), origin='user', folder_name='my-widget')},
        ]

    def test_copy_selection_loads_size_and_settings_into_drafts(self):
        store = wg.default_store()
        wg.add_copy(store, 'my-widget', 'small', {'loud': True, 'city': 'Lyon'})
        wg.add_copy(store, 'my-widget', 'large', {'loud': False, 'city': 'Nice'})
        gallery = wg.Gallery(self.entries(), store=store)
        gallery.select_id('my-widget')
        self.assertEqual(gallery.current_copy()['id'], 'awm-my-widget-1')
        self.assertEqual(gallery.size_of(), 'small')
        self.assertEqual(gallery.settings_of(), {'loud': True, 'city': 'Lyon'})
        self.assertTrue(gallery.set_size('medium'))
        self.assertTrue(gallery.set_setting('city', 'Marseille'))
        self.assertFalse(gallery.set_setting('loud', 'yes'))
        self.assertFalse(gallery.set_setting('unknown', True))
        saved = wg.copy_by_id(store, 'awm-my-widget-1')
        self.assertEqual((saved['size'], saved['settings']['city']), ('small', 'Lyon'))
        options = gallery.copy_options()
        self.assertEqual([o['index'] for o in options], [1, 2])
        self.assertEqual([o['selected'] for o in options], [True, False])
        self.assertTrue(gallery.select_copy('awm-my-widget-2'))
        self.assertEqual(gallery.size_of(), 'large')
        self.assertEqual(gallery.settings_of(), {'loud': False, 'city': 'Nice'})
        self.assertFalse(gallery.select_copy('awm-clock-1'))
        self.assertFalse(gallery.select_copy(None) is False)
        self.assertIsNone(gallery.current_copy())
        self.assertEqual(gallery.size_of(), 'medium')
        self.assertEqual(gallery.settings_of(), {'loud': False, 'city': 'Paris'})
        self.assertEqual(gallery.add_values(), {'size': 'medium',
                                               'settings': {'loud': False, 'city': 'Paris'}})

    def test_new_widget_draft_and_refresh_live(self):
        gallery = wg.Gallery(self.entries())
        gallery.select_id('my-widget')
        self.assertIsNone(gallery.current_copy())
        self.assertTrue(gallery.set_setting('loud', True))
        self.assertTrue(gallery.set_size('small'))
        self.assertEqual(gallery.add_values(), {'size': 'small',
                                               'settings': {'loud': True, 'city': 'Paris'}})
        store = wg.default_store()
        wg.add_copy(store, 'my-widget', 'medium', {'loud': False, 'city': 'Nice'})
        gallery.refresh_live({'windows': [{'app_id': 'awm-my-widget-1'}]}, store)
        self.assertEqual(gallery.current()['id'], 'my-widget')
        self.assertEqual(gallery.current_copy()['id'], 'awm-my-widget-1')
        self.assertEqual(gallery.size_of(), 'medium')
        self.assertTrue(gallery.copy_options()[0]['running'])
        gallery.reset_drafts()
        self.assertEqual(gallery.settings_of()['city'], 'Nice')
        wg.remove_copy(gallery.store, 'awm-my-widget-1')
        gallery.refresh_live({}, gallery.store)
        self.assertIsNone(gallery.current_copy())
        self.assertEqual([item['id'] for item in gallery.items], ['clock', 'my-widget'])


class RuntimeTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = pathlib.Path(self._tmp.name)
        self.patchers = [mock.patch.object(dl, 'awm_state', lambda: self.tmp),
                         mock.patch.object(wt.dl, 'state', return_value={'windows': [], 'pinned': [], 'layers': []})]
        for patcher in self.patchers:
            patcher.start()

    def tearDown(self):
        for patcher in reversed(self.patchers):
            patcher.stop()
        self._tmp.cleanup()

    def test_gallery_add_apply_remove_builtin(self):
        with mock.patch.object(wt, '_launch_copy', return_value=(True, 'clock copy 1 added')) as launch:
            ok, msg, copy_id = wt.gallery_add('clock', 'small', {})
        self.assertTrue(ok)
        self.assertEqual(copy_id, 'awm-clock-1')
        self.assertIn('added', msg)
        self.assertEqual(launch.call_count, 1)
        launch.assert_called_with(mock.ANY, mock.ANY, relaunch=False)
        store = wg.load_store()
        self.assertEqual(wg.copy_by_id(store, copy_id)['size'], 'small')
        with mock.patch.object(wt, '_launch_copy', return_value=(True, 'clock copy 1 relaunched')) as launch:
            ok, msg, got = wt.gallery_apply(copy_id, 'large', {})
        self.assertTrue(ok)
        self.assertEqual(got, copy_id)
        launch.assert_called_with(mock.ANY, mock.ANY, relaunch=True)
        self.assertEqual(wg.copy_by_id(wg.load_store(), copy_id)['size'], 'large')
        ok, msg, got = wt.gallery_remove(copy_id)
        self.assertTrue(ok)
        self.assertEqual(got, copy_id)
        self.assertEqual(wg.load_store()['copies'], [])
        self.assertFalse(wt.gallery_apply('missing', 'small', {})[0])

    def test_gallery_remove_closes_only_the_copy_window(self):
        store = wg.default_store()
        wg.add_copy(store, 'clock', 'small')
        wg.add_copy(store, 'clock', 'large')
        wg.save_store(store)
        window = {'id': 42, 'app_id': 'awm-clock-2'}
        with mock.patch.object(wt.dl, 'window_by_app', side_effect=lambda app, st=None: window if app == 'awm-clock-2' else None), \
             mock.patch.object(wt.dl, 'close_window', return_value=True) as closed, \
             mock.patch.object(wt, '_wait_gone') as gone:
            ok, msg, got = wt.gallery_remove('awm-clock-2')
        self.assertTrue(ok)
        self.assertIn('closed', msg)
        closed.assert_called_once_with(window)
        gone.assert_called_once_with('awm-clock-2')
        got_store = wg.load_store()
        self.assertEqual([c['id'] for c in got_store['copies']], ['awm-clock-1'])

    def test_overlay_cannot_be_added(self):
        ok, msg, copy_id = wt.gallery_add('map', 'small', {})
        self.assertFalse(ok)
        self.assertIsNone(copy_id)
        self.assertIn('overlay', msg)

    def test_user_widget_is_saved_but_not_launched(self):
        user = self.tmp / 'widgets'
        write_user(user / 'hello', manifest(id='hello', settings=[
            {'key': 'loud', 'type': 'bool', 'default': True}]))
        with mock.patch.object(wt.wc, 'user_widgets_dir', return_value=user), \
             mock.patch.object(wt, '_launch_copy') as launch:
            ok, msg, copy_id = wt.gallery_add('hello', 'small', {'loud': False})
        self.assertTrue(ok)
        self.assertFalse(launch.called)
        self.assertIn('approval', msg)
        saved = wg.copy_by_id(wg.load_store(), copy_id)
        self.assertEqual(saved['settings'], {'loud': False})
        with mock.patch.object(wt.wc, 'user_widgets_dir', return_value=user), \
             mock.patch.object(wt, '_launch_copy') as launch:
            ok, msg, _ = wt.gallery_apply(copy_id, 'medium', {'loud': True})
        self.assertTrue(ok)
        self.assertFalse(launch.called)
        self.assertEqual(wg.copy_by_id(wg.load_store(), copy_id)['settings'], {'loud': True})

    def test_gallery_sync_adopts_live_windows_and_positions(self):
        live = {'windows': [{'app_id': 'awm-clock-2', 'position': [11, 22], 'size': [208, 120]}],
                'pinned': [], 'layers': []}
        with mock.patch.object(wt.dl, 'state', return_value=live):
            store = wt.gallery_sync()
        self.assertEqual([c['id'] for c in store['copies']], ['awm-clock-2'])
        self.assertEqual(wg.copy_by_id(store, 'awm-clock-2')['position'], [11, 22])
        self.assertEqual(wg.copy_by_id(wg.load_store(), 'awm-clock-2')['size'], 'small')

    def test_gallery_move_apply_moves_running_copies_and_locks(self):
        store = wg.default_store()
        wg.add_copy(store, 'clock', 'small', manifest=wc.builtin_manifest('clock'),
                    position=[120, 240])
        wg.add_copy(store, 'calendar', 'medium', manifest=wc.builtin_manifest('calendar'),
                    position=[600, 300])
        store['moving'] = True
        wg.save_store(store)
        live = {'windows': [{'id': 9, 'app_id': 'awm-clock-1', 'position': [1, 2],
                             'size': [208, 214]}],
                'pinned': [], 'layers': []}
        with mock.patch.object(wt.dl, 'state', return_value=live), \
             mock.patch.object(wt.dl, 'window_by_app',
                              side_effect=lambda app, st=None: live['windows'][0]
                              if app == 'awm-clock-1' else None), \
             mock.patch.object(wt.dl, 'canvas_msg', return_value='ok') as sent, \
             mock.patch.object(wt.dl, 'remember_widget_position') as remember:
            ok, message, copy_id = wt.gallery_move_apply()
        self.assertTrue(ok)
        self.assertIsNone(copy_id)
        self.assertIn('Positions saved', message)
        self.assertIn('1 window moved', message)
        sent.assert_called_once_with('move', '--id', '9', '120', '240')
        remember.assert_called_with('clock', 120, 240)
        saved = wg.load_store()
        self.assertFalse(saved['moving'])
        self.assertEqual(wg.copy_by_id(saved, 'awm-clock-1')['position'], [120, 240])
        self.assertEqual(wg.copy_by_id(saved, 'awm-calendar-1')['position'], [600, 300])

    def test_gallery_move_apply_without_open_window(self):
        store = wg.default_store()
        wg.add_copy(store, 'clock', 'small', manifest=wc.builtin_manifest('clock'),
                    position=[10, 20])
        store['moving'] = True
        wg.save_store(store)
        with mock.patch.object(wt.dl, 'state', return_value={'windows': []}), \
             mock.patch.object(wt.dl, 'canvas_msg') as sent, \
             mock.patch.object(wt.dl, 'remember_widget_position'):
            ok, message, _ = wt.gallery_move_apply()
        self.assertTrue(ok)
        self.assertEqual(message, 'Positions saved')
        self.assertFalse(sent.called)
        self.assertFalse(wg.load_store()['moving'])

    def test_spawn_passes_copy_env(self):
        seen = {}
        class Proc:
            pid = 4321

        def fake_popen(cmd, **kw):
            seen['env'] = kw['env']
            return Proc()

        with mock.patch.object(wt, 'ROOT', ROOT / 'lib'), \
             mock.patch.object(wt, '_log', return_value=self.tmp / 'clock.log'), \
             mock.patch.object(wt.sp, 'Popen', side_effect=fake_popen):
            pid = wt._spawn('clock', app_id='awm-clock-2',
                            size={'name': 'small', 'width': 208, 'height': 120},
                            settings={'loud': True})
        self.assertEqual(pid, 4321)
        self.assertEqual(seen['env']['WIDGET_APP_ID'], 'awm-clock-2')
        self.assertEqual(seen['env']['AWM_WIDGET_COPY_ID'], 'awm-clock-2')
        self.assertEqual(json.loads(seen['env']['WIDGET_SIZE']),
                         {'height': 120, 'name': 'small', 'width': 208})
        self.assertEqual(json.loads(seen['env']['WIDGET_SETTINGS']), {'loud': True})

    def test_awmlib_matches_copies(self):
        state = {'windows': [{'app_id': 'awm-clock-2', 'position': [1, 2]},
                             {'app_id': 'awm-clock', 'position': [3, 4]}],
                 'pinned': [], 'layers': []}
        self.assertEqual(dl.widget_running('clock', state)['app_id'], 'awm-clock-2')
        self.assertEqual(dl.window_by_app('awm-clock', state)['app_id'], 'awm-clock')
        self.assertTrue(dl.widget_copy_match('awm-clock-12', 'clock'))
        self.assertFalse(dl.widget_copy_match('awm-clock-12x', 'clock'))
        self.assertFalse(dl.widget_copy_match('awm-clock', 'notes'))
        self.assertEqual(dl.widget_type_of_app('awm-clock-2'), 'clock')
        self.assertEqual(dl.widget_type_of_app('awm-not-a-widget-2'), '')
        self.assertEqual(dl.session_widgets(state), {'clock': [3, 4]})


class MoveTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = pathlib.Path(self._tmp.name)
        self.patcher = mock.patch.object(dl, 'awm_state', lambda: self.tmp)
        self.patcher.start()

    def tearDown(self):
        self.patcher.stop()
        self._tmp.cleanup()

    def entries(self):
        return [
            {'id': 'clock', 'origin': 'builtin', 'error': None,
             'manifest': wc.builtin_manifest('clock')},
            {'id': 'calendar', 'origin': 'builtin', 'error': None,
             'manifest': wc.builtin_manifest('calendar')},
        ]

    def test_canvas_rect_follows_camera_zoom_and_output(self):
        st = {'outputs': [{'size': [1920, 1080], 'active': True}],
              'camera': [100, 200], 'zoom': 1.0}
        self.assertEqual(wg.canvas_rect(st), (-860.0, -340.0, 1060.0, 740.0))
        st['zoom'] = 2.0
        self.assertEqual(wg.canvas_rect(st), (-380.0, -70.0, 580.0, 470.0))

    def test_move_scene_uses_live_and_saved_positions(self):
        store = wg.default_store()
        wg.add_copy(store, 'clock', 'medium', manifest=wc.builtin_manifest('clock'),
                    position=[99, 99])
        wg.add_copy(store, 'calendar', 'small', manifest=wc.builtin_manifest('calendar'),
                    position=[400, 300])
        state = {'windows': [{'app_id': 'awm-clock-1', 'position': [10, 20],
                              'size': [432, 214]}],
                 'pinned': [], 'outputs': [{'size': [1920, 1080], 'active': True}],
                 'camera': [0, 0], 'zoom': 1.0}
        scene = wg.move_scene(store, state, wc.builtin_manifest)
        self.assertEqual([i['id'] for i in scene['items']], ['awm-clock-1', 'awm-calendar-1'])
        clock, calendar = scene['items']
        self.assertTrue(clock['running'])
        self.assertFalse(calendar['running'])
        self.assertEqual(clock['position'], [10, 20])
        self.assertEqual((clock['width'], clock['height']), (432, 214))
        self.assertEqual(clock['name'], 'Clock and date')
        self.assertEqual(calendar['position'], [400, 300])
        dims = wg.intrinsic_size(wc.builtin_manifest('calendar'), 'small')
        self.assertEqual((calendar['width'], calendar['height']), dims)
        self.assertEqual(scene['bounds'], (-1008.0, -588.0, 1008.0, 588.0))

    def test_move_scene_fallback_position_stays_in_view(self):
        store = wg.default_store()
        wg.add_copy(store, 'clock', 'medium', manifest=wc.builtin_manifest('clock'))
        wg.add_copy(store, 'calendar', 'small', manifest=wc.builtin_manifest('calendar'))
        state = {'outputs': [{'size': [1920, 1080], 'active': True}],
                 'camera': [0, 0], 'zoom': 1.0, 'windows': [], 'pinned': []}
        scene = wg.move_scene(store, state, wc.builtin_manifest)
        view = scene['view']
        positions = [i['position'] for i in scene['items']]
        self.assertEqual(len(positions), 2)
        self.assertNotEqual(positions[0], positions[1])
        for item in scene['items']:
            x, y = item['position']
            self.assertGreaterEqual(x - item['width'] / 2, view[0])
            self.assertLessEqual(x + item['width'] / 2, view[2])
            self.assertGreaterEqual(y - item['height'] / 2, view[1])
            self.assertLessEqual(y + item['height'] / 2, view[3])

    def test_board_transform_round_trip_and_fit(self):
        bounds = (-1000, -600, 1000, 1200)
        tf = wg.board_transform(640, 420, bounds, pad=20)
        for wx, wy in (bounds[::2], bounds[1::2], (-1000, 600), (1000, -600)):
            sx, sy = wg.world_to_board(wx, wy, tf)
            self.assertGreaterEqual(sx, 0)
            self.assertLessEqual(sx, 640)
            self.assertGreaterEqual(sy, 0)
            self.assertLessEqual(sy, 420)
            bx, by = wg.board_to_world(sx, sy, tf)
            self.assertAlmostEqual(bx, wx, places=6)
            self.assertAlmostEqual(by, wy, places=6)
        tf = wg.board_transform(640, 420, (-1000, -600, 1000, 600), pad=20)
        sx, sy = wg.world_to_board(0, 0, tf)
        self.assertAlmostEqual(sx, 320)
        self.assertAlmostEqual(sy, 210)

    def test_snap_grid_magnets_and_clamp(self):
        bounds = (0, 0, 2000, 2000)
        x, y, guides = wg.snap_position(95, 200, 100, 100, [], bounds)
        self.assertEqual(x, 94)
        self.assertEqual((x + 50) % 16, 0)
        self.assertEqual(guides, {'v': None, 'h': None})
        x2, y2, g2 = wg.snap_position(45, 300, 100, 100, [], bounds)
        self.assertEqual(x2, 50)
        self.assertEqual(g2['v'], 0)
        others = [{'position': [650, 500], 'width': 200, 'height': 100}]
        x3, y3, g3 = wg.snap_position(605, 300, 100, 100, others, bounds)
        self.assertEqual(x3, 600)
        self.assertEqual(g3['v'], 550)
        x4, y4, g4 = wg.snap_position(-200, 2200, 100, 100, [], bounds)
        self.assertEqual((x4, y4), (50, 1950))
        self.assertIsNone(g4['v'])
        self.assertIsNone(g4['h'])

    def test_move_mode_flow_saves_positions_and_locks(self):
        store = wg.default_store()
        wg.add_copy(store, 'clock', 'medium', manifest=wc.builtin_manifest('clock'),
                    position=[100, 100])
        wg.add_copy(store, 'calendar', 'small', manifest=wc.builtin_manifest('calendar'),
                    position=[500, 500])
        gallery = wg.Gallery(self.entries(), store=store)
        self.assertIsNone(gallery.move_scene)
        scene = gallery.start_move()
        self.assertIsNotNone(scene)
        self.assertTrue(gallery.store['moving'])
        got = gallery.move_to('awm-clock-1', 123.0, 234.0)
        self.assertIsNotNone(got)
        self.assertEqual(gallery.store['copies'][0]['position'], [got['x'], got['y']])
        self.assertEqual(gallery.move_scene['items'][0]['position'], [got['x'], got['y']])
        self.assertIsNone(gallery.move_to('missing', 0, 0))
        self.assertIsNone(gallery.snap_move('missing', 0, 0))
        # Align the calendar near the clock's edge to check magnetic snapping.
        clock_w = gallery.move_scene['items'][0]['width']
        clock_x = gallery.move_scene['items'][0]['position'][0]
        edge = clock_x + clock_w / 2
        near = gallery.snap_move('awm-calendar-1', edge + 104 + 6, 300)
        self.assertIsNotNone(near)
        self.assertEqual(near['guides']['v'], edge)
        before = {c['id']: c['position'] for c in gallery.store['copies']}
        saved = gallery.finish_move()
        self.assertFalse(gallery.store['moving'])
        self.assertIsNone(gallery.move_scene)
        self.assertEqual(saved, before)
        self.assertEqual(saved['awm-clock-1'], [got['x'], got['y']])
        self.assertEqual(gallery.finish_move(), {})
        empty = wg.Gallery(self.entries(), store=wg.default_store())
        self.assertIsNone(empty.start_move())
        self.assertFalse(empty.store['moving'])

    def test_move_to_saves_fallback_positions_on_finish(self):
        store = wg.default_store()
        wg.add_copy(store, 'clock', 'medium', manifest=wc.builtin_manifest('clock'))
        gallery = wg.Gallery(self.entries(), store=store)
        scene = gallery.start_move()
        self.assertIsNotNone(scene)
        fallback = list(scene['items'][0]['position'])
        saved = gallery.finish_move()
        self.assertEqual(saved['awm-clock-1'], fallback)
        self.assertEqual(gallery.store['copies'][0]['position'], fallback)
        self.assertFalse(gallery.store['moving'])


class LaunchCopyTests(unittest.TestCase):
    def test_relaunch_closes_only_target_and_applies_size_position(self):
        manifest = wc.builtin_manifest('clock')
        copy = {'id': 'awm-clock-2', 'type': 'clock', 'size': 'small',
                'position': [50, 60], 'settings': {'loud': True}}
        old = {'id': 5, 'app_id': 'awm-clock-2'}
        new = {'id': 9, 'app_id': 'awm-clock-2', 'size': [432, 214]}
        state = {'windows': [old, new], 'pinned': [], 'layers': []}
        with mock.patch.object(wt.dl, 'ipc_socket', return_value='/tmp/sock'), \
             mock.patch.object(wt.dl, 'state', return_value=state), \
             mock.patch.object(wt.dl, 'window_by_app', side_effect=[old, new]), \
             mock.patch.object(wt.dl, 'close_window', return_value=True) as closed, \
             mock.patch.object(wt, '_wait_gone') as gone, \
             mock.patch.object(wt, '_spawn', return_value=123) as spawn, \
             mock.patch.object(wt, '_wait_app', return_value=new), \
             mock.patch.object(wt.dl, 'canvas_msg', return_value='ok') as sent, \
             mock.patch.object(wt.dl, 'remember_widget_position'), \
             mock.patch.object(wt, '_raise_widget'):
            ok, msg = wt._launch_copy(copy, manifest, relaunch=True)
        self.assertTrue(ok, msg)
        closed.assert_called_once_with(old)
        gone.assert_called_once_with('awm-clock-2')
        spawn.assert_called_once_with('clock', app_id='awm-clock-2',
                                      size={'name': 'small', 'width': 208, 'height': 214},
                                      settings={'loud': True})
        self.assertIn(mock.call('resize', '--id', '9', '208', '214'), sent.call_args_list)
        self.assertIn(mock.call('move', '--id', '9', '50', '60'), sent.call_args_list)
        self.assertEqual(copy['position'], [50, 60])
