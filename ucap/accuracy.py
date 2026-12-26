"""How many words does each model get wrong on the user's own recordings? The user corrects what was heard; every
model then transcribes the same recordings and is compared with those corrections."""
from __future__ import annotations

import time
from datetime import datetime
from pathlib import Path

from . import gemini_client as gc
from . import storage
from .errors import UcapError
from .snippets import clean_output, split_words

NEEDED = 5  # corrected recordings before a comparison says anything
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


class Corrections:
    """accuracy.json: {recording file name: the text that was really said}."""

    def __init__(self, folder: Path | None = None, path: Path | None = None):
        self.folder = folder or storage.audio_dir()
        self.path = path or storage.data_dir() / "accuracy.json"
        data = storage._read_json(self.path, {})
        self.texts: dict[str, str] = data if isinstance(data, dict) else {}

    def files(self) -> list[Path]:
        return sorted(self.folder.glob("*.wav"), reverse=True)  # the name is the time: newest first

    def corrected(self) -> list[tuple[Path, str]]:
        return [(f, self.texts[f.name]) for f in self.files() if self.texts.get(f.name)]

    def save(self, file: Path, text: str) -> None:
        self.texts[file.name] = text.strip()
        storage._write_json(self.path, self.texts)

    @staticmethod
    def heard_then(file: Path, history: list[dict]) -> str:
        """What Ucap wrote for this recording: the first history entry within 90 s after it."""
        try:
            said = datetime.strptime(file.stem, "%Y%m%d-%H%M%S")
            after = [((datetime.strptime(h["time"], "%Y-%m-%d %H:%M:%S") - said).total_seconds(), h["text"])
                     for h in history]
        except ValueError:
            return ""
        return min(((d, t) for d, t in after if 0 <= d <= 90), default=(0, ""))[1]


def candidates(current: str, available: list[str]) -> list[str]:
    return list(dict.fromkeys([current, *(m for m in CANDIDATES if not available or m in available)]))


def _hear(pool, model: str, prompt: str, file: Path) -> tuple[str, float]:
    """(text, seconds) from this very model: no fallback, or the numbers would belong to another one."""
    for last_try in (False, True):
        start = time.monotonic()
        try:
            r = gc.transcribe(file.read_bytes(), pool, model, prompt, chain=())
            return clean_output(r["text"]), time.monotonic() - start
        except UcapError as err:
            wait = (pool.earliest_reset() or 0) - time.time() if err.code == "quota" else 0
            if last_try or not 0 < wait < 70:  # a per-minute limit is worth waiting for, a daily one is not
                raise
            time.sleep(wait + 1)


def compare(pool, models: list[str], items: list[tuple[Path, str]], language: str, dictionary: list[str],
            progress=lambda done, total: None, cancelled=lambda: False) -> list[dict]:
    """[{"model", "wrong": share of wrong words or None, "secs"}], best first."""
    prompt = gc.build_system_prompt(language, "casual", dictionary)
    out, done = [], 0
    for model in models:
        wrong = total = answered = 0
        spent = 0.0
        for file, truth in items:
            if cancelled():
                return []
            try:
                heard, secs = _hear(pool, model, prompt, file)
                bad, n = wrong_words(truth, heard)
                wrong, total, answered, spent = wrong + bad, total + n, answered + 1, spent + secs
            except (UcapError, OSError):
                pass
            done += 1
            progress(done, len(models) * len(items))
        # a model that failed on many recordings was measured on other sentences than the rest: not comparable
        ok = total and answered >= 0.8 * len(items)
        out.append({"model": model, "wrong": wrong / total if ok else None, "secs": spent / answered if answered else 0})
    return sorted(out, key=lambda r: (r["wrong"] is None, r["wrong"] or 0))
