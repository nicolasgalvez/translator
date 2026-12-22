"""Mic recorder — exercised against a fake sounddevice, so no hardware is needed."""

import tempfile
import unittest
import wave
from pathlib import Path

import numpy as np

from mic_recorder import MicRecorder

DEVICES = [
    {"name": "BlackHole 2ch", "max_input_channels": 2},
    {"name": "MacBook Pro Speakers", "max_input_channels": 0},
    {"name": "MacBook Pro Microphone", "max_input_channels": 1},
]


class FakeStream:
    def __init__(self, callback, **_kwargs):
        self.callback = callback
        self.closed = False

    def start(self):
        pass

    def stop(self):
        pass

    def close(self):
        self.closed = True


class FakeSoundDevice:
    class default:  # pylint: disable=invalid-name,too-few-public-methods
        device = [2, 1]

    def __init__(self):
        self.stream = None

    def query_devices(self, index=None):
        return DEVICES if index is None else DEVICES[index]

    def InputStream(self, **kwargs):  # pylint: disable=invalid-name
        self.stream = FakeStream(**kwargs)
        return self.stream


class ResolveDeviceTests(unittest.TestCase):

    def test_default_uses_the_system_default_input(self):
        recorder = MicRecorder("default", Path("unused.wav"), sd=FakeSoundDevice())
        self.assertEqual(recorder.device_name, "MacBook Pro Microphone")

    def test_single_channel_device_is_accepted_by_name(self):
        recorder = MicRecorder("MacBook Pro Mic", Path("unused.wav"), sd=FakeSoundDevice())
        self.assertEqual(recorder.device_index, 2)

    def test_output_only_device_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "Speakers"):
            MicRecorder("Speakers", Path("unused.wav"), sd=FakeSoundDevice())

    def test_missing_default_input_is_rejected(self):
        sd = FakeSoundDevice()
        sd.default = type("D", (), {"device": [-1, 1]})
        with self.assertRaises(ValueError):
            MicRecorder("default", Path("unused.wav"), sd=sd)


class AvailableInputsTests(unittest.TestCase):

    def test_lists_only_devices_that_can_record_and_marks_the_default(self):
        self.assertEqual(
            MicRecorder.available_inputs(sd=FakeSoundDevice()),
            [("BlackHole 2ch", False), ("MacBook Pro Microphone", True)],
        )


class FromEnvTests(unittest.TestCase):

    def test_unset_or_blank_means_no_recording(self):
        for environ in [{}, {"TRANSLATOR_MIC": ""}, {"TRANSLATOR_MIC": "  "}]:
            with self.subTest(environ=environ), tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / "session.mic.wav"
                recorder = MicRecorder.from_env(environ, path, sd=FakeSoundDevice())
                recorder.start()
                recorder.stop()
                self.assertIsNone(recorder.device_index)
                self.assertFalse(path.exists())

    def test_set_builds_a_recorder(self):
        recorder = MicRecorder.from_env(
            {"TRANSLATOR_MIC": "default"}, Path("unused.wav"), sd=FakeSoundDevice()
        )
        self.assertEqual(recorder.device_index, 2)


class RecordingTests(unittest.TestCase):

    def test_audio_delivered_before_stop_lands_in_the_wav(self):
        sd = FakeSoundDevice()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "session.mic.wav"
            recorder = MicRecorder("default", path, sample_rate=48000, sd=sd)
            recorder.start()
            block = np.full((480, 1), 0.5, dtype=np.float32)
            sd.stream.callback(block, 480, None, None)
            sd.stream.callback(block, 480, None, None)
            recorder.stop()

            with wave.open(str(path), "rb") as wav:
                self.assertEqual(wav.getnchannels(), 1)
                self.assertEqual(wav.getframerate(), 48000)
                self.assertEqual(wav.getnframes(), 960)
                samples = np.frombuffer(wav.readframes(960), dtype=np.int16)
            self.assertTrue(np.all(samples == int(0.5 * 32767)))


class SelectTests(unittest.TestCase):
    """Changing the mic mid-session must keep its WAV in step with the system audio."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()  # pylint: disable=consider-using-with
        self.path = Path(self.enterContext(tmp)) / "session.mic.wav"
        self.now = 0.0
        self.sd = FakeSoundDevice()

    def recorder(self, device):
        recorder = MicRecorder(device, self.path, sample_rate=1000, sd=self.sd,
                               clock=lambda: self.now)
        self.addCleanup(recorder.stop)
        recorder.start()
        return recorder

    def say(self, level, frames):
        self.sd.stream.callback(np.full((frames, 1), level, dtype=np.float32), frames, None, None)

    def samples(self):
        with wave.open(str(self.path), "rb") as wav:
            return np.frombuffer(wav.readframes(wav.getnframes()), dtype=np.int16)

    def test_turning_the_mic_on_late_pads_from_the_session_start(self):
        recorder = self.recorder(None)
        self.now = 3.0
        recorder.select(2)
        self.say(0.5, 100)
        recorder.stop()
        samples = self.samples()
        self.assertEqual(len(samples), 3100)
        self.assertFalse(samples[:3000].any())
        self.assertTrue(samples[3000:].all())

    def test_time_spent_off_is_silence_and_earlier_audio_is_kept(self):
        recorder = self.recorder("default")
        self.say(0.5, 1000)
        self.now = 1.0
        recorder.select(None)
        self.assertIsNone(recorder.device_index)
        self.now = 4.0
        recorder.select(0)
        self.say(0.5, 100)
        recorder.stop()
        samples = self.samples()
        self.assertEqual(len(samples), 4100)
        self.assertTrue(samples[:1000].all())
        self.assertFalse(samples[1000:4000].any())

    def test_a_mic_that_will_not_open_leaves_the_current_one_recording(self):
        recorder = self.recorder("default")
        stream = self.sd.stream

        def refuse(**_kwargs):
            raise RuntimeError("busy")

        self.sd.InputStream = refuse  # pylint: disable=invalid-name
        for index in [0, 1, 99]:
            with self.subTest(index=index), self.assertRaises(ValueError):
                recorder.select(index)
        self.assertEqual(recorder.device_index, 2)
        self.assertFalse(stream.closed)


if __name__ == "__main__":
    unittest.main()
