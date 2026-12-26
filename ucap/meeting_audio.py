"""One meeting's sound on disk: audio.mp3 plus levels.bin (how loud the microphone and the speakers were).

Written every second while recording, so a crash or power loss costs at most the last second. Without the Windows
MP3 encoder the sound is kept as audio.wav instead.
"""
from __future__ import annotations

import wave
from pathlib import Path

import numpy as np

from . import mp3
from .audio import SAMPLE_RATE, SILENCE_RMS, to_wav

BLOCK_SECONDS = 0.1  # one pair of levels (microphone, speakers) per block
_WAV_HEADER = 44


class MeetingAudio:
    def __init__(self, folder: Path):
        self.folder = Path(folder)
        self.is_wav = (self.folder / "audio.wav").exists()
        self._encoder = self._out = self._levels = None

    @property
    def path(self) -> Path:
        return self.folder / ("audio.wav" if self.is_wav else "audio.mp3")

    @property
    def rate(self) -> int:
        return SAMPLE_RATE if self.is_wav else mp3.RATE

    @property
    def mime(self) -> str:
        return "audio/wav" if self.is_wav else "audio/mp3"

    @property
    def max_request_seconds(self) -> int:
        """Longest sound for one request: speakers are told apart up to 15 min; WAV must also fit Gemini's 20 MB."""
        return 420 if self.is_wav else 880

    # ---- recording ----
    def open(self) -> None:
        self.folder.mkdir(parents=True, exist_ok=True)
        try:
            self._encoder = mp3.Encoder()
        except OSError:
            self.is_wav = True
        if self.is_wav:
            self._out = wave.open(str(self.path), "wb")
            self._out.setnchannels(1)
            self._out.setsampwidth(2)
            self._out.setframerate(self.rate)
        else:
            self._out = open(self.path, "wb")
        self._levels = open(self.folder / "levels.bin", "wb")

    def write(self, samples: np.ndarray, levels: np.ndarray, last: bool = False) -> None:
        if self.is_wav:
            self._out.writeframes(samples.tobytes())  # also updates the length in the header
        else:
            self._out.write(self._encoder.encode(samples, last))
            self._out.flush()
        self._levels.write(levels.astype("<u2").tobytes())
        self._levels.flush()

    def close(self) -> None:
        for f in (self._out, self._levels, self._encoder):
            if f is not None:
                f.close()
        self._out = self._levels = self._encoder = None

    # ---- reading (also while recording) ----
    @property
    def exists(self) -> bool:
        return self.path.exists()

    @property
    def seconds(self) -> float:
        try:
            return self.seconds_of(self.path.stat().st_size - (_WAV_HEADER if self.is_wav else 0))
        except OSError:
            return 0.0

    def seconds_of(self, size: int | bytes) -> float:
        n = size if isinstance(size, int) else len(size)
        return max(0, n) / (2 * SAMPLE_RATE) if self.is_wav else max(0, n) // mp3.FRAME_BYTES * mp3.FRAME_SECONDS

    def clip(self, start: float, end: float) -> bytes:
        """Raw sound between two moments; clips can be joined and passed to `pack`."""
        if self.is_wav:
            a, b = (_WAV_HEADER + 2 * int(max(0.0, t) * SAMPLE_RATE) for t in (start, end))
        else:
            a, b = (mp3.FRAME_BYTES * int(max(0.0, t) / mp3.FRAME_SECONDS) for t in (start, end))
        with open(self.path, "rb") as f:
            f.seek(a)
            return f.read(max(0, b - a))

    def silence(self, seconds: float) -> bytes:
        samples = np.zeros(int(seconds * self.rate), dtype=np.int16)
        if self.is_wav:
            return samples.tobytes()
        enc = mp3.Encoder()
        try:
            return enc.encode(samples, last=True)
        finally:
            enc.close()

    def pack(self, clips: list[bytes]) -> bytes:
        """A file Gemini and Windows can play, made from raw clips."""
        data = b"".join(clips)
        return to_wav(np.frombuffer(data, dtype="<i2")) if self.is_wav else data

    def levels(self, start: float, end: float) -> np.ndarray:
        """(n, 2) loudness of the microphone and the speakers, one row per 100 ms."""
        a, b = (max(0, int(t / BLOCK_SECONDS)) for t in (start, end))
        try:
            data = np.fromfile(self.folder / "levels.bin", dtype="<u2", count=2 * max(0, b - a), offset=4 * a)
        except (OSError, ValueError):
            data = np.zeros(0, dtype="<u2")
        return data[:data.size // 2 * 2].reshape(-1, 2)

    def is_silent(self, start: float, end: float) -> bool:
        """Nothing at all was heard. Noise does not count as silence: somebody may speak softly in it."""
        return int(self.levels(start, end).max(initial=0)) < SILENCE_RMS

    def speech_seconds(self, start: float, end: float) -> float:
        """Roughly how long somebody talks in this stretch: blocks clearly above the background noise. An estimate
        that misses soft speech, so only good for spotting transcripts that are too short."""
        loud = self.levels(start, end).max(axis=1, initial=0).astype(float)
        if not loud.size:
            return 0.0
        return float((loud >= max(SILENCE_RMS, 2.5 * np.percentile(loud, 10))).sum()) * BLOCK_SECONDS

    def quiet_moment(self, start: float, end: float) -> float:
        """The best place to cut between two moments: the middle of the quietest half second."""
        loud = self.levels(start, end).max(axis=1, initial=0).astype(float)
        if loud.size < 5:
            return end
        return start + (int(np.argmin(np.convolve(loud, np.ones(5), "valid"))) + 2.5) * BLOCK_SECONDS

    def delete(self) -> None:
        for name in ("audio.mp3", "audio.wav", "levels.bin"):
            (self.folder / name).unlink(missing_ok=True)
