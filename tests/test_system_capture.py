"""System-audio capture — driven one read at a time against a fake sounddevice."""

import tempfile
import unittest
import wave
from pathlib import Path

import numpy as np

from system_capture import SystemCapture

RATE = 48000
DEVICES = [
    {"name": "BlackHole 2ch", "max_input_channels": 2},
    {"name": "Speakers", "max_input_channels": 0},
    {"name": "Teams Audio", "max_input_channels": 1},
    {"name": "Broken", "max_input_channels": 2},
]


class FakeStream:
    def __init__(self, device):
        self.device = device
        self.level = 0.0
        self.closed = False
        self.error = None

    def start(self):
        pass

    def close(self):
        self.closed = True

    def read(self, frames):
        if self.error:
            raise self.error
        return np.full((frames, 1), self.level, dtype=np.float32), False


class FakeSoundDevice:
    def __init__(self):
        self.streams = []

    def query_devices(self, index=None):
        return DEVICES if index is None else DEVICES[index]

    def InputStream(self, device, **_kwargs):  # pylint: disable=invalid-name
        if DEVICES[device]["name"] == "Broken":
            raise RuntimeError("cannot open")
        self.streams.append(FakeStream(device))
        return self.streams[-1]


class SystemCaptureTests(unittest.TestCase):

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()  # pylint: disable=consider-using-with
        self.path = Path(self.enterContext(tmp)) / "session.wav"
        self.now = 0.0
        self.sd = FakeSoundDevice()
        self.chunks = []
        self.capture = SystemCapture(
            "BlackHole", self.path, sample_rate=RATE, on_chunk=self.chunks.append,
            sd=self.sd, clock=lambda: self.now,
        )
        self.addCleanup(self.capture.close)
        self.capture.open()

    def test_a_name_that_matches_no_input_is_rejected(self):
        for name in ["Speakers", "Nope"]:
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, name):
                SystemCapture(name, self.path, sd=self.sd)

    def test_reads_are_saved_and_handed_on(self):
        self.sd.streams[0].level = 0.5
        self.capture.read_once()
        self.assertEqual(len(self.chunks), 1)
        with wave.open(str(self.path), "rb") as wav:
            self.assertEqual(wav.getnframes(), len(self.chunks[0]))
            self.assertEqual(np.frombuffer(wav.readframes(1), np.int16)[0], int(0.5 * 32767))

    def test_silence_is_reported_only_after_the_grace_period(self):
        self.now = SystemCapture.SILENCE_SECONDS - 1
        self.capture.read_once()
        self.assertFalse(self.capture.is_silent)
        self.now = SystemCapture.SILENCE_SECONDS
        self.capture.read_once()
        self.assertTrue(self.capture.is_silent)

    def test_sound_clears_the_silence_report(self):
        self.now = 100
        self.assertTrue(self.capture.is_silent)
        self.sd.streams[0].level = 0.01
        self.capture.read_once()
        self.assertFalse(self.capture.is_silent)

    def test_a_failing_device_counts_as_silent(self):
        self.sd.streams[0].error = RuntimeError("unplugged")
        self.now = 100
        with self.assertRaises(RuntimeError):
            self.capture.read_once()
        self.assertTrue(self.capture.is_silent)

    def test_switching_continues_the_same_file_on_the_new_device(self):
        self.capture.read_once()
        self.capture.select(2)
        self.sd.streams[1].level = 0.5
        self.capture.read_once()
        self.assertEqual(self.capture.device_index, 2)
        self.assertTrue(self.sd.streams[0].closed)
        with wave.open(str(self.path), "rb") as wav:
            half = wav.getnframes() // 2
            samples = np.frombuffer(wav.readframes(half * 2), np.int16)
        self.assertEqual(samples[0], 0)
        self.assertEqual(samples[half], int(0.5 * 32767))

    def test_two_switches_before_a_read_leave_no_stream_open(self):
        self.capture.select(2)
        self.capture.select(0)
        self.capture.read_once()
        self.assertEqual([s.closed for s in self.sd.streams], [True, True, False])
        self.assertEqual(self.capture.device_index, 0)

    def test_a_device_that_will_not_open_leaves_the_current_one_running(self):
        for index in [3, 1, 99, -1]:
            with self.subTest(index=index), self.assertRaises(ValueError):
                self.capture.select(index)
        self.capture.read_once()
        self.assertEqual(self.capture.device_index, 0)
        self.assertFalse(self.sd.streams[0].closed)


if __name__ == "__main__":
    unittest.main()
