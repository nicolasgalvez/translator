"""Capture of system audio to the session WAV, with a check that any is arriving.

The input is a loopback device such as BlackHole. When the Mac's output does not
feed it, reads still succeed and return zeros, so the recording looks healthy
and is empty. `is_silent` exists to make that visible while it can be fixed.
"""

import threading
import time
import wave
from pathlib import Path

import numpy as np

from audio_inputs import AudioInputs


class SystemCapture:  # pylint: disable=too-many-instance-attributes
    """Reads one input device at a time into a 16-bit mono WAV.

    `select` changes the device mid-session: the file and the reader thread carry
    on, only the stream behind them is replaced.

    Raises ValueError at construction when no input matches `device`.
    """

    CHUNK_SECONDS = 0.25  # small reads keep live silence detection responsive
    SILENCE_SECONDS = 15  # how long without a sound before it is worth a warning
    AUDIBLE = 1 / 32767   # the quietest sample a 16-bit WAV can hold

    # pylint: disable-next=too-many-arguments
    def __init__(self, device: str, path: Path, sample_rate: int = 48000, *,
                 on_chunk=None, sd=None, clock=time.monotonic) -> None:
        if sd is None:
            import sounddevice as sd  # pylint: disable=import-outside-toplevel
        self._sd = sd
        self._inputs = AudioInputs(sd)
        self._on_chunk = on_chunk
        self._clock = clock
        self._frames = int(sample_rate * self.CHUNK_SECONDS)
        self.path = Path(path)
        self.sample_rate = sample_rate
        self.device_index = self._find(device)
        self._stream = None
        self._next_stream = None  # opened by select(), adopted by the reader
        self._lock = threading.Lock()
        self._wav = None
        self._last_sound = clock()

    @property
    def device_name(self) -> str:
        return self._inputs.name(self.device_index)

    @property
    def is_silent(self) -> bool:
        """True once nothing audible has arrived for SILENCE_SECONDS."""
        return self._clock() - self._last_sound >= self.SILENCE_SECONDS

    def open(self) -> None:
        """Open the device and the WAV. Call once, before reading."""
        self._stream = self._open_stream(self.device_index)
        self._wav = wave.open(str(self.path), "wb")  # pylint: disable=consider-using-with
        self._wav.setnchannels(1)
        self._wav.setsampwidth(2)  # 16-bit
        self._wav.setframerate(self.sample_rate)
        self._last_sound = self._clock()

    def close(self) -> None:
        """Release the device and finalize the WAV. The reader must have stopped."""
        for stream in (self._stream, self._next_stream):
            if stream is not None:
                stream.close()
        self._stream = self._next_stream = None
        if self._wav is not None:
            self._wav.close()
            self._wav = None

    def select(self, index: int) -> None:
        """Switch to input `index`. Raises ValueError, changing nothing, if it won't open."""
        with self._lock:
            if index == self.device_index:
                return
            stream = self._open_stream(index)
            if self._next_stream is not None:
                self._next_stream.close()
            self._next_stream = stream
            self.device_index = index
            self._last_sound = self._clock()  # the new device gets its own grace period

    def run(self) -> None:
        """Read until the process ends. Meant for a daemon thread."""
        while True:
            try:
                self.read_once()
            # A failed read must not end the capture thread; pause so a dead
            # device does not spin it.
            except Exception as e:  # pylint: disable=broad-exception-caught
                print(f"Audio capture error: {e}", flush=True)
                time.sleep(self.CHUNK_SECONDS)

    def read_once(self) -> None:
        """Save one chunk and hand it to `on_chunk`."""
        self._adopt_next_stream()
        audio, overflowed = self._stream.read(self._frames)
        if overflowed:
            print("Warning: audio buffer overflowed", flush=True)
        audio = audio.flatten()
        if np.abs(audio).max(initial=0) >= self.AUDIBLE:
            self._last_sound = self._clock()
        self._wav.writeframes((audio * 32767).astype(np.int16).tobytes())
        if self._on_chunk:
            self._on_chunk(audio)

    def _adopt_next_stream(self) -> None:
        # Only the reader closes the stream it reads: closing it from select()
        # would pull it out from under a blocking read.
        with self._lock:
            stream, self._next_stream = self._next_stream, None
        if stream is not None:
            old, self._stream = self._stream, stream
            old.close()

    def _open_stream(self, index: int):
        name = self._inputs.name(index)
        try:
            stream = self._sd.InputStream(
                samplerate=self.sample_rate, channels=1, dtype="float32", device=index,
            )
            stream.start()
        # PortAudio's own error type is not importable without PortAudio.
        except Exception as exc:
            raise ValueError(f"Could not open {name}: {exc}") from exc
        return stream

    def _find(self, name: str) -> int:
        for device in self._inputs.all():
            if name in device["name"]:
                return device["id"]
        raise ValueError(f"Could not find {name!r} input device")
