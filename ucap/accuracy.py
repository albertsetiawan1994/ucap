"""What the user corrected teaches Ucap: corrected recordings go along with every dictation as examples of this voice,
these words and this spelling. The same corrections show how many words each model gets wrong."""
from __future__ import annotations

import time
import wave
from datetime import datetime
from functools import lru_cache
from pathlib import Path

import numpy as np

from . import dictation, hokkien, mp3, storage
from . import gemini_client as gc
from .errors import UcapError
from .snippets import clean_output, split_words

NEEDED = 5  # corrected recordings before they are used: with one to three examples a model can do worse than with none
EXAMPLES = 8  # published tests with other speech models: the gain levels off at 6 to 10 examples ...
EXAMPLE_SECONDS = 60.0  # ... and most of it comes from the first 30 seconds
CANDIDATES = ("gemini-3.5-flash-lite", "gemini-3.6-flash", "gemini-3.8-flash")


def wrong_words(truth: str, heard: str) -> tuple[int, int]:
    """(words to change, add or remove to get from `heard` to `truth`, words in `truth`)."""
    a, b = split_words(truth.casefold()), split_words(heard.casefold())
    row = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        diag, row[0] = row[0], i
        for j, y in enumerate(b, 1):
            diag, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, diag + (x != y))
    return row[-1], len(a)


@lru_cache(maxsize=64)  # a recording never changes
def _sound(path: str) -> tuple[bytes, str, float]:
    """(sound, mime type, seconds) of a recording, as MP3 because it is sent again and again: 1/5 of the upload."""
    with wave.open(path, "rb") as w:
        rate, samples = w.getframerate(), np.frombuffer(w.readframes(w.getnframes()), dtype="<i2")
    try:
        encoder = mp3.Encoder()
    except OSError:  # Windows without the MP3 encoder
        return Path(path).read_bytes(), "audio/wav", samples.size / rate
    try:
        # exact for a whole recording; the streaming Resampler blurs s, f and ch sounds on the way from 16 to 24 kHz
        n = samples.size * mp3.RATE // rate
        full = np.fft.irfft(np.fft.rfft(samples), n) * n / samples.size
        full = np.clip(np.rint(full), -32768, 32767).astype(np.int16)
        return encoder.encode(full, last=True), "audio/mp3", samples.size / rate
    finally:
        encoder.close()


def _belong(file: Path, entry: dict) -> float | None:
    """Seconds from a recording to a history entry that can be its text; None when it cannot."""
    try:
        secs = (datetime.strptime(entry["time"], "%Y-%m-%d %H:%M:%S")
                - datetime.strptime(file.stem, "%Y%m%d-%H%M%S")).total_seconds()
    except ValueError:
        return None
    return secs if 0 <= secs <= 90 else None


class Corrections:
    """accuracy.json: {recording file name: {"text": what was really said, "wrong": words Ucap got wrong}}."""

    def __init__(self, folder: Path | None = None, path: Path | None = None):
        self.folder = folder or storage.audio_dir()
        self.path = path or storage.data_dir() / "accuracy.json"
        data = storage._read_json(self.path, {})
        self.items: dict[str, dict] = {k: v if isinstance(v, dict) else {"text": v, "wrong": 0}  # 1.4.0: text only
                                       for k, v in data.items()} if isinstance(data, dict) else {}

    def text(self, file: Path) -> str:
        return self.items.get(file.name, {}).get("text", "")

    def files(self) -> list[Path]:
        return sorted(self.folder.glob("*.wav"), reverse=True)  # the name is the time: newest first

    def corrected(self) -> list[tuple[Path, str]]:
        return [(f, self.text(f)) for f in self.files() if self.text(f)]

    def save(self, file: Path, text: str, heard: str = "") -> None:
        """`heard` = what Ucap wrote at the time, "" when unknown. An empty text takes the correction back."""
        text, before = text.strip(), self.items.pop(file.name, {})
        if text:
            wrong = wrong_words(text, heard)[0] if heard else before.get("wrong", 0)
            self.items[file.name] = {"text": text, "wrong": wrong}
        storage._write_json(self.path, self.items)

    def examples(self, without: Path | None = None) -> list[tuple[bytes, str, str]]:
        """(sound, mime type, what was said) of the recordings that teach most: those Ucap got most wrong, then the
        newest. `without` = the recording being tested, which must not see its own answer."""
        ranked = sorted(self.corrected(), key=lambda x: -self.items[x[0].name].get("wrong", 0))
        out, total = [], 0.0
        for file, text in ranked if len(ranked) >= NEEDED else []:
            if file == without:
                continue
            try:
                sound, mime, secs = _sound(str(file))
            except (OSError, EOFError, wave.Error):
                continue
            if total + secs <= EXAMPLE_SECONDS:
                out.append((sound, mime, text))
                total += secs
            if len(out) == EXAMPLES:
                break
        return out

    @staticmethod
    def heard_then(file: Path, history: list[dict]) -> str:
        """What Ucap wrote for this recording: the first history entry within 90 s after it."""
        after = [(secs, h["text"]) for h in history if (secs := _belong(file, h)) is not None]
        return min(after, default=(0, ""))[1]

    def recording_of(self, entry: dict) -> Path | None:
        """The recording behind a history entry: the last one made within 90 s before it."""
        return next((f for f in self.files() if _belong(f, entry) is not None), None)


def candidates(current: str, available: list[str]) -> list[str]:
    return list(dict.fromkeys([current, *(m for m in CANDIDATES if not available or m in available)]))


def _hear(pool, model: str, prompt: str, file: Path, language: str = "auto", **how) -> tuple[str, float]:
    """(text, seconds) from this very model: no fallback, or the numbers would belong to another one."""
    for last_try in (False, True):
        start = time.monotonic()
        try:
            r = dictation.dictate(file.read_bytes(), pool, model, prompt, language=language, chain=(), **how)
            return hokkien.plain(clean_output(r["text"]), language), time.monotonic() - start
        except UcapError as err:
            wait = (pool.earliest_reset() or 0) - time.time() if err.code == "quota" else 0
            if last_try or not 0 < wait < 70:  # a per-minute limit is worth waiting for, a daily one is not
                raise
            time.sleep(wait + 1)


def compare(pool, models: list[str], data: Corrections, language: str, dictionary: list[str], available=(),
            progress=lambda done, total: None, cancelled=lambda: False) -> list[dict]:
    """[{"model", "twice", "wrong": share of wrong words or None, "secs"}], best first: every model alone, and the
    first one also with the second listener (see dictation.py)."""
    prompt = gc.build_system_prompt(language, "casual", dictionary)
    items, runs = data.corrected(), [*((m, False) for m in models), (models[0], True)]
    out, done = [], 0
    for model, twice in runs:
        wrong = total = answered = 0
        spent = 0.0
        for file, truth in items:
            if cancelled():
                return []
            try:
                heard, secs = _hear(pool, model, prompt, file, language, available=available, names=dictionary,
                                    examples=data.examples(without=file), twice=twice)
                bad, n = wrong_words(truth, heard)
                wrong, total, answered, spent = wrong + bad, total + n, answered + 1, spent + secs
            except (UcapError, OSError):
                pass
            done += 1
            progress(done, len(runs) * len(items))
        # a model that failed on many recordings was measured on other sentences than the rest: not comparable
        ok = total and answered >= 0.8 * len(items)
        out.append({"model": model, "twice": twice, "wrong": wrong / total if ok else None,
                    "secs": spent / answered if answered else 0})
    return sorted(out, key=lambda r: (r["wrong"] is None, r["wrong"] or 0))
