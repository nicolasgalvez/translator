"""Record-only capture of a microphone alongside the live session.

The live loop transcribes system audio. The mic is a different job: it is kept
as a record of the session, written to its own WAV, and not transcribed live.
"""

import queue
import threading
import time
import wave
from pathlib import Path

import numpy as np

from audio_inputs import AudioInputs


class MicRecorder:  # pylint: disable=too-many-instance-attributes
    """Records one input device to a 16-bit mono WAV until stopped.

    `default` means the system's current default input, so whichever mic is
    selected in System Settings is the one recorded. Any other value matches the
    first input device whose name contains it. None means off, which `select` can
    change while the session runs.

    The WAV starts when the session does: time spent with the mic off is written
    as silence, so an offset in it is the same moment in the system recording.

    Raises ValueError at construction when the device cannot be found, so a bad
    name fails at startup instead of after the session has begun.
    """

    DEFAULT = "default"
    ENV_VAR = "TRANSLATOR_MIC"

    def __init__(self, device: str | None, path: Path, sample_rate: int = 48000,
                 sd=None, clock=time.monotonic) -> None:
        if sd is None:
            # Imported here so the module loads, and tests run, without PortAudio.
            import sounddevice as sd  # pylint: disable=import-outside-toplevel
        self._sd = sd
        self._clock = clock
        self._inputs = AudioInputs(sd)
        self._lock = threading.Lock()
        self._started_at = clock()
        self.path = Path(path)
        self.sample_rate = sample_rate
        self.device_index = None if device is None else self._resolve(device)
        # Audio to append, or an int: the frame to pad up to before what follows it.
        self._chunks: queue.Queue[np.ndarray | int | None] = queue.Queue()
        self._stream = None
        self._writer_thread: threading.Thread | None = None

    @classmethod
    def from_env(cls, environ, path: Path, **kwargs) -> "MicRecorder":
        """Build from an environment mapping. Absent or blank means off."""
        device = (environ.get(cls.ENV_VAR) or "").strip()
        return cls(device or None, path, **kwargs)

    @classmethod
    def available_inputs(cls, sd=None) -> list[tuple[str, bool]]:
        """Every device that can record, as (name, is_system_default) pairs."""
        if sd is None:
            import sounddevice as sd  # pylint: disable=import-outside-toplevel
        default_index = sd.default.device[0]
        return [
            (info["name"], index == default_index)
            for index, info in enumerate(sd.query_devices())
            if info["max_input_channels"] >= 1
        ]

    @property
    def device_name(self) -> str | None:
        return None if self.device_index is None else self._inputs.name(self.device_index)

    def start(self) -> None:
        """Mark the session start and, unless the mic is off, begin writing to `path`."""
        self._started_at = self._clock()
        if self.device_index is not None:
            self._record(self._new_stream(self.device_index))

    def select(self, index: int | None) -> None:
        """Switch to input `index`, or None for off.

        Raises ValueError, leaving the current mic recording, if it won't open.
        """
        with self._lock:
            if index == self.device_index:
                return
            stream = None if index is None else self._new_stream(index)
            self._close_stream()
            self.device_index = None
            if stream is not None:
                self._chunks.put(int((self._clock() - self._started_at) * self.sample_rate))
                self._record(stream)
                self.device_index = index

    def stop(self) -> None:
        """Close the device, flush what is queued, and finalize the WAV."""
        with self._lock:
            self._close_stream()
        if self._writer_thread is not None:
            self._chunks.put(None)
            self._writer_thread.join()
            self._writer_thread = None

    def _new_stream(self, index: int):
        name = self._inputs.name(index)
        try:
            return self._sd.InputStream(
                samplerate=self.sample_rate, channels=1, dtype="float32",
                device=index, callback=self._on_audio,
            )
        # PortAudio's own error type is not importable without PortAudio.
        except Exception as exc:
            raise ValueError(f"Could not open {name}: {exc}") from exc

    def _record(self, stream) -> None:
        # The writer starts with the first mic used, so a session without one
        # leaves no empty WAV behind.
        if self._writer_thread is None:
            self._writer_thread = threading.Thread(target=self._write_loop, daemon=True)
            self._writer_thread.start()
        try:
            stream.start()
        except Exception as exc:
            stream.close()
            raise ValueError(f"Could not start the mic: {exc}") from exc
        self._stream = stream

    def _close_stream(self) -> None:
        if self._stream is not None:
            self._stream.stop()
            self._stream.close()
            self._stream = None

    def _on_audio(self, indata, _frames, _time, status) -> None:
        # Runs on the PortAudio thread: hand off a copy and return, no file I/O here.
        if status:
            print(f"Mic recorder: {status}", flush=True)
        self._chunks.put(indata[:, 0].copy())

    def _write_loop(self) -> None:
        wav = wave.open(str(self.path), "wb")  # pylint: disable=consider-using-with
        try:
            wav.setnchannels(1)
            wav.setsampwidth(2)  # 16-bit
            wav.setframerate(self.sample_rate)
            while (chunk := self._chunks.get()) is not None:
                if isinstance(chunk, int):
                    self._pad(wav, chunk)
                    continue
                pcm = (np.clip(chunk, -1.0, 1.0) * 32767).astype(np.int16)
                wav.writeframes(pcm.tobytes())
        finally:
            wav.close()

    def _pad(self, wav, until: int) -> None:
        """Write silence up to frame `until`, a second at a time."""
        while (missing := until - wav.tell()) > 0:
            wav.writeframes(bytes(2 * min(missing, self.sample_rate)))

    def _resolve(self, device: str) -> int:
        if device.lower() == self.DEFAULT:
            index = self._sd.default.device[0]
            if index is None or index < 0:
                raise ValueError("No default input device is set")
            return index
        for index, info in enumerate(self._sd.query_devices()):
            if device in info["name"] and info["max_input_channels"] >= 1:
                return index
        raise ValueError(f"Could not find mic input device {device!r}")


if __name__ == "__main__":
    for input_name, is_default in MicRecorder.available_inputs():
        print(f"{'*' if is_default else ' '} {input_name}")
    print("\n* = system default (what bare --mic records)")
