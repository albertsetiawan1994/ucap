"""Plays a stretch of a sound file (MP3 or WAV) with Windows' own player. Call from the GUI thread only."""
from __future__ import annotations

import ctypes

_ALIAS = "ucap_player"


def _mci(command: str) -> str | None:
    """The answer to a Windows media command, or None when it failed."""
    out = ctypes.create_unicode_buffer(256)
    return None if ctypes.windll.winmm.mciSendStringW(command, out, 255, None) else out.value


def play(path, start: float = 0.0, end: float | None = None, volume: int = 1000) -> bool:
    """False when Windows cannot play the file."""
    stop()
    if _mci(f'open "{path}" type mpegvideo alias {_ALIAS}') is None:
        return False
    _mci(f"set {_ALIAS} time format milliseconds")
    _mci(f"setaudio {_ALIAS} volume to {volume}")
    until = f" to {int(end * 1000)}" if end is not None else ""
    return _mci(f"play {_ALIAS} from {int(start * 1000)}{until}") is not None


def playing() -> bool:
    return _mci(f"status {_ALIAS} mode") == "playing"


def stop() -> None:
    """Also closes the file, so it can be deleted."""
    _mci(f"close {_ALIAS}")
