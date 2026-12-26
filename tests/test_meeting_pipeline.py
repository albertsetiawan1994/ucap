"""A whole meeting from microphone to notes, with a stand-in for Gemini that really listens to the MP3 it is sent.

Every "person" is a tone of their own and every 0.35 s beep is one word. Like the real service, the stand-in numbers
the voices from zero in every request, in order of appearance, so a speaker only keeps their identity from one stretch
to the next if the voice samples in front of the recording do their job.
"""
import ctypes
import struct
import threading
import time
from ctypes import wintypes
from types import SimpleNamespace as NS

import numpy as np
import pytest

from ucap import gemini_client, meeting_session, meetings, mp3, speakers, transcriber
from ucap.errors import UcapError
from ucap.meeting_audio import MeetingAudio

VOICES = {"budi": 440, "sari": 700, "hendra": 1100, "me": 300}
WORD, BEEP = 0.5, 0.35


# ---- synthetic meeting -------------------------------------------------------

def beeps(track, rate, who, start, end, volume):
    n = int((end - start) / WORD)
    t = np.arange(int(BEEP * rate)) / rate
    tone = (np.sin(2 * np.pi * VOICES[who] * t) * volume).astype(np.int16)
    for k in range(n):
        a = int((start + k * WORD) * rate)
        track[a:a + tone.size] = tone
    return n


class Tracks:
    """Microphone and speaker sound of a scripted meeting: [(who, start, end)]; 'me' is at the microphone."""

    def __init__(self, script, length, rate=mp3.RATE, room=False):
        self.mic, self.spk = (np.zeros(int(length * rate), np.int16) for _ in range(2))
        self.words = {}
        for who, a, b in script:
            local = room or who == "me"
            n = beeps(self.mic if local else self.spk, rate, who, a, b, 900 if local else 8000)
            if not local:  # what the speakers play is faintly heard by the microphone too
                beeps(self.mic, rate, who, a, b, 60)
            self.words[who] = self.words.get(who, 0) + n


class Device:
    def __init__(self, track, clock, rate=mp3.RATE):
        self.track, self.clock, self.rate, self.pos = track, clock, rate, 0

    def start(self, *a): pass

    def drain(self):
        end = min(int(self.clock.t * self.rate), self.track.size)
        out, self.pos = self.track[self.pos:end], max(self.pos, end)
        return out

    def stop(self):
        return self.drain()


class Clock:
    t = 0.0

    def monotonic(self): return self.t
    def time(self): return time.time()
    def sleep(self, _): pass


# ---- stand-in for Gemini -----------------------------------------------------

def decode(data: bytes) -> np.ndarray:
    acm = ctypes.WinDLL("msacm32")
    p = ctypes.c_void_p
    acm.acmStreamOpen.argtypes = [p, p, ctypes.c_char_p, ctypes.c_char_p, p, ctypes.c_size_t, ctypes.c_size_t,
                                  wintypes.DWORD]
    for name in ("acmStreamPrepareHeader", "acmStreamConvert"):
        getattr(acm, name).argtypes = [p, p, wintypes.DWORD]
    fmt = struct.pack("<HHIIHHHHIHHH", 0x55, 1, mp3.RATE, mp3.KBPS * 125, 1, 0, 12, 1, 2, mp3.FRAME_BYTES, 1, 0)
    pcm = struct.pack("<HHIIHHH", 1, 1, mp3.RATE, mp3.RATE * 2, 2, 16, 0)
    stream = p()
    assert acm.acmStreamOpen(ctypes.byref(stream), None, fmt, pcm, None, 0, 0, 0) == 0
    src, dst = ctypes.create_string_buffer(data, len(data)), ctypes.create_string_buffer(len(data) * 10)
    h = mp3._StreamHeader(cbStruct=ctypes.sizeof(mp3._StreamHeader), pbSrc=ctypes.addressof(src), cbSrcLength=len(data),
                          pbDst=ctypes.addressof(dst), cbDstLength=len(dst))
    assert acm.acmStreamPrepareHeader(stream, ctypes.byref(h), 0) == 0
    assert acm.acmStreamConvert(stream, ctypes.byref(h), 0x30) == 0
    return np.frombuffer(dst.raw[:h.cbDstLengthUsed], np.int16)


def hear(data: bytes) -> list[tuple[str, float, float]]:
    """[(who, start, end)] of every beep in an MP3."""
    x = decode(data).astype(float)
    step = mp3.RATE // 50  # 20 ms
    n = x.size // step
    frames = x[:n * step].reshape(n, step)
    loud = np.sqrt((frames ** 2).mean(axis=1)) > 200
    out, i = [], 0
    while i < n:
        if not loud[i]:
            i += 1
            continue
        j = i
        while j < n and loud[j]:
            j += 1
        if j - i >= 5:
            seg = x[i * step:j * step]
            spec = np.abs(np.fft.rfft(seg * np.hanning(seg.size), 1 << 15))
            freq = np.argmax(spec) * mp3.RATE / (1 << 15)
            out.append((min(VOICES, key=lambda w: abs(VOICES[w] - freq)), i * 0.02, j * 0.02))
        i = j
    return out


class FakeGemini:
    def __init__(self):
        self.requests = []       # (model, seconds of sound, kind)
        self.speech_model = True
        self.deaf = False        # answers "no speech" whatever it is sent
        self.notes_calls = self.notes_fail = 0
        self.fail = set()        # numbers of speech requests that fail with "busy"
        self.notes_input = ""
        self.speech_calls = 0

    def generate(self, pool, model, prompt, contents, available=None, chain=(), config=None, **kw):
        sounds = [c.inline_data for c in contents if getattr(c, "inline_data", None)]
        sound = sounds[-1] if sounds else None  # voice samples come before the meeting itself
        name = model or chain[0]
        if name == transcriber.SPEECH_MODEL:
            self.speech_calls += 1
            if self.speech_calls in self.fail:
                raise UcapError("busy")
            if not self.speech_model:
                raise UcapError("model")
            assert config["audio_transcription_config"].diarization and prompt is None
            self.requests.append((name, len(sound.data) / mp3.FRAME_BYTES * mp3.FRAME_SECONDS, "speech"))
            if self.deaf:
                return {"text": "", "resp": NS(candidates=[]), "model": name}
            return {"text": "x", "resp": self.speech(sound.data), "model": name}
        if sound is not None and sound.mime_type == "image/jpeg":
            shots = [c for c in contents if getattr(c, "inline_data", None)]
            return {"text": "[" + ",".join(f'{{"image":{i},"speaking":"{c.inline_data.data.decode()}"}}'
                                           for i, c in enumerate(shots, 1)) + "]", "model": name}
        if sound is not None:
            if self.speech_calls in self.fail:
                raise UcapError("busy")
            self.requests.append((name, 0, "general"))
            return {"text": "[]" if "You correct" in prompt else self.general(sounds, contents), "model": name}
        if "find out who the speakers" in prompt:
            return {"text": "[]", "model": name}
        self.notes_calls += 1
        if self.notes_calls <= self.notes_fail:
            raise UcapError("busy")
        self.notes_input = contents[0]
        return {"text": "# Rapat Uji\n## Ringkasan\nPembicara 1 membuka rapat.\n## Pembahasan\n- isi [01:05]", "model": name}

    def _turns(self, data):
        turns, labels = [], {}
        for who, a, b in hear(data):
            label = labels.setdefault(who, len(labels))
            if turns and turns[-1][0] == label and a - turns[-1][1][-1][1] < 1.0:
                turns[-1][1].append((a, b))
            else:
                turns.append((label, [(a, b)], who))
        return turns

    def speech(self, data):
        parts = [NS(audio_transcription=NS(
            text=" ".join([who] * len(words)), speaker_label=f"spk:{label}", language_code="id-ID", start_offset=None,
            end_offset=None, words=[NS(word=who, start_offset=f"{a:.2f}s", end_offset=f"{b:.2f}s") for a, b in words]))
            for label, words, who in self._turns(data)]
        return NS(candidates=[NS(content=NS(parts=parts), finish_reason="STOP")])

    def general(self, sounds, contents):
        import json
        if self.deaf:
            return "[]"
        ids = [c.split()[-1].rstrip(":") for c in contents if isinstance(c, str) and c.startswith("Voice sample")]
        known = {hear(s.data)[0][0]: i for i, s in zip(ids, sounds)}
        return json.dumps([{"s": transcriber.clock(w[0][0]), "e": transcriber.clock(w[-1][1] + 0.99),
                            "who": known.get(who, f"N{label + 1}"), "lang": "id", "text": " ".join([who] * len(w))}
                           for label, w, who in self._turns(sounds[-1].data)])


# ---- harness -----------------------------------------------------------------

class App:
    def __init__(self, tmp_path, **settings):
        self.settings = {"language": "id", "dictionary": [], "model": "m", "model_list": [], "romanize": False,
                         "meeting_model": "", "my_name": "", "meeting_system_audio": True,
                         "meeting_screen_speakers": False, "meeting_keep_audio": True, **settings}
        self.meetings = meetings.MeetingStore(tmp_path / "meetings.json")
        self.voices = speakers.Voices(tmp_path / "voices")
        self.pool = NS(earliest_reset=lambda: None)
        self.events = []

    def post(self, ev): self.events.append(ev)


@pytest.fixture
def gemini(monkeypatch):
    fake = FakeGemini()
    monkeypatch.setattr(gemini_client, "generate", fake.generate)
    monkeypatch.setattr(meeting_session, "generate", fake.generate)
    # short stretches (about 2 minutes), so that a 7 minute meeting already has several of them
    monkeypatch.setattr(MeetingAudio, "max_request_seconds", property(lambda self: 200))
    return fake


def record(app, monkeypatch, tracks, length, stop=True):
    clock = Clock()
    monkeypatch.setattr(meeting_session, "time", clock)
    s = meeting_session.MeetingSession(app)
    s.rec = Device(tracks.mic, clock)
    s.start(None)
    s.loop = Device(tracks.spk, clock)
    while clock.t < length:
        clock.t += 1.0
        s.tick()
    if stop:
        s.stop()
        wait(s)
    return s


def wait(s):
    end = time.monotonic() + 60
    while s.state != "done" and time.monotonic() < end:
        time.sleep(0.02)
    assert s.state == "done"


@pytest.fixture(autouse=True)
def no_loopback(monkeypatch):
    class Silent:
        def __init__(self, *_): pass
        def start(self): pass
        def drain(self): return np.zeros(0, np.int16)
        def stop(self): pass
    monkeypatch.setattr(meeting_session.audio, "LoopbackRecorder", Silent)


def said_by(m):
    """{real person: {speaker id}} and the number of words, from the transcript."""
    ids, words = {}, {}
    for _, _, who, _, text in m["turns"]:
        for w in text.split():
            ids.setdefault(w, set()).add(who)
            words[w] = words.get(w, 0) + 1
    return ids, words


SCRIPT = [("budi", 5, 35), ("me", 37, 60), ("sari", 62, 95), ("budi", 97, 130), ("hendra", 132, 170), ("me", 172, 200),
          ("sari", 202, 250), ("hendra", 252, 280), ("budi", 282, 320), ("me", 322, 350), ("sari", 352, 400)]


def test_online_meeting_keeps_every_word_and_every_speaker(tmp_path, monkeypatch, gemini):
    app, tracks = App(tmp_path, my_name="Albert"), Tracks(SCRIPT, 420)
    s = record(app, monkeypatch, tracks, 420)
    m = app.meetings.items[0]
    ids, words = said_by(m)
    assert sum(1 for r in gemini.requests if r[2] == "speech") >= 3              # several stretches ...
    assert all(len(v) == 1 for v in ids.values()) and len({*map(tuple, ids.values())}) == 4  # ... same people
    assert ids["me"] == {"ME"} and meetings.speaker_name(m, "ME") == "Albert"    # the microphone is the user
    for who, n in tracks.words.items():
        assert abs(words[who] - n) <= 1, (who, words[who], n)                    # nothing lost at the cuts
    starts = {}
    for t in m["turns"]:
        starts.setdefault(t[4].split()[0], t[0])
    assert abs(starts["budi"] - 5) < 0.5 and abs(starts["hendra"] - 132) < 0.5   # times are right
    assert m["status"] == "done" and m["title"] == "Rapat Uji" and not m["failed"]
    assert app.events[-1] == ("meeting_done", m["id"]) and s.audio.exists
    assert "Albert (Indonesia):" in gemini.notes_input and "Languages spoken: Indonesia 100%" in gemini.notes_input


def test_people_in_one_room_are_told_apart_without_guessing_who_is_the_user(tmp_path, monkeypatch, gemini):
    app, tracks = App(tmp_path, my_name="Albert"), Tracks(SCRIPT, 420, room=True)
    record(app, monkeypatch, tracks, 420)
    ids, words = said_by(app.meetings.items[0])
    assert all(len(v) == 1 for v in ids.values()) and len({*map(tuple, ids.values())}) == 4
    assert "ME" not in {w for v in ids.values() for w in v}
    assert sum(words.values()) >= sum(tracks.words.values()) - 4                 # quiet voices were raised


def test_failed_stretch_is_retried_and_nothing_is_lost(tmp_path, monkeypatch, gemini):
    gemini.fail = {2}
    app, tracks = App(tmp_path), Tracks(SCRIPT, 420)
    record(app, monkeypatch, tracks, 420)
    m = app.meetings.items[0]
    assert m["status"] == "done" and not m["failed"]
    assert sum(said_by(m)[1].values()) >= sum(tracks.words.values()) - 4
    assert [t[0] for t in m["turns"]] == sorted(t[0] for t in m["turns"])


def test_notes_are_tried_again_and_a_later_try_keeps_the_transcript(tmp_path, monkeypatch, gemini):
    gemini.notes_fail = 1
    app = App(tmp_path)
    record(app, monkeypatch, Tracks(SCRIPT[:4], 140), 140)
    assert app.meetings.items[0]["status"] == "done" and gemini.notes_calls == 2
    gemini.notes_fail = 99
    s = record(app, monkeypatch, Tracks(SCRIPT[:4], 140), 140)
    assert s.m["status"] == "incomplete" and s.m["turns"] and not s.m["summary"]
    gemini.notes_fail, asked = 0, len(gemini.requests)
    s2 = meeting_session.MeetingSession(app, s.m)
    s2.process()
    wait(s2)
    assert s.m["status"] == "done" and s.m["title"] == "Rapat Uji" and len(gemini.requests) == asked  # only the notes


def test_soft_speech_in_a_noisy_room_is_never_skipped(tmp_path, monkeypatch, gemini):
    tracks = Tracks([], 60)
    tracks.mic = (np.random.default_rng(0).standard_normal(60 * mp3.RATE) * 300).astype(np.int16)  # loud fan
    record(App(tmp_path), monkeypatch, tracks, 60)
    assert any(r[2] == "speech" for r in gemini.requests)


def test_permanent_failure_keeps_the_meeting_and_can_be_continued(tmp_path, monkeypatch, gemini):
    gemini.fail = set(range(2, 100))
    app, tracks = App(tmp_path), Tracks(SCRIPT, 420)
    record(app, monkeypatch, tracks, 420)
    m = app.meetings.items[0]
    assert m["status"] == "incomplete" and m["failed"] and m["turns"] and m["error"][0] == "busy"
    assert "belum ditranskripsi" in meetings.transcript_text(m)
    gemini.fail = set()
    again = meetings.MeetingStore(tmp_path / "meetings.json")                    # as after a restart
    app.meetings = again
    s = meeting_session.MeetingSession(app, again.items[0])
    s.process()
    wait(s)
    m = again.items[0]
    assert m["status"] == "done" and sum(said_by(m)[1].values()) >= sum(tracks.words.values()) - 4
    assert all(len(v) == 1 for v in said_by(m)[0].values()) and m["error"] is None  # speakers still match


def test_crash_while_recording_loses_nothing(tmp_path, monkeypatch, gemini):
    gemini.fail = set(range(1, 100))                                             # offline during the meeting
    app, tracks = App(tmp_path), Tracks(SCRIPT, 420)
    s = record(app, monkeypatch, tracks, 420, stop=False)
    s._stop.set()                                                                # the process "dies" without stop()
    after = meetings.MeetingStore(tmp_path / "meetings.json")
    assert [m["id"] for m in after.mark_interrupted()] == [s.m["id"]]
    gemini.fail = set()
    app.meetings = after
    s2 = meeting_session.MeetingSession(app, after.items[0])
    s2.process()
    wait(s2)
    m = after.items[0]
    assert m["status"] == "done" and m["secs"] > 415
    assert sum(said_by(m)[1].values()) >= sum(tracks.words.values()) - 5


def test_without_the_speech_model_the_general_model_takes_over(tmp_path, monkeypatch, gemini):
    gemini.speech_model = False
    app, tracks = App(tmp_path), Tracks(SCRIPT, 420)
    record(app, monkeypatch, tracks, 420)
    m = app.meetings.items[0]
    ids, words = said_by(m)
    assert m["status"] == "done" and gemini.speech_calls == 1                    # not asked again
    assert sum(words.values()) >= sum(tracks.words.values()) - 4
    assert all(len(v) == 1 for v in ids.values())                                # voice samples work here too


def test_sound_without_recognised_words_is_shown_and_warned_about(tmp_path, monkeypatch, gemini):
    gemini.deaf = True
    app = App(tmp_path)
    record(app, monkeypatch, Tracks(SCRIPT, 420), 420)
    m = app.meetings.items[0]
    assert m["status"] == "done" and not m["turns"]
    assert "ada suara, tetapi ucapannya tidak dikenali" in meetings.transcript_text(m)
    assert ("meeting_warning", "meet_warn_nothing") in app.events


def test_headset_plugged_in_mid_meeting_is_followed(tmp_path, monkeypatch, gemini):
    app, clock, opened = App(tmp_path), Clock(), []
    output = {"name": "Speakers"}

    class Loop(Device):
        def __init__(self, rate):
            super().__init__(np.zeros(0, np.int16), clock)
            opened.append(output["name"])

    monkeypatch.setattr(meeting_session, "time", clock)
    monkeypatch.setattr(meeting_session.audio, "LoopbackRecorder", Loop)
    monkeypatch.setattr(meeting_session.audio, "default_output", lambda: output["name"])
    s = meeting_session.MeetingSession(app)
    s.rec = Device(np.zeros(0, np.int16), clock)
    s.start(None)
    for i in range(20):
        output["name"] = "Speakers" if i < 8 else "Headset"
        clock.t += 1.0
        s.tick()
    assert opened == ["Speakers", "Headset"]                                     # reopened once, not every time
    s.stop()
    wait(s)


def test_remembered_voice_is_recognised_in_the_next_meeting(tmp_path, monkeypatch, gemini):
    app, tracks = App(tmp_path), Tracks(SCRIPT, 420)
    s = record(app, monkeypatch, tracks, 420)
    who = next(iter(said_by(s.m)[0]["budi"]))
    app.voices.remember("Pak Budi", s.audio.clip(*speakers.best_moment(s.m["turns"], who)), s.audio.mime)
    s2 = record(app, monkeypatch, Tracks([("sari", 3, 30), ("budi", 32, 60)], 70), 70)
    ids, _ = said_by(s2.m)
    names = {person: {s2.m["names"].get(w) for w in v} for person, v in ids.items()}
    assert names["budi"] == {"Pak Budi"} and names["sari"] == {None}


def test_screenshots_name_the_speaker_once_two_agree(tmp_path, monkeypatch, gemini):
    app, tracks = App(tmp_path, meeting_screen_speakers=False), Tracks(SCRIPT, 420)
    clock = Clock()
    monkeypatch.setattr(meeting_session, "time", clock)
    s = meeting_session.MeetingSession(app)
    s.rec = Device(tracks.mic, clock)
    s.start(None)
    s.loop = Device(tracks.spk, clock)
    for at, name in ((10, b"Budi Santoso"), (20, b"Budi Santoso"), (45, b"Budi Santoso"), (70, b"Sari")):
        s.add_shot(at, name)                                                     # 45 s: the user speaks, tile is stale
    while clock.t < 420:
        clock.t += 1.0
        s.tick()
    s.stop()
    wait(s)
    names = {person: {s.m["names"].get(w) for w in v} for person, v in said_by(s.m)[0].items()}
    assert names["budi"] == {"Budi Santoso"} and names["sari"] == {None}         # one screenshot is not enough
    assert names["me"] == {None} and not list(s.audio.folder.glob("shots/*"))    # screenshots are gone


def test_silent_recording_costs_no_request_and_short_one_is_dropped(tmp_path, monkeypatch, gemini):
    app = App(tmp_path)
    record(app, monkeypatch, Tracks([], 300), 300)
    m = app.meetings.items[0]
    assert gemini.requests == [] and m["status"] == "done" and m["summary"] == ""
    assert ("meeting_warning", "meet_warn_quiet") in app.events                  # warned during the meeting
    record(app, monkeypatch, Tracks([], 5), 5)                                   # an accidental start
    assert len(app.meetings.items) == 1 and app.events[-1] == ("meeting_done", None)
    assert [f.name for f in app.meetings.root.iterdir()] == [m["id"]]


def test_sleeping_pc_does_not_write_hours_of_silence(tmp_path, monkeypatch, gemini):
    app, clock = App(tmp_path), Clock()
    monkeypatch.setattr(meeting_session, "time", clock)
    s = meeting_session.MeetingSession(app)
    s.rec = Device(np.zeros(0, np.int16), clock)
    s.start(None)
    for step in (1.0, 1.0, 8 * 3600.0, 1.0, 1.0):
        clock.t += step
        s.tick()
    assert s.audio.seconds < 10
    s.stop()
    wait(s)


def test_microphone_in_use_leaves_no_trace(tmp_path, monkeypatch, gemini):
    app = App(tmp_path)
    s = meeting_session.MeetingSession(app)

    def busy(*_):
        raise UcapError("mic_busy")
    s.rec = NS(start=busy)
    with pytest.raises(UcapError):
        s.start(None)
    assert app.meetings.items == [] and not s.audio.folder.exists()
    assert threading.active_count() < 50
