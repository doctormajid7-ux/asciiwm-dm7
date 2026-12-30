#!/usr/bin/python3
"""Unit tests for the real-data widget gallery previews (no GTK)."""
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
import widget_preview as wp  # noqa: E402


class PreviewTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        env = mock.patch.dict(os.environ, {'XDG_STATE_HOME': self.tmp.name})
        env.start()
        self.addCleanup(env.stop)
        self.state = pathlib.Path(self.tmp.name) / 'awm'
        self.state.mkdir(parents=True, exist_ok=True)

    def write(self, name, data):
        (self.state / name).write_text(json.dumps(data))

    def test_every_builtin_widget_has_a_provider(self):
        for name in dl.WIDGET_NAMES:
            self.assertIn(name, wp.PROVIDERS, name)
        self.assertEqual(wp.live_info('my-user-widget', {}), {})

    def test_live_info_returns_bounded_strings(self):
        info = wp.live_info('clock', {})
        self.assertTrue(info['value'])
        self.assertTrue(info['lines'])
        self.assertLessEqual(len(info['lines']), 4)
        for line in info['lines'] + [info.get('note') or '']:
            self.assertIsInstance(line, str)
        self.assertEqual(wp.live_info('clock', {'windows': []})['value'],
                         wp.live_info('clock', {})['value'])

    def test_weather_reads_the_saved_forecast(self):
        self.write('weather.json', {
            'unit': 'C',
            'place': {'name': 'Bou Saâda', 'at': [35.2, 4.1]},
            'time': 1700000000,
            'data': {
                'now': {'code': 0, 'day': False, 'feels': 5.2, 'humid': 75, 'temp': 8.0, 'wind': 9},
                'days': [],
            },
        })
        info = wp.live_info('weather', {})
        self.assertIn('8', info['value'])
        self.assertIn('Bou Saâda', ' '.join(info['lines']))
        self.assertIn('humidity 75%', ' '.join(info['lines']))

    def test_weather_without_city_says_so(self):
        info = wp.live_info('weather', {})
        self.assertEqual(info['lines'], ['No city yet'])
        self.assertIsNone(info['value'])

    def test_notes_todo_and_colors_use_state_files(self):
        self.write('notes.json', {'version': 1, 'notes': [
            {'id': 1, 'title': 'Blender', 'body': 'Blender\nPBR', 'updated': 1.0},
            {'id': 2, 'title': '', 'body': 'x' * 90, 'updated': 2.0}]})
        self.write('todo.json', {'version': 1, 'items': [
            {'text': 'Buy milk', 'done': False}, {'text': 'Call Bob', 'done': True}]})
        self.write('colors.json', {'style': 'RGB', 'recent': ['#A1B2C3']})
        notes = wp.live_info('notes', {})
        self.assertEqual(notes['value'], '2 notes')
        self.assertEqual(notes['lines'][0], 'Blender')
        todo = wp.live_info('todo', {})
        self.assertEqual(todo['value'], '1 to do')
        self.assertTrue(todo['lines'][0].startswith('[ ] Buy milk'))
        colors = wp.live_info('colors', {})
        self.assertEqual(colors['value'], '#A1B2C3')
        self.assertIn('Format: RGB', colors['lines'])

    def test_risk_uses_the_lot_size_model(self):
        self.write('risk.json', {'balance': '1000', 'risk': '1', 'stop': '100',
                                 'value': '1', 'minimum': '0.01', 'step': '0.01'})
        info = wp.live_info('risk', {})
        self.assertEqual(info['value'], '0.10 lots')
        self.assertIn('Loses 10.00', info['lines'][0])

    def test_calendar_and_sessions_show_current_dates(self):
        cal = wp.live_info('calendar', {})
        self.assertTrue(cal['value'].isdigit())
        self.assertTrue(cal['lines'])
        sessions = wp.live_info('sessions', {})
        self.assertTrue(sessions['value'].endswith('/4 open'))
        self.assertEqual(len(sessions['lines']), 4)

    def test_user_widgets_are_never_executed(self):
        self.assertEqual(wp.live_info('my-widget', {'windows': []}), {})

    def test_provider_failure_returns_empty(self):
        boom = mock.patch.dict(wp.PROVIDERS, {'clock': mock.Mock(side_effect=RuntimeError('x'))})
        with boom:
            self.assertEqual(wp.live_info('clock', {}), {})


if __name__ == '__main__':
    unittest.main(verbosity=2)
