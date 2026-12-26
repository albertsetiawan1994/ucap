"""Who is who in a meeting: the user's own voice, voice samples that carry a speaker from one stretch of the recording
to the next, and voices the user chose to remember for later meetings."""
from __future__ import annotations

import time
import uuid
from collections import Counter
from pathlib import Path

from . import storage
from .audio import SILENCE_RMS

ME = "ME"            # the person at this PC, in an online meeting
MAX_SAMPLES = 7      # Google tells 8 voices apart, so one new voice still fits
SAMPLE_SECONDS = 8.0
MIN_SAMPLE_SECONDS = 2.0


def talk_time(turns) -> Counter:
    out: Counter = Counter()
    for s, e, who, *_ in turns:
        out[who] += e - s
    return out


def best_moment(turns, who: str) -> tuple[float, float] | None:
    """The longest uninterrupted stretch of one voice, at most SAMPLE_SECONDS."""
    s, e = max(((t[0], t[1]) for t in turns if t[2] == who), key=lambda x: x[1] - x[0], default=(0.0, 0.0))
    return (s, min(e, s + SAMPLE_SECONDS)) if e - s >= MIN_SAMPLE_SECONDS else None


def samples(turns, audio, remembered: list[tuple[str, bytes]] = ()) -> list[tuple[str, bytes]]:
    """[(speaker id, clip)] for the next request: voices of this meeting first, then remembered ones ('V:name')."""
    out = []
    for who, _ in talk_time(turns).most_common():
        moment = best_moment(turns, who)
        if moment:
            out.append((who, audio.clip(*moment)))
    return (out + [("V:" + name, clip) for name, clip in remembered])[:MAX_SAMPLES]


def find_me(turns, audio, end: float) -> str | None:
    """The speaker id that is the user, judged from everything heard until `end`; None when that is not clear.

    Online participants are heard through the speakers, so a voice heard while the speakers are silent comes from this
    PC's microphone. That only singles out the user when one person sits at the microphone, and when a good part of the
    talking comes from the speakers: a video played in a meeting room does not make it an online meeting."""
    playing = audio.levels(0, end)[:, 1] >= SILENCE_RMS
    total, local, remote = talk_time(turns), Counter(), 0.0
    for s, e, who, *_ in turns:
        a = int(s * 10)
        now = playing[a:max(int(e * 10), a + 1)]
        if now.size and now.mean() < 0.3:
            local[who] += e - s
        elif now.size and now.mean() > 0.5:
            remote += e - s
    if remote < max(10.0, 0.15 * total.total()):
        return None
    # a scrap of noise that was taken for a voice is not a second person at the microphone
    here = [who for who, t in local.items() if t >= 0.6 * total[who] and t >= max(1.0, 0.1 * local.total())]
    return here[0] if len(here) == 1 else None


class Voices:
    """Short voice clips the user asked to remember, on this PC only: voices/index.json plus one file per person."""

    def __init__(self, folder: Path | None = None):
        self.folder = folder or storage.data_dir() / "voices"
        data = storage._read_json(self.folder / "index.json", {})
        self.index: dict[str, dict] = data if isinstance(data, dict) else {}

    def _save(self) -> None:
        self.folder.mkdir(parents=True, exist_ok=True)
        storage._write_json(self.folder / "index.json", self.index)

    def names(self) -> list[str]:
        return sorted(self.index, key=lambda n: self.index[n].get("used", ""), reverse=True)

    def remember(self, name: str, clip: bytes, mime: str) -> None:
        self.forget(name)
        self.folder.mkdir(parents=True, exist_ok=True)
        file = uuid.uuid4().hex[:8] + ".bin"
        (self.folder / file).write_bytes(clip)
        self.index[name] = {"file": file, "mime": mime, "used": time.strftime("%Y-%m-%d %H:%M")}
        self._save()

    def forget(self, name: str) -> None:
        entry = self.index.pop(name, None)
        if entry:
            (self.folder / entry["file"]).unlink(missing_ok=True)
            self._save()

    def clips(self, mime: str, first=()) -> list[tuple[str, bytes]]:
        """(name, clip) of every remembered voice in this sound format; people expected today come first."""
        want = {n.casefold() for n in first}
        out = []
        for name in sorted(self.names(), key=lambda n: n.casefold() not in want):
            entry = self.index[name]
            try:
                if entry.get("mime") == mime:
                    out.append((name, (self.folder / entry["file"]).read_bytes()))
            except OSError:
                pass
        return out
