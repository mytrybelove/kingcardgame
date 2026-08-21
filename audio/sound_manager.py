import os

from config import SOUNDS_DIR


class SoundManager:
    """Lazy-loaded sound cache with play/stop helpers."""

    SOUNDS = {
        "deal": "card_deal.mp3",
        "play": "card_play.mp3",
        "trick_win": "trick_win.mp3",
        "trick_lose": "loss_alert.mp3",
        "button": "ui_click.mp3",
        "shuffle": "card_shuffle.mp3",
    }

    def __init__(self, enabled: bool = True, volume: float = 0.7):
        self.enabled = enabled
        self.volume = volume
        self._cache: dict = {}
        self._loader = None

    def _get_loader(self):
        """Import Kivy SoundLoader once; return None if unavailable."""
        if self._loader is None:
            try:
                from kivy.core.audio import SoundLoader
                self._loader = SoundLoader
            except Exception:
                self._loader = False
        return self._loader if self._loader else None

    def play(self, name: str) -> None:
        """Play a named sound effect if enabled and the file exists."""
        if not self.enabled:
            return
        loader = self._get_loader()
        if loader is None:
            return

        if name not in self._cache:
            filename = self.SOUNDS.get(name)
            if not filename:
                return
            path = SOUNDS_DIR / filename
            self._cache[name] = loader.load(str(path)) if os.path.exists(path) else None

        sound = self._cache.get(name)
        if sound:
            sound.load()
            sound.volume = self.volume
            sound.play()

    def stop(self, name: str) -> None:
        """Stop a currently playing cached sound."""
        sound = self._cache.get(name)
        if sound:
            sound.stop()
