"""One meeting, from the first word to the finished notes.

Both sound sources go to disk every second. Transcribing runs in the background in stretches of up to 13 minutes,
already while the meeting goes on. All that is needed to continue is in the meeting's record and folder, so a crash,
a lost connection or used-up quota never loses speech: `MeetingSession(app, record)` picks up where it stopped.
"""
from __future__ import annotations

import shutil
import threading
import time
from collections import Counter

import numpy as np

from . import audio, meetings, screen, speakers
from .errors import UcapError
from .gemini_client import MEETING_CHAIN, classify_error, generate
from .meeting_audio import BLOCK_SECONDS, MeetingAudio
from .snippets import count_words
from .transcriber import BUDGET_S, GAP_SECONDS, TIMEOUT_MS, Transcriber

FLUSH_SECONDS = 1.0
LAG_SECONDS = 0.5       # devices deliver sound a little late: wait this long before calling a stretch silent
MAX_JUMP_SECONDS = 60   # after the PC slept, go on instead of writing hours of silence
SHOT_INTERVAL_S = 15    # one screenshot of the meeting window this often, to learn speakers' names
MAX_SHOTS = 8           # sent per stretch, and only of speakers who have no name yet
DEVICE_CHECK_S = 5      # look this often whether the sound now goes to another device (headset plugged in)
QUIET_WARN_S = 180      # warn when nothing was heard for this long
RETRY_WAITS = (20, 60, 180)  # seconds before each automatic retry of failed stretches
_NONE = np.zeros(0, dtype=np.int16)


class MeetingSession:
    """state: recording -> processing -> done. With a `record` it only processes what that meeting still lacks."""

    def __init__(self, app, record: dict | None = None, people=()):
        self.app = app
        self._resumed = record is not None
        self.state = "processing" if record else "recording"
        self.m = record or app.meetings.new(people)
        self.audio = MeetingAudio(app.meetings.folder(self.m["id"]))
        self.rec = audio.Recorder()
        self.loop: audio.LoopbackRecorder | None = None  # None: microphone only
        self.error: UcapError | None = None
        s = app.settings
        self._language, self._romanize = s["language"], bool(s["romanize"])
        self.tr = Transcriber(app.pool, s["meeting_model"], list(s["model_list"]), self._language, self._romanize)
        self._votes: dict[str, Counter] = {}  # names the screenshots showed for each speaker
        self._ids = max([int(t[2][1:]) for t in self.m["turns"] if t[2][1:].isdigit()], default=0)
        self._stop = threading.Event()
        self._written = 0
        self._t0 = self._last_flush = self._last_shot = self._last_check = self._heard = time.monotonic()
        self._output = ""  # playback device that is being recorded
        self._warned = False
        self._tracks = [_NONE, _NONE]  # delivered by the microphone / speakers but not written yet
        self._mixer = audio.Mixer()

    # ---- GUI thread: recording ----
    def start(self, device) -> None:
        """Raises UcapError when the microphone cannot be used."""
        try:
            self.audio.open()
            self.rec.start(device, self.audio.rate)
        except (UcapError, OSError) as exc:
            self.audio.close()
            self.app.meetings.remove(self.m["id"])
            raise exc if isinstance(exc, UcapError) else UcapError("unknown", str(exc)) from exc
        self._open_loopback()
        self.rec.drain()  # what came in while the speakers were being opened would put the two out of step
        self._t0 = self._last_flush = self._last_shot = self._last_check = self._heard = time.monotonic()
        self.process()

    def _open_loopback(self) -> None:
        if not self.app.settings["meeting_system_audio"]:
            return
        try:  # online participants come out of the speakers; without this only the microphone is heard
            output, loop = audio.default_output(), audio.LoopbackRecorder(self.audio.rate)
            loop.start()
            self.loop, self._output = loop, output
        except Exception:  # noqa: BLE001 - library or output device missing: microphone only
            self.loop = None

    def process(self) -> None:
        threading.Thread(target=self._work, daemon=True).start()

    def elapsed(self) -> int:
        return int(time.monotonic() - self._t0)

    def progress(self) -> float:
        total = self.audio.seconds
        return min(1.0, self.m["upto"] / total) if total else 1.0

    def tick(self) -> None:
        if self.state != "recording":
            return
        now = time.monotonic()
        if now - self._last_flush >= FLUSH_SECONDS:
            self._last_flush = now
            try:
                self._flush(self.rec.drain(), self.loop.drain() if self.loop else _NONE)
            except OSError as exc:  # disk full or folder gone: keep what is there and tell the user
                self.app.post(("meeting_disk", str(exc)))
                return
        if now - self._last_check >= DEVICE_CHECK_S:
            self._last_check = now
            if self.app.settings["meeting_system_audio"] and audio.default_output() != self._output:
                if self.loop:
                    self._tracks[1] = np.concatenate([self._tracks[1], self.loop.drain()])
                    self.loop.stop()
                self._open_loopback()
        if self.app.settings["meeting_screen_speakers"] and now - self._last_shot >= SHOT_INTERVAL_S:
            self._last_shot = now
            jpg = screen.capture(screen.pick_meeting_window(screen.list_windows()))
            if jpg:
                self.add_shot(now - self._t0, jpg)

    def add_shot(self, at: float, jpg: bytes) -> None:
        folder = self.audio.folder / "shots"
        folder.mkdir(exist_ok=True)
        (folder / f"{int(at)}.jpg").write_bytes(jpg)

    def _flush(self, mic, spk, last: bool = False) -> None:
        """Write what both devices delivered, in step with the clock: a device that delivers nothing is silent."""
        rate, block = self.audio.rate, round(self.audio.rate * BLOCK_SECONDS)
        ahead = time.monotonic() - self._t0 - self._written / rate
        if ahead > MAX_JUMP_SECONDS:
            self._t0 += ahead - FLUSH_SECONDS
            ahead = FLUSH_SECONDS
        n = max(0, int((ahead - (0 if last else LAG_SECONDS)) * rate) // block * block)
        pair = []
        for i, fresh in enumerate((mic, spk)):
            track = np.concatenate([self._tracks[i], fresh])
            pair.append(np.pad(track[:n], (0, n - min(n, track.size))))
            rest = track[n:]
            self._tracks[i] = rest[-rate:] if rest.size > 2 * rate else rest  # the device's clock runs fast
        mixed, levels = self._mixer(*pair, block)
        self.audio.write(mixed, levels, last)
        self._written += n
        if levels.size and levels.max() >= audio.SILENCE_RMS:
            self._heard, self._warned = time.monotonic(), False
        elif time.monotonic() - self._heard > QUIET_WARN_S and not self._warned:
            self._warned = True
            self.app.post(("meeting_warning", "meet_warn_quiet"))

    def stop(self) -> None:
        if self.state != "recording":
            return
        spk = self.loop.drain() if self.loop else _NONE
        if self.loop:
            self.loop.stop()
        try:
            self._flush(self.rec.stop(), spk, last=True)
            self.audio.close()
            self.app.meetings.update(self.m["id"], secs=round(self.audio.seconds), status="processing")
        except OSError:
            pass  # disk full: everything up to the last second is there
        self.state = "processing"
        self._stop.set()

    # ---- worker thread: transcribing ----
    def _work(self) -> None:
        keep = True
        try:
            while True:
                part = self._next_part()
                if part:
                    self._do_part(*part)
                elif self.state == "recording":
                    self._stop.wait(1.0)
                else:
                    break
            self._retry_failed()
            keep = self._finish()
        except Exception as exc:  # noqa: BLE001 - the recording is safe on disk, so it can be continued later
            self.error = classify_error(exc)
            self.m["status"] = "incomplete"
        try:
            self.app.meetings.save()
        except OSError:
            pass
        self.state = "done"
        self.app.post(("meeting_done", self.m["id"] if keep else None))

    def _next_part(self) -> tuple[float, float] | None:
        """The next stretch to transcribe, cut at a quiet moment; None when there is nothing (yet)."""
        start, have = self.m["upto"], self.audio.seconds
        longest = self.audio.max_request_seconds - speakers.MAX_SAMPLES * (speakers.SAMPLE_SECONDS + GAP_SECONDS)
        if have - start > longest:
            return start, round(self.audio.quiet_moment(start + longest - 45, start + longest), 1)
        if self.state != "recording" and have - start >= 0.5:
            return start, have
        return None

    def _do_part(self, start: float, end: float) -> None:
        turns, ok, heard = [], True, 0.0
        try:
            if not self.audio.is_silent(start, end):
                heard = self.audio.speech_seconds(start, end)
                turns = self._listen(start, end)
        except Exception as exc:  # noqa: BLE001 - kept in the record as a failed stretch
            self.error, ok = classify_error(exc), False
        m, store = self.m, self.app.meetings
        with store.lock:
            m["failed"] = [f for f in m["failed"] if f != [start, end]] + ([] if ok else [[start, end]])
            if ok and heard >= 20 and not turns:  # there was sound, yet Gemini found no words: say so
                m["unclear"] = [*m.get("unclear", []), [start, end]]
            m["turns"] = sorted([*m["turns"], *turns], key=lambda t: t[0])
            m["upto"] = max(m["upto"], end)
            m["models"] = list(dict.fromkeys([*m["models"], *self.tr.models]))
            if ok:
                self._find_me()
            store.save()
        if ok:
            self._read_screens(start, end)
            if self.state == "recording" and sum(count_words(t[4]) for t in turns) < meetings.MIN_WORDS / 2:
                self.app.post(("meeting_warning", "meet_warn_nothing"))
        self.app.post(("meeting_progress", m["id"]))

    def _listen(self, start: float, end: float) -> list[list]:
        m, s = self.m, self.app.settings
        self.tr.names = [n for n in (*m["people"], s["my_name"], *s["dictionary"]) if n]  # may change meanwhile
        taken = {n.casefold() for n in m["names"].values()}
        remembered = [v for v in self.app.voices.clips(self.audio.mime, m["people"]) if v[0].casefold() not in taken]
        turns = self.tr.segment(self.audio, start, end, speakers.samples(m["turns"], self.audio, remembered),
                                self._new_speaker)
        for t in turns:
            if t[2].startswith("V:"):  # a voice remembered from an earlier meeting
                t[2] = self._named(t[2][2:])
        return turns

    def _new_speaker(self) -> str:
        self._ids += 1
        return f"S{self._ids}"

    def _named(self, name: str) -> str:
        """The speaker id that has this name; a new one when nobody has it yet."""
        who = next((w for w, n in self.m["names"].items() if n == name), None) or self._new_speaker()
        self._guess(who, name)
        return who

    def _guess(self, who: str, name: str) -> None:
        with self.app.meetings.lock:
            if not self.m["names"].get(who):  # a name the user typed always wins
                self.m["names"][who] = name
                self.m["guessed"].append(who)

    def _find_me(self) -> None:
        m, my_name = self.m, self.app.settings["my_name"]
        who = speakers.find_me(m["turns"], self.audio, m["upto"])
        if who and who != speakers.ME:
            for t in m["turns"]:
                if t[2] == who:
                    t[2] = speakers.ME
            name = m["names"].pop(who, "")
            if name and who not in m["guessed"]:
                m["names"].setdefault(speakers.ME, name)
            m["guessed"] = [g for g in m["guessed"] if g != who]
            self._votes.pop(who, None)
        if my_name and any(t[2] == speakers.ME for t in m["turns"]):
            m["names"].setdefault(speakers.ME, my_name)

    def _read_screens(self, start: float, end: float) -> None:
        """Names from screenshots of the meeting window: who does the app show as talking while a voice speaks?"""
        folder = self.audio.folder / "shots"
        shots = sorted((int(p.stem), p) for p in folder.glob("*.jpg") if p.stem.isdigit() and start <= int(p.stem) < end)
        per_speaker: Counter = Counter()
        ask = []
        for at, path in shots:
            # the app marks the new speaker a moment after they begin
            who = next((t[2] for t in self.m["turns"] if t[0] + 1 <= at <= t[1] + 0.5), None)
            if who and who != speakers.ME and not self.m["names"].get(who) and per_speaker[who] < 3:
                per_speaker[who] += 1
                ask.append((who, path))
        ask = ask[:MAX_SHOTS]
        try:
            names = self.tr.speaking_names([p.read_bytes() for _, p in ask]) if ask else []
        except (UcapError, OSError):
            names = []  # a name can still come from the conversation or the user
        for (who, _), name in zip(ask, names):
            if name and name != self.app.settings["my_name"]:
                self._votes.setdefault(who, Counter())[name] += 1
        for who, votes in self._votes.items():
            name, n = votes.most_common(1)[0]
            if n >= 2 and n >= 0.6 * votes.total():
                self._guess(who, name)
        for _, path in shots:
            path.unlink(missing_ok=True)

    def _retry_failed(self) -> None:
        for wait in (0, *RETRY_WAITS) if self._resumed else RETRY_WAITS:  # the user asked to continue: at once
            if not self.m["failed"] or not self.audio.exists or not self._worth_waiting():
                return
            time.sleep(wait)
            for part in list(self.m["failed"]):
                self._do_part(*part)

    def _worth_waiting(self) -> bool:
        if self.error is None:
            return True
        if self.error.code in ("no_key", "invalid_key"):
            return False
        reset = self.app.pool.earliest_reset() if self.error.code == "quota" else None
        return not reset or reset - time.time() < sum(RETRY_WAITS)

    # ---- worker thread: names and notes ----
    def _finish(self) -> bool:
        """False when the recording was so short and empty that nothing is kept (an accidental start)."""
        m, store = self.m, self.app.meetings
        m["secs"] = m["secs"] or round(self.audio.seconds)
        words = sum(count_words(t[4]) for t in m["turns"])
        if not words and not m["failed"] and m["secs"] < 60:
            store.remove(m["id"])
            return False
        noted = True
        if words >= meetings.MIN_WORDS:
            self._names_from_talk()
            for wait in (0, *RETRY_WAITS):
                time.sleep(wait)
                noted = self._write_notes()
                if noted or not self._worth_waiting():
                    break
        with store.lock:
            m["models"] = list(dict.fromkeys([*m["models"], *self.tr.models]))
            m["status"] = "incomplete" if m["failed"] or not noted else "done"
            m["error"] = [self.error.code, self.error.detail[:160]] if self.error and m["status"] != "done" else None
            store.save()
        if m["status"] == "done":
            shutil.rmtree(self.audio.folder / "shots", ignore_errors=True)
            if not self.app.settings["meeting_keep_audio"]:
                self.audio.delete()
        return True

    def _names_from_talk(self) -> None:
        m = self.m
        unknown = {t[2] for t in m["turns"]} - set(m["names"]) - {speakers.ME}
        if not unknown:
            return
        lines = "\n".join(f"{t[2]}: {t[4]}" for t in m["turns"])
        known = ", ".join(f"{w} is {n}" for w, n in m["names"].items())
        try:
            found = self.tr.names_from_talk((f"Already known: {known}.\n\n" if known else "") + lines, m["people"])
        except UcapError:
            return  # the user can still name them
        for who, name in found.items():
            if who in unknown:
                self._guess(who, name)

    def _write_notes(self) -> bool:
        m = self.m
        try:
            r = generate(self.app.pool, self.tr.model, meetings.summary_prompt(self._romanize, self._language),
                         [meetings.notes_request(m, self.app.meetings.items)], self.tr.available,
                         timeout_ms=TIMEOUT_MS, budget_s=BUDGET_S, chain=MEETING_CHAIN)
        except UcapError as err:
            self.error = err
            return False
        with self.app.meetings.lock:
            if not m["title"] or m["title"] == meetings.parse_title(m["summary"]):  # keep a title the user typed
                m["title"] = meetings.parse_title(r["text"])
            m["summary"] = meetings.clean_summary(r["text"])
        return True
