"""The running session's devices and language, as the live page sees and sets them."""

from audio_inputs import AudioInputs
from language import WHISPER_LANGUAGE_CODES, LanguageOption


class SessionControls:
    """Describes the current selections and applies changes to them.

    Holds no state of its own: the recorders and the language option are the
    truth, so what the page shows is what the session is using.
    """

    FIELDS = {"system", "mic", "language"}

    def __init__(self, system, mic, language: LanguageOption, *, sd=None) -> None:
        self._system = system
        self._mic = mic
        self._language = language
        self._inputs = AudioInputs(sd)

    def describe(self) -> dict:
        return {
            "devices": self._inputs.all(),
            "system": self._system.device_index,
            "mic": self._mic.device_index,
            "language": str(self._language),
            "languages": [LanguageOption.AUTO, *sorted(WHISPER_LANGUAGE_CODES)],
            "system_silent": self._system.is_silent,
        }

    def update(self, changes: dict) -> dict:
        """Apply `changes` and return the new description. Raises ValueError if refused."""
        if not isinstance(changes, dict) or set(changes) - self.FIELDS:
            raise ValueError(f"Expected an object with any of: {', '.join(sorted(self.FIELDS))}")
        # Check every type first, so a malformed request changes nothing.
        if "language" in changes and not isinstance(changes["language"], str):
            raise ValueError("language must be a string")
        for field in ("system", "mic"):
            if field in changes and not self._is_device(changes[field], optional=field == "mic"):
                raise ValueError(f"{field} must be a device id")

        if "language" in changes:
            self._language.select(changes["language"])
        if "system" in changes:
            self._system.select(changes["system"])
        if "mic" in changes:
            self._mic.select(changes["mic"])
        return self.describe()

    @staticmethod
    def _is_device(value, optional: bool) -> bool:
        if value is None:
            return optional
        return isinstance(value, int) and not isinstance(value, bool)
