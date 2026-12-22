"""The settings the live page reads and changes, over fake recorders."""

import types
import unittest

from language import LanguageOption
from session_controls import SessionControls

DEVICES = [
    {"name": "BlackHole 2ch", "max_input_channels": 2},
    {"name": "Speakers", "max_input_channels": 0},
    {"name": "Shure MV5", "max_input_channels": 1},
]


class FakeRecorder:  # pylint: disable=too-few-public-methods
    def __init__(self, device_index):
        self.device_index = device_index
        self.is_silent = False

    def select(self, index):
        if index == 99:
            raise ValueError("cannot open")
        self.device_index = index


class SessionControlsTests(unittest.TestCase):

    def setUp(self):
        self.system, self.mic = FakeRecorder(0), FakeRecorder(None)
        self.language = LanguageOption("es")
        self.controls = SessionControls(
            self.system, self.mic, self.language,
            sd=types.SimpleNamespace(query_devices=lambda: DEVICES),
        )

    def test_describe_lists_inputs_and_current_selections(self):
        state = self.controls.describe()
        self.assertEqual(state["devices"], [
            {"id": 0, "name": "BlackHole 2ch"}, {"id": 2, "name": "Shure MV5"},
        ])
        self.assertEqual((state["system"], state["mic"], state["language"]), (0, None, "es"))
        self.assertEqual(state["languages"][0], "auto")
        self.assertIn("en", state["languages"])
        self.assertFalse(state["system_silent"])

    def test_update_changes_only_what_is_given(self):
        state = self.controls.update({"mic": 2})
        self.assertEqual((state["system"], state["mic"], state["language"]), (0, 2, "es"))
        self.assertIsNone(self.controls.update({"mic": None})["mic"])

    def test_language_change_reaches_everyone_holding_the_option(self):
        self.assertEqual(self.controls.update({"language": "en"})["language"], "en")
        self.assertEqual(self.language.code, "en")
        self.controls.update({"language": "auto"})
        self.assertIsNone(self.language.code)

    def test_bad_values_are_rejected_and_change_nothing(self):
        bad = [
            {"language": "klingon"}, {"language": ""}, {"language": 5}, {"system": None},
            {"system": "0"}, {"system": True}, {"system": 99}, {"mic": 99}, {"volume": 1}, [],
        ]
        for changes in bad:
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.controls.update(changes)
        self.assertEqual((self.system.device_index, self.mic.device_index), (0, None))
        self.assertEqual(self.language.code, "es")


if __name__ == "__main__":
    unittest.main()
