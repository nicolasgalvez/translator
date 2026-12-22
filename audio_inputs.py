"""The input devices this machine offers, for the recorders and the page to choose from.

PortAudio numbers devices once, when it initializes. An index therefore names the
same device for the life of the process, and a device plugged in later is not
listed until the app restarts.
"""


class AudioInputs:
    """Lists the devices that can record and validates a choice among them."""

    def __init__(self, sd=None) -> None:
        if sd is None:
            # Imported here so the module loads, and tests run, without PortAudio.
            import sounddevice as sd  # pylint: disable=import-outside-toplevel
        self._sd = sd

    def all(self) -> list[dict]:
        """Every device with an input channel, as {"id": index, "name": name}."""
        return [
            {"id": index, "name": info["name"]}
            for index, info in enumerate(self._sd.query_devices())
            if info["max_input_channels"] >= 1
        ]

    def name(self, index: int) -> str:
        """The name of input `index`. Raises ValueError when it is not an input."""
        for device in self.all():
            if device["id"] == index:
                return device["name"]
        raise ValueError(f"No input device with id {index!r}")
