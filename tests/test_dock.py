#!/usr/bin/python3
"""Unit tests for the Ferron-style dock: pinned apps, the app list and click rules.

No GTK, no compositor: dock_model.py and the dock helpers in awmlib.py are pure Python.
"""
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'lib'))

STATE = Path(tempfile.mkdtemp(prefix='awm-dock-test-'))
os.environ['XDG_STATE_HOME'] = str(STATE)

import awmlib as dl  # noqa: E402
import dock_model as dm  # noqa: E402


def win(wid, app, title='', focused=False, minimized=False):
    return {'id': wid, 'app_id': app, 'title': title, 'is_focused': focused,
            'minimized': minimized, 'position': [0, 0], 'size': [800, 600]}


class DockPins(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.patcher = mock.patch.object(dl, 'prefs_path', return_value=Path(self.tmp.name) / 'panel.json')
        self.patcher.start()
        self.addCleanup(self.patcher.stop)

    def test_defaults_and_order(self):
        self.assertEqual(dl.dock_pins(), list(dl.DEFAULT_DOCK_PINS))
        self.assertEqual(len(dl.dock_pins()), 5)

    def test_valid_ids_only(self):
        good = ['alt+return', 'app:org.kde.dolphin.desktop', 'app:brave-browser.desktop']
        bad = ['', 'alt+x', 'app:', 'app:foo', 'app:../evil.desktop', 'app:/tmp/a.desktop',
               'app:-bad.desktop', 'app:.hidden.desktop', 'app:bad\nname.desktop', 'app:' + 'a' * 252 + '.desktop', 42]
        for key in good:
            self.assertTrue(dl.dock_pin_valid(key), key)
        for key in bad:
            self.assertFalse(dl.dock_pin_valid(key), key)

    def test_set_cleans_duplicates_and_bad_values(self):
        got = dl.set_dock_pins(['app:foo.desktop', 'alt+return', 'app:foo.desktop', 'bad', 'alt+e'])
        self.assertEqual(got, ['app:foo.desktop', 'alt+return', 'alt+e'])
        self.assertEqual(dl.dock_pins(), got)
        self.assertEqual(dl.set_dock_pins('nope'), [])
        self.assertEqual(dl.dock_pins(), [])

    def test_pins_are_capped(self):
        many = ['app:a%02d.desktop' % i for i in range(dl.DOCK_PINS_MAX + 8)]
        self.assertEqual(len(dl.set_dock_pins(many)), dl.DOCK_PINS_MAX)

    def test_toggle_and_move(self):
        dl.set_dock_pins(['alt+return', 'alt+e', 'app:foo.desktop'])
        self.assertEqual(dl.toggle_dock_pin('app:bar.desktop'), ['alt+return', 'alt+e', 'app:foo.desktop', 'app:bar.desktop'])
        self.assertEqual(dl.toggle_dock_pin('alt+e'), ['alt+return', 'app:foo.desktop', 'app:bar.desktop'])
        self.assertEqual(dl.toggle_dock_pin('nope'), ['alt+return', 'app:foo.desktop', 'app:bar.desktop'])
        self.assertEqual(dl.move_dock_pin('app:foo.desktop', -1), ['app:foo.desktop', 'alt+return', 'app:bar.desktop'])
        self.assertEqual(dl.move_dock_pin('app:foo.desktop', -1), ['app:foo.desktop', 'alt+return', 'app:bar.desktop'])
        self.assertEqual(dl.move_dock_pin('alt+return', 5), ['app:foo.desktop', 'app:bar.desktop', 'alt+return'])
        self.assertEqual(dl.move_dock_pin('missing', 1), ['app:foo.desktop', 'app:bar.desktop', 'alt+return'])

    def test_auto_hide_is_off_by_default(self):
        self.assertFalse(dl.dock_auto_hide())
        self.assertEqual(dl.dock_hide_mode(), 'off')
        dl.set_pref('dock_auto_hide', True)
        self.assertTrue(dl.dock_auto_hide())
        self.assertEqual(dl.dock_hide_mode(), 'auto')
        dl.set_pref('dock_auto_hide', 'yes')
        self.assertFalse(dl.dock_auto_hide())

    def test_layout_folders_separators_and_named_layouts(self):
        dl.set_dock_pins(['alt+return', 'alt+e', 'app:foo.desktop', 'app:bar.desktop'])
        layout = dl.dock_layout()
        self.assertEqual([i['type'] for i in layout], ['app'] * 4)
        # separator survives and flat pins still list the apps in order.
        layout = [layout[0], {'type': 'sep'}, layout[1], layout[2], layout[3]]
        got = dl.set_dock_layout(layout + [{'type': 'sep'}])
        self.assertEqual([i['type'] for i in got], ['app', 'sep', 'app', 'app', 'app'])
        self.assertEqual(dl.dock_pins(), ['alt+return', 'alt+e', 'app:foo.desktop', 'app:bar.desktop'])
        # a folder groups apps; flattening keeps them in order, unpinning dissolves a 2-app folder.
        folder = dl.set_dock_layout([{'type': 'folder', 'name': 'Work', 'apps': ['app:foo.desktop', 'app:bar.desktop']}])
        self.assertEqual(folder[0]['name'], 'Work')
        self.assertEqual(len(folder[0]['apps']), 2)
        self.assertTrue(folder[0]['id'])
        self.assertEqual(dl.dock_pins(), ['app:foo.desktop', 'app:bar.desktop'])
        self.assertEqual(dl.toggle_dock_pin('app:foo.desktop'), ['app:bar.desktop'])
        # named layouts: save, load, delete
        dl.set_dock_pins(['alt+return', 'alt+e'])
        dl.save_dock_layout('Mine')
        self.assertIn('Mine', dl.dock_layouts())
        dl.set_dock_pins(['alt+b'])
        self.assertTrue(dl.load_dock_layout('Mine'))
        self.assertEqual(dl.dock_pins(), ['alt+return', 'alt+e'])
        self.assertFalse(dl.load_dock_layout('Missing'))
        dl.delete_dock_layout('Mine')
        self.assertNotIn('Mine', dl.dock_layouts())

    def test_notification_counts_file(self):
        path = dl.notification_counts_path()
        dl.write_json(path, {'Firefox': 2, 'discord': 1, 'bad': -1, 'x': 'two'})
        self.addCleanup(lambda: path.unlink(missing_ok=True))
        self.assertEqual(dl.notification_counts(), {'firefox': 2, 'discord': 1})

    def test_hide_modes_include_smart(self):
        self.assertEqual(dl.set_dock_hide_mode('bad'), 'off')
        self.assertEqual(dl.set_dock_hide_mode('auto'), 'auto')
        self.assertEqual(dl.dock_hide_mode(), 'auto')
        self.assertTrue(dl.dock_auto_hide())
        self.assertEqual(dl.set_dock_hide_mode('smart'), 'smart')
        self.assertEqual(dl.dock_hide_mode(), 'smart')
        self.assertTrue(dl.dock_auto_hide())
        self.assertEqual(dl.set_dock_hide_mode('off'), 'off')
        self.assertEqual(dl.dock_hide_mode(), 'off')
        self.assertFalse(dl.dock_auto_hide())


class DockEntries(unittest.TestCase):
    def setUp(self):
        self.catalog = [
            {'id': 'org.kde.dolphin.desktop', 'name': 'Dolphin', 'keys': tuple(sorted(dm.app_keys('org.kde.dolphin.desktop') | dm.app_keys('dolphin')))},
            {'id': 'brave-browser.desktop', 'name': 'Brave', 'keys': tuple(sorted(dm.app_keys('brave-browser.desktop') | dm.app_keys('brave-browser')))},
            {'id': 'foot.desktop', 'name': 'Foot', 'keys': tuple(sorted(dm.app_keys('foot.desktop') | dm.app_keys('foot')))},
            {'id': 'org.gnome.Calculator.desktop', 'name': 'Calculator', 'keys': ('calculator', 'orggnomecalculator')},
            {'id': 'org.gnome.Nautilus.desktop', 'name': 'Files', 'keys': ('nautilus', 'orggnomenautilus')},
        ]

    def test_pinned_first_in_order_then_running_others(self):
        pins = ['alt+return', 'alt+e', 'alt+b', 'app:org.gnome.Calculator.desktop']
        windows = [win(1, 'foot', 'Terminal'), win(2, 'dolphin', 'Home'),
                   win(3, 'org.gnome.Calculator', 'Calculator'),
                   win(4, 'org.gnome.Calculator', 'Calculator 2'),
                   win(5, 'unknown-app', 'Mystery')]
        entries = dm.build_entries(pins, windows, self.catalog)
        self.assertEqual([e.key for e in entries],
                         ['alt+return', 'alt+e', 'alt+b', 'app:org.gnome.Calculator.desktop',
                          'run:raw:unknown-app'])
        by_key = {e.key: e for e in entries}
        self.assertEqual(by_key['alt+return'].name, 'Terminal')
        self.assertEqual([w['id'] for w in by_key['alt+return'].windows], [1])
        self.assertEqual(by_key['alt+e'].windows[0]['id'], 2)
        self.assertEqual(by_key['alt+b'].windows, [])
        self.assertEqual([w['id'] for w in by_key['app:org.gnome.Calculator.desktop'].windows], [3, 4])

    def test_running_apps_are_grouped_and_named_from_catalog(self):
        entries = dm.build_entries(['alt+return'], [win(1, 'org.gnome.Calculator', 'A'), win(2, 'org.gnome.Calculator', 'B'),
                                                    win(3, 'unknown-app', 'Mystery')], self.catalog)
        self.assertEqual([(e.key, e.name, len(e.windows)) for e in entries],
                         [('alt+return', 'Terminal', 0), ('run:org.gnome.Calculator.desktop', 'Calculator', 2),
                          ('run:raw:unknown-app', 'Unknown App', 1)])

    def test_click_rules(self):
        empty = dm.build_entries(['alt+return'], [], self.catalog)[0]
        self.assertEqual(dm.click_action(empty), ('launch', None))

        one = dm.build_entries([], [win(7, 'dolphin', 'Home')], self.catalog)[0]
        self.assertEqual(dm.click_action(one), ('focus', 7))
        one.windows[0]['is_focused'] = True
        self.assertEqual(dm.click_action(one), ('minimize', 7))
        one.windows[0]['minimized'] = True
        self.assertEqual(dm.click_action(one), ('restore', 7))

        two = dm.build_entries([], [win(8, 'dolphin', 'A'), win(9, 'dolphin', 'B', minimized=True)], self.catalog)[0]
        self.assertEqual(dm.click_action(two), ('restore', 9))
        two.windows[1]['minimized'] = False
        self.assertEqual(dm.click_action(two), ('focus', 8))
        two.windows[0]['is_focused'] = True
        self.assertEqual(dm.click_action(two), ('minimize', 8))

    def test_signature_changes_only_for_visible_changes(self):
        entries = dm.build_entries(['alt+return'], [win(1, 'foot', 'Terminal')], self.catalog)
        sig = dm.signature(entries)
        self.assertEqual(sig, dm.signature(entries))
        entries[0].windows[0]['is_focused'] = True
        self.assertNotEqual(sig, dm.signature(entries))
        sig = dm.signature(entries)
        entries[0].windows[0]['title'] = 'Other title'
        self.assertNotEqual(sig, dm.signature(entries))

    def test_running_app_with_catalog_id_can_still_be_pinned(self):
        entries = dm.build_entries([], [win(1, 'org.gnome.Nautilus', 'Home')], self.catalog)
        self.assertEqual(entries[0].desktop_id, 'org.gnome.Nautilus.desktop')
        entry = dm.build_entries(['alt+e'], [win(1, 'nautilus', 'Home')], self.catalog)[0]
        self.assertEqual(len(entry.windows), 1)

    def test_drag_hover_switches_to_running_window(self):
        empty = dm.build_entries(['alt+return'], [], self.catalog)[0]
        self.assertIsNone(dm.hover_switch(empty))

        one = dm.build_entries([], [win(7, 'dolphin', 'Home')], self.catalog)[0]
        self.assertEqual(dm.hover_switch(one), ('focus', 7))
        one.windows[0]['is_focused'] = True
        self.assertIsNone(dm.hover_switch(one))
        one.windows[0]['in_view'] = False
        self.assertEqual(dm.hover_switch(one), ('fit', 7))

        two = dm.build_entries([], [win(8, 'dolphin', 'A'), win(9, 'dolphin', 'B', minimized=True)], self.catalog)[0]
        self.assertEqual(dm.hover_switch(two), ('focus', 8))
        two.windows[0]['minimized'] = True
        self.assertEqual(dm.hover_switch(two), ('restore', 8))

    def test_smart_hide_overlap(self):
        view = (1920.0, 1080.0, 0.0, 0.0, 1.0)
        dock = (760.0, 1008.0, 400.0, 64.0)
        low = win(1, 'foot', 'Terminal')
        low['position'] = [0, 100]
        low['size'] = [800, 500]
        self.assertFalse(dm.dock_obstructed([low], view, dock))
        low['position'] = [0, 300]
        self.assertTrue(dm.dock_obstructed([low], view, dock))
        low['minimized'] = True
        self.assertFalse(dm.dock_obstructed([low], view, dock))
        full = dict(low, minimized=False, is_fullscreen=True)
        self.assertTrue(dm.dock_obstructed([full], view, dock))
        low['minimized'] = False
        zoomed = (1920.0, 1080.0, 0.0, 0.0, 2.0)
        low['position'] = [0, 200]
        self.assertTrue(dm.dock_obstructed([low], zoomed, dock))
        self.assertEqual(dm.screen_rect([0, 0], [100, 50], (1920.0, 1080.0, 0.0, 0.0, 2.0)),
                         (860.0, 490.0, 200.0, 100.0))

    def test_layout_model_folders_moves_and_badges(self):
        layout = [{'type': 'app', 'key': 'alt+return'}, {'type': 'app', 'key': 'alt+e'},
                  {'type': 'app', 'key': 'app:foo.desktop'}]
        moved = dm.layout_move(layout, 0, 3)
        self.assertEqual(dm.layout_keys(moved), ['alt+e', 'app:foo.desktop', 'alt+return'])
        folded = dm.layout_folder(layout, 2, 0, 'Pair')
        self.assertEqual(folded[0]['type'], 'folder')
        self.assertEqual(folded[0]['apps'], ['alt+return', 'app:foo.desktop'])
        self.assertEqual(dm.layout_keys(folded), ['alt+return', 'app:foo.desktop', 'alt+e'])
        added = dm.layout_pin(layout, 'app:bar.desktop', at=1)
        self.assertEqual(dm.layout_keys(added), ['alt+return', 'app:bar.desktop', 'alt+e', 'app:foo.desktop'])
        added = dm.layout_pin(folded, 'app:bar.desktop', into=0)
        self.assertEqual(len(added[0]['apps']), 3)
        self.assertIn('app:bar.desktop', added[0]['apps'])
        sep = dm.layout_separator(layout, 0)
        self.assertEqual([i['type'] for i in sep], ['app', 'sep', 'app', 'app'])
        entries = dm.build_entries([{'type': 'folder', 'id': 'f1', 'name': 'Work',
                                     'apps': ['app:foo.desktop', 'app:bar.desktop']},
                                    {'type': 'sep'}], [], self.catalog)
        self.assertEqual([e.kind for e in entries], ['folder', 'separator'])
        folder = entries[0]
        self.assertEqual(len(folder.children), 2)
        self.assertEqual(dm.click_action(folder), ('none', None))
        self.assertEqual(dm.badge_for(folder, {'foo': 1, 'bar': 2}), 3)
        app = dm.build_entries(['app:foo.desktop'], [], [{'id': 'app:foo.desktop', 'name': 'Foo', 'keys': ('foo',)}])[0]
        self.assertEqual(dm.badge_for(app, {'Foo': 2, 'other': 5}), 2)

    def test_cycle_target(self):
        ws = [win(1, 'foot', 'A'), win(2, 'foot', 'B'), win(3, 'foot', 'C')]
        self.assertEqual(dm.cycle_target(ws, 1), 1)
        self.assertEqual(dm.cycle_target(ws, -1), 3)
        ws[0]['is_focused'] = True
        self.assertEqual(dm.cycle_target(ws, 1), 2)
        self.assertEqual(dm.cycle_target(ws, -1), 3)
        ws[0]['is_focused'] = False
        ws[2]['is_focused'] = True
        self.assertEqual(dm.cycle_target(ws, 1), 1)
        self.assertEqual(dm.cycle_target([], 1), None)

    def test_shortcut_alias_uses_chosen_terminal_first(self):
        aliases = dm.shortcut_aliases('alt+return', 'alacritty')
        self.assertEqual(aliases[0], 'alacritty')
        self.assertEqual(aliases.count('alacritty'), 1)
        self.assertEqual(dm.shortcut_aliases('alt+e')[0], 'dolphin')


if __name__ == '__main__':
    unittest.main()
