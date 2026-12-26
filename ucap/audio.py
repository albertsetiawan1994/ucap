"""Microphone and speaker capture as mono int16, plus the mixing used for meetings."""
from __future__ import annotations

import ctypes
import io
import threading
import time
import wave
from ctypes import wintypes

import numpy as np

from .errors import UcapError

SAMPLE_RATE = 16000
MIN_SECONDS = 0.3
SILENCE_RMS = 70  # int16 RMS of the loudest 100 ms; below this the clip counts as silence (soft speech is ~100+)
TARGET_PEAK = 0.7 * 32767
MAX_GAIN = 8.0  # more than this mostly amplifies room noise


def to_wav(samples: np.ndarray, rate: int = SAMPLE_RATE) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(samples.astype(np.int16).tobytes())
    return buf.getvalue()


def normalize(samples: np.ndarray) -> np.ndarray:
    """Raise quiet recordings so soft words are not skipped; loud ones are left alone."""
    if samples.size == 0:
        return samples
    peak = float(np.percentile(np.abs(samples.astype(np.int32)), 99.9))  # ignores a single click
    gain = min(MAX_GAIN, TARGET_PEAK / peak) if peak > 0 else 1.0
    if gain <= 1.0:
        return samples
    return np.clip(samples.astype(np.float32) * gain, -32768, 32767).astype(np.int16)


def rms(samples: np.ndarray) -> float:
    if samples.size == 0:
        return 0.0
    return float(np.sqrt(np.mean(samples.astype(np.float64) ** 2)))


def is_usable(samples: np.ndarray, rate: int = SAMPLE_RATE) -> bool:
    """False for clips shorter than MIN_SECONDS or silent ones."""
    if samples.size < MIN_SECONDS * rate:
        return False
    # loudest 100 ms window, so a short phrase in a long pause still counts
    win = rate // 10
    n = samples.size // win
    if n == 0:
        return rms(samples) >= SILENCE_RMS
    blocks = samples[: n * win].astype(np.float64).reshape(n, win)
    return float(np.sqrt((blocks ** 2).mean(axis=1)).max()) >= SILENCE_RMS


class Resampler:
    """Streaming (n, channels) int16 at `rate` -> mono int16 at `target`.

    Low-pass first: without it everything above half the target rate (s, f, t sounds) folds back as noise."""

    TAPS = 63

    def __init__(self, rate: int, target: int):
        self._step = rate / target
        n = np.arange(self.TAPS) - self.TAPS // 2
        cut = 0.46 * min(1.0, target / rate)
        h = np.sinc(2 * cut * n) * np.hamming(self.TAPS)
        self._h = h / h.sum()
        self._tail = np.zeros(self.TAPS - 1)
        self._carry, self._pos = np.zeros(0), 0.0  # filtered samples not used yet, position of the next output

    def __call__(self, data: np.ndarray) -> np.ndarray:
        mono = data.astype(np.float64).mean(axis=1) if data.ndim == 2 else data.astype(np.float64)
        if mono.size == 0:
            return np.zeros(0, dtype=np.int16)
        x = np.concatenate([self._tail, mono])
        self._tail = x[-(self.TAPS - 1):]
        y = np.concatenate([self._carry, np.convolve(x, self._h, "valid")])
        at = np.arange(self._pos, y.size - 1, self._step)
        out = np.interp(at, np.arange(y.size), y)
        nxt = at[-1] + self._step if at.size else self._pos
        used = min(int(nxt), y.size)
        self._carry, self._pos = y[used:], nxt - used
        return np.clip(np.rint(out), -32768, 32767).astype(np.int16)


class Mixer:
    """Joins the microphone and the speaker track in 100 ms blocks and raises quiet voices.

    The microphone is raised only while the speakers are silent. Otherwise the echo of online participants in
    the microphone would be raised too, and their words would be heard twice."""

    DECAY = 0.999  # per block: the remembered loudness halves in about a minute

    def __init__(self):
        self._peak = [0.0, 0.0]  # recent loudness of the voice in the microphone / in the speakers
        self._gain = [1.0, 1.0]

    def _target(self, i: int, block: np.ndarray, level: float, voice: bool) -> float:
        self._peak[i] *= self.DECAY
        if voice and level >= SILENCE_RMS:
            self._peak[i] = max(self._peak[i], float(np.percentile(np.abs(block), 99)))
        return min(MAX_GAIN, max(1.0, TARGET_PEAK / self._peak[i])) if self._peak[i] else 1.0

    def __call__(self, mic: np.ndarray, spk: np.ndarray, block: int) -> tuple[np.ndarray, np.ndarray]:
        """(mixed int16, levels) for equally long tracks of whole blocks; levels[k] = (mic, speaker) RMS."""
        n = mic.size // block
        a = mic[:n * block].astype(np.float64).reshape(n, block)
        b = spk[:n * block].astype(np.float64).reshape(n, block)
        levels = np.sqrt(np.stack([(a ** 2).mean(axis=1), (b ** 2).mean(axis=1)], axis=1)) if n else np.zeros((0, 2))
        out = np.empty((n, block))
        for k in range(n):
            quiet = levels[k, 1] < SILENCE_RMS
            want = [self._target(0, a[k], levels[k, 0], quiet), self._target(1, b[k], levels[k, 1], True)]
            if not quiet:
                want[0] = 1.0
            ramps = [np.linspace(g, w, block) for g, w in zip(self._gain, want)]  # no clicks when the gain changes
            out[k] = a[k] * ramps[0] + b[k] * ramps[1]
            self._gain = want
        return np.clip(out.reshape(-1), -32768, 32767).astype(np.int16), np.minimum(levels, 65535).astype(np.uint16)


class LoopbackRecorder:
    """What the speakers play (WASAPI loopback, via PyAudioWPatch). Silent stretches are padded with zeros
    because loopback delivers no frames while nothing plays, which would otherwise shift later audio earlier."""

    def __init__(self, target: int = SAMPLE_RATE):
        self._pa = self._stream = None
        self._chunks: list[np.ndarray] = []
        self._lock = threading.Lock()
        self._target = target
        self._rate, self._channels, self._t0, self._count = SAMPLE_RATE, 2, 0.0, 0
        self._resample = None

    def start(self) -> None:
        import pyaudiowpatch as pa
        self._pa = pa.PyAudio()
        try:
            dev = self._pa.get_default_wasapi_loopback()
            self._rate, self._channels = int(dev["defaultSampleRate"]), int(dev["maxInputChannels"])
            self._resample = Resampler(self._rate, self._target)
            self._t0, self._count = time.monotonic(), 0

            def on_audio(in_data, frame_count, time_info, status):
                block = np.frombuffer(in_data, dtype=np.int16).reshape(-1, self._channels)
                with self._lock:
                    self._fill_gap(len(block))
                    self._chunks.append(block.copy())
                    self._count += len(block)
                return None, pa.paContinue

            self._stream = self._pa.open(format=pa.paInt16, channels=self._channels, rate=self._rate, input=True,
                                         input_device_index=dev["index"], stream_callback=on_audio)
        except Exception:
            self.stop()
            raise

    def _fill_gap(self, arriving: int = 0) -> None:
        """More than 200 ms of nothing played: silence, so that later sound keeps its place."""
        gap = int((time.monotonic() - self._t0) * self._rate) - self._count - arriving
        if gap > 60 * self._rate:  # the PC slept: go on from here instead of adding hours of silence
            self._t0 += gap / self._rate
        elif gap > self._rate // 5:
            self._chunks.append(np.zeros((gap, self._channels), dtype=np.int16))
            self._count += gap

    def drain(self) -> np.ndarray:
        """Audio since the last drain as mono int16 at the target rate, ending at the current moment."""
        with self._lock:
            if self._stream is not None:  # a trailing silence too, so this stretch lines up with the microphone
                self._fill_gap()
            data = np.concatenate(self._chunks) if self._chunks else np.zeros((0, self._channels), dtype=np.int16)
            self._chunks = []
        return self._resample(data) if self._resample else np.zeros(0, dtype=np.int16)

    def stop(self) -> None:
        try:
            if self._stream is not None:
                self._stream.stop_stream()
                self._stream.close()
        except Exception:
            pass
        try:
            if self._pa is not None:
                self._pa.terminate()
        except Exception:
            pass
        self._stream = self._pa = None


class _OutCaps(ctypes.Structure):  # WAVEOUTCAPSW
    _fields_ = [("wMid", wintypes.WORD), ("wPid", wintypes.WORD), ("vDriverVersion", wintypes.UINT),
                ("szPname", wintypes.WCHAR * 32), ("dwFormats", wintypes.DWORD), ("wChannels", wintypes.WORD),
                ("wReserved1", wintypes.WORD), ("dwSupport", wintypes.DWORD)]


def default_output() -> str:
    """Name of the playback device Windows uses now; it changes when a headset is plugged in or removed."""
    winmm, dev, flags, caps = ctypes.WinDLL("winmm"), wintypes.DWORD(), wintypes.DWORD(), _OutCaps()
    winmm.waveOutMessage.argtypes = [ctypes.c_void_p, wintypes.UINT, ctypes.c_void_p, ctypes.c_void_p]
    winmm.waveOutGetDevCapsW.argtypes = [ctypes.c_size_t, ctypes.c_void_p, wintypes.UINT]
    preferred_get, mapper = 0x2015, 0xFFFFFFFF  # DRVM_MAPPER_PREFERRED_GET, WAVE_MAPPER
    if winmm.waveOutMessage(mapper, preferred_get, ctypes.byref(dev), ctypes.byref(flags)) \
            or winmm.waveOutGetDevCapsW(dev.value, ctypes.byref(caps), ctypes.sizeof(caps)):
        return ""
    return caps.szPname


def _windows_default_input(sd) -> int | None:
    """The MME "Sound Mapper". Windows sends whatever microphone is the default through it, also after a change;
    PortAudio's own default is the one that was there when Ucap started."""
    mme = next((h for h in sd.query_hostapis() if "MME" in h["name"]), None)
    first = next(iter(mme["devices"]), None) if mme else None
    d = sd.query_devices(first) if first is not None else {"name": "", "max_input_channels": 0}
    return first if "mapper" in d["name"].lower() and d["max_input_channels"] else None


def list_input_devices() -> list[tuple[int, str]]:
    try:
        import sounddevice as sd
        hostapis = sd.query_hostapis()
        mme = next((i for i, h in enumerate(hostapis) if "MME" in h["name"]), None)
        out = []
        for i, d in enumerate(sd.query_devices()):
            if d["max_input_channels"] > 0 and (mme is None or d["hostapi"] == mme) and "Sound Mapper" not in d["name"]:
                out.append((i, d["name"]))
        return out
    except Exception:
        return []


class Recorder:
    def __init__(self):
        self._chunks: list[np.ndarray] = []
        self._stream = None
        self._lock = threading.Lock()
        self.level = 0.0  # 0..1 for the waveform

    def start(self, device: int | None = None, rate: int = SAMPLE_RATE) -> None:
        import sounddevice as sd
        self._chunks = []
        self.level = 0.0
        try:
            if device is None:
                device = _windows_default_input(sd)
            self._stream = sd.InputStream(samplerate=rate, channels=1, dtype="int16",
                                          device=device, callback=self._on_audio, blocksize=800)
            self._stream.start()
        except Exception as exc:
            self._stream = None
            msg = str(exc).lower()
            if "invalid device" in msg or "no default" in msg or "invalid number of channels" in msg:
                raise UcapError("no_mic", str(exc)) from exc
            raise UcapError("mic_busy", str(exc)) from exc

    def _on_audio(self, indata, frames, time_info, status):
        block = indata[:, 0].copy()
        with self._lock:
            self._chunks.append(block)
        self.level = min(1.0, rms(block) / 3000.0)

    def drain(self) -> np.ndarray:
        """Everything captured so far; recording continues (used to cut long meetings into chunks)."""
        with self._lock:
            data = np.concatenate(self._chunks) if self._chunks else np.zeros(0, dtype=np.int16)
            self._chunks = []
        return data

    def stop(self) -> np.ndarray:
        if self._stream is not None:
            try:
                self._stream.stop()
                self._stream.close()
            except Exception:
                pass
            self._stream = None
        data = self.drain()
        self.level = 0.0
        return data

    @property
    def active(self) -> bool:
        return self._stream is not None
