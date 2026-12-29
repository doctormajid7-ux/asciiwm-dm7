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
        dl.set_pref('dock_auto_hide', True)
        self.assertTrue(dl.dock_auto_hide())
        dl.set_pref('dock_auto_hide', 'yes')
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

    def test_shortcut_alias_uses_chosen_terminal_first(self):
        aliases = dm.shortcut_aliases('alt+return', 'alacritty')
        self.assertEqual(aliases[0], 'alacritty')
        self.assertEqual(aliases.count('alacritty'), 1)
        self.assertEqual(dm.shortcut_aliases('alt+e')[0], 'dolphin')


if __name__ == '__main__':
    unittest.main()
