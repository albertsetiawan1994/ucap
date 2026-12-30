"""UcapApp._process end to end with Gemini and the Windows paste/clipboard calls replaced."""
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402

from ucap import gemini_client, inserter, storage  # noqa: E402

JOB = {"wav": b"", "prompt": "p", "snippets": [], "target": (0, "wa.exe"), "command": False,
       "voice_send": True, "secs": 3.0, "language": "auto", "names": [], "twice": False}


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path))
    from ucap.app import UcapApp
    a = UcapApp(screenshot=str(tmp_path / "x.png"))
    a.log, a.seen = [], {"reply": "Oke aku jalan. Tekan enter", "selection": "teks panjang"}
    monkeypatch.setattr(inserter, "wait_keys_released", lambda *x, **k: None)
    monkeypatch.setattr(inserter, "can_paste_into_foreground", lambda: True)
    monkeypatch.setattr(inserter, "WinClipboard", lambda: None)
    monkeypatch.setattr(inserter, "insert_text", lambda text, *x, **k: a.log.append(("paste", text)) or "pasted")
    monkeypatch.setattr(inserter, "send_enter", lambda: a.log.append("enter") or True)
    monkeypatch.setattr(inserter, "copy_selection", lambda *x, **k: a.seen["selection"])

    def transcribe(wav, pool, model, prompt, available, instruction="", examples=(), **k):
        a.seen.update(instruction=instruction, examples=examples)
        return {"text": a.seen["reply"], "model": "m", "label": "A", "switched": False}

    monkeypatch.setattr(gemini_client, "transcribe", transcribe)
    yield a
    for w in (a.win, a.pill, a.offer):  # every window left alive makes the next one slower to build
        w.hide()
        w.deleteLater()
    a.qt.sendPostedEvents(None, 52)  # QEvent.DeferredDelete


def test_voice_send_pastes_then_presses_enter(app):
    app._process(JOB, "m", [], False)
    assert app.log == [("paste", "Oke aku jalan."), "enter"]
    assert app.q.get_nowait()[:2] == ("done", "Oke aku jalan.")
    assert app.stats.summary()["words_total"] == 3


def test_voice_send_off_keeps_the_words(app):
    app._process({**JOB, "voice_send": False}, "m", [], False)
    assert app.log == [("paste", "Oke aku jalan. Tekan enter")]


def test_command_mode_replaces_selection(app):
    app.seen["reply"] = "teks singkat"
    app._process({**JOB, "command": True}, "m", [], False)
    assert app.log == [("paste", "teks singkat")] and "<<<\nteks panjang\n>>>" in app.seen["instruction"]


def test_command_mode_without_selection_reports_it(app):
    app.seen["selection"] = ""
    app._process({**JOB, "command": True}, "m", [], False)
    ev = app.q.get_nowait()
    assert ev[0] == "fail" and ev[1].code == "no_selection" and ev[2] is None and app.log == []


def test_dictated_hokkien_loses_tone_marks_but_an_edited_text_keeps_its_accents(app):
    app.seen["reply"] = "Wa ài khì pasat."
    app._process(JOB, "m", [], False)
    app._process({**JOB, "command": True}, "m", [], False)
    assert app.log == [("paste", "Wa ai khi pasat."), ("paste", "Wa ài khì pasat.")]


def test_app_set_to_off_does_not_record(app, monkeypatch):
    from ucap import app as app_mod
    monkeypatch.setattr(app_mod, "foreground_app", lambda: (0, "game.exe"))
    app.settings["app_styles"]["game.exe"] = "off"
    app.machine.state = "hold"
    app._on_start("hold", "dictate")
    assert not app.recorder.active and app.machine.state == "idle"


def test_defaults_avoid_altgr_and_surprise_enter():
    d = storage.DEFAULT_SETTINGS
    assert not {"ctrl", "alt"} <= set(d["command_hotkey"].split("+")) and d["voice_send"] is False


def test_import_rejects_empty_or_retired_model(tmp_path):
    s = storage.Settings(tmp_path / "s.json")
    assert "model" not in storage.import_settings(s, {"model": " "})
    assert "model" not in storage.import_settings(s, {"model": "gemini-2.5-flash"})
    assert "model" in storage.import_settings(s, {"model": "gemini-3.6-flash"})


def test_meeting_hotkey_message_only_when_it_stopped_a_recording(app, monkeypatch):
    from types import SimpleNamespace
    shown = []
    monkeypatch.setattr(app.pill, "show_message", lambda text, **k: shown.append(text))
    monkeypatch.setattr(app, "meeting_toggle", lambda: None)
    app._on_meeting_hotkey()
    assert shown == []                                      # nothing was stopped
    app.meet = SimpleNamespace()
    app._on_meeting_hotkey()
    assert shown == [app.t("meet_stopping")]


def test_recording_continues_briefly_after_release(app):
    import numpy as np
    from types import SimpleNamespace
    rec = SimpleNamespace(active=True, stopped=False)

    def stop():
        rec.active, rec.stopped = False, True
        return np.zeros(10, np.int16)

    rec.stop = stop
    app.recorder = rec
    app._on_stop()
    assert rec.active and not rec.stopped                     # the last syllable is still being recorded
    app._finish_stop()
    assert rec.stopped
    rec.active, rec.stopped = False, False
    app._finish_stop()                                        # cancelled during the tail: nothing happens
    assert not rec.stopped


def test_ask_notes_can_be_limited_to_one_meeting(app, monkeypatch):
    seen = {}
    monkeypatch.setattr(gemini_client, "generate", lambda pool, model, sys, contents, *a, **k:
                        seen.update(ctx=contents[0], chain=k["chain"]) or {"text": "jawab"})
    a, b = app.meetings.new(), app.meetings.new()
    a.update(title="Rapat A", turns=[[0, 5, "S1", "id", "ucapan a"]])
    b.update(title="Rapat B", turns=[[0, 5, "S1", "id", "ucapan b"]])
    import threading
    done = threading.Event()
    app.post = lambda ev: done.set()
    app.ask_notes("lalu bagaimana?", lambda *x: None, only=a, history=[("siapa?", "Budi")])
    done.wait(5)
    assert "ucapan a" in seen["ctx"] and "Rapat B" not in seen["ctx"]
    assert "Q: siapa?\nA: Budi" in seen["ctx"] and seen["chain"] == gemini_client.MEETING_CHAIN


@pytest.fixture
def meeting(app):
    """A stored meeting with 30 s of (silent) sound on disk, selected in the window."""
    import numpy as np

    from ucap.audio import Mixer
    from ucap.meeting_audio import MeetingAudio
    m = app.meetings.new(["Budi"])
    m.update(status="done", secs=30, upto=30.0, title="Gudang", guessed=["S1"], names={"S1": "Budy"},
             summary="# Gudang\n## Keputusan\n- Budy setuju, Anda kirim data [00:05]",
             turns=[[0.0, 4.0, "S1", "id", "Saya setuju."], [5.0, 12.0, "ME", "id", "Nanti saya kirim datanya."]])
    sound = MeetingAudio(app.meetings.folder(m["id"]))
    sound.open()
    silence = np.zeros(sound.rate * 30, np.int16)
    sound.write(*Mixer()(silence, silence, sound.rate // 10), last=True)
    sound.close()
    app.win.refresh_meetings_list(select=m["id"])
    return m


def test_links_lead_from_notes_and_answers_to_the_moment(app, meeting, monkeypatch):
    from ucap import player
    played = []
    monkeypatch.setattr(player, "play", lambda path, start=0, end=None: played.append(start) or True)
    win = app.win
    win._meet_show("notes")
    assert "00:05" in win.meet_detail.toPlainText()
    win._follow("t:5")
    assert win._meet_view == "transcript" and "Anda" in win.meet_detail.toPlainText() and played == []
    win._follow("t:5")                                      # in the transcript a time plays the sound
    assert played == [5]
    win._meet_show("ask")
    win._follow(f"m:{meeting['id']}:5")
    assert win._meet_view == "transcript" and win._meet_current() is meeting


def test_naming_speakers_updates_notes_settings_and_remembered_voices(app, meeting, monkeypatch):
    from PySide6.QtWidgets import QCheckBox, QComboBox, QDialog
    typed = {}

    def fill(dialog):
        boxes = {b.lineEdit().placeholderText().split(":")[0]: b for b in dialog.findChildren(QComboBox)}
        for label, name in typed.items():
            boxes[label].setCurrentText(name)
        dialog.findChildren(QCheckBox)[0].setChecked(bool(typed))
        return QDialog.Accepted if typed else QDialog.Rejected

    monkeypatch.setattr(QDialog, "exec", fill)
    app.win._meet_name("S1")
    assert meeting["names"] == {"S1": "Budy"} and meeting["guessed"] == ["S1"]      # cancelled: nothing changed
    typed.update({"Budy": "Budi", "Anda": "Albert"})
    app.win._meet_name()
    assert meeting["names"] == {"S1": "Budi", "ME": "Albert"} and meeting["guessed"] == []
    assert "Budi setuju, Albert kirim data" in meeting["summary"] and app.settings["my_name"] == "Albert"
    assert app.win.meet_me.text() == "Albert"
    assert sorted(app.voices.names()) == ["Albert", "Budi"] and app.voices.clips("audio/mp3", ["Budi"])[0][0] == "Budi"
    for name in app.voices.names():
        app.voices.forget(name)
    assert list(app.voices.folder.glob("*.bin")) == []
    typed.clear()
    typed["Albert"] = "Pak Hendra"                          # that voice was not the user after all
    app.win._meet_name()
    assert meeting["names"]["ME"] == "Pak Hendra" and app.settings["my_name"] == "Albert"


def test_state_line_offers_to_continue_only_when_that_can_work(app, meeting):
    win = app.win
    meeting.update(status="incomplete", failed=[[12.0, 30.0]], error=["offline", ""])
    win._meet_show("transcript")
    assert "00:12-00:30 belum ditranskripsi." in win.meet_info.text() and not win.meet_fix.isHidden()
    assert app.t("err_offline") in win.meet_info.text()     # and why
    meeting["error"] = None
    from ucap.meeting_audio import MeetingAudio
    MeetingAudio(app.meetings.folder(meeting["id"])).delete()
    win._meet_show("transcript")
    assert "Audionya sudah dihapus" in win.meet_info.text() and win.meet_fix.isHidden()
    meeting.update(failed=[], summary="")
    win._meet_show("notes")
    assert win.meet_info.text() == app.t("meet_state_no_notes") and not win.meet_fix.isHidden()


def test_dictation_learns_from_corrections_but_commands_do_not(app):
    import numpy as np
    from ucap import accuracy, audio, storage
    app._process(JOB, "m", [], False)
    assert app.seen["examples"] == []
    data = accuracy.Corrections()
    for i in range(accuracy.NEEDED):
        f = storage.audio_dir() / f"20261201-10000{i}.wav"
        f.write_bytes(audio.to_wav(np.ones(16000, np.int16)))
        data.save(f, f"wa ai khi lo {i}")
    app._process(JOB, "m", [], False)
    assert sorted(t for *_, t in app.seen["examples"]) == [f"wa ai khi lo {i}" for i in range(accuracy.NEEDED)]
    app._process({**JOB, "command": True}, "m", [], False)
    assert app.seen["examples"] == ()


def test_correcting_starts_at_the_chosen_history_entry(app, monkeypatch):
    from ucap import accuracy, player, storage
    from ucap.ui.dialogs import AccuracyDialog
    monkeypatch.setattr(player, "play", lambda *a: True)
    for name in ("20261201-100000", "20261201-101000", "20261201-102000"):
        (storage.audio_dir() / f"{name}.wav").write_bytes(b"RIFF")
    app.history.items = [{"time": "2026-12-01 10:10:03", "app": "", "text": "bola kaki low"}]
    d = AccuracyDialog(app.win, app.history.items[0])
    assert d.file.stem == "20261201-101000" and d.text.toPlainText() == "bola kaki low"
    d.text.setPlainText("wa ai khi lo")
    d._save()
    assert d.file.stem == "20261201-102000"                 # then the newest one not corrected yet
    d = AccuracyDialog(app.win, app.history.items[0])
    assert d.text.toPlainText() == "wa ai khi lo"           # an earlier correction can be changed ...
    assert accuracy.Corrections().items["20261201-101000.wav"]["wrong"] == 4
    d.text.setPlainText("")
    d._save()
    assert not accuracy.Corrections().items                 # ... or taken back


def test_correcting_a_dictation_without_recording_says_so(app, monkeypatch):
    from ucap import storage
    from ucap.ui import dialogs, settings_window
    said, opened = [], []
    monkeypatch.setattr(settings_window.QMessageBox, "information", lambda *a: said.append(a[-1]))
    monkeypatch.setattr(dialogs.AccuracyDialog, "exec", lambda d: opened.append(d.file and d.file.stem))
    old, new = ({"time": f"2026-12-01 10:0{m}:03", "app": "", "text": "halo"} for m in (0, 5))
    app.win._accuracy(old)                                  # no recordings at all: the dialog itself explains that
    (storage.audio_dir() / "20261201-100500.wav").write_bytes(b"RIFF")
    app.win._accuracy(new)
    app.win._accuracy(None)
    assert not said
    app.win._accuracy(old)
    assert said == [app.t("acc_no_recording")] and opened == [None] + ["20261201-100500"] * 3


def test_accuracy_dialog_measures_and_switches_the_model(app, monkeypatch):
    from ucap import accuracy, player, storage
    from ucap.ui.dialogs import AccuracyDialog
    monkeypatch.setattr(player, "play", lambda *a: True)
    monkeypatch.setattr(app, "has_key", lambda: True)
    for i in range(6):
        (storage.audio_dir() / f"20261201-10000{i}.wav").write_bytes(b"RIFF")
    app.history.items = [{"time": "2026-12-01 10:00:07", "app": "", "text": "halo dunia"}]
    d = AccuracyDialog(app.win)
    assert d.text.toPlainText() == "halo dunia" and not d.run.isEnabled()
    d._skip()
    for _ in range(5):
        d.text.setPlainText("halo dunia")
        d._save()
    assert d.file is None and d.run.isEnabled()
    monkeypatch.setattr(accuracy, "compare", lambda pool, models, items, *a: [
        {"model": "gemini-3.8-flash", "twice": False, "wrong": 0.1, "secs": 1.0},
        {"model": models[0], "twice": True, "wrong": 0.3, "secs": 0.5}])
    d._compare()
    name, call = app.q.get(timeout=5)
    call()
    assert "10%" in d.result.text() and not d.use.isHidden()
    assert d.table.item(1, 0).text() == "gemini-3.5-flash-lite + periksa ulang"
    d.use.click()
    assert app.settings["model"] == "gemini-3.8-flash"


def test_online_meeting_is_offered_once_and_only_when_it_makes_sense(app, monkeypatch):
    from ucap import calls
    toggled, heard = [], {"zoom.exe"}
    clock = {"t": 0.0}
    monkeypatch.setattr(calls, "mic_users", lambda: set(heard))
    monkeypatch.setattr("ucap.app.screen.list_windows", lambda: [])
    monkeypatch.setattr("ucap.app.time.monotonic", lambda: clock["t"])
    monkeypatch.setattr(app, "meeting_toggle", lambda: toggled.append(1))
    monkeypatch.setattr(app, "has_key", lambda: True)

    def look(seconds):
        for _ in range(seconds // 5):
            app._look_for_meeting()
            clock["t"] += 5

    def next_meeting():
        heard.clear()
        look(60)
        heard.add("zoom.exe")
        look(20)

    look(20)
    assert app.offer.isVisible() and "Zoom" in app.offer.title.text() and not toggled
    app.offer.no.click()
    look(600)
    assert not app.offer.isVisible() and not toggled        # no means no for this meeting
    next_meeting()
    app.offer.yes.click()
    assert toggled == [1] and not app.offer.isVisible()
    next_meeting()
    assert app.offer.isVisible()
    heard.clear()
    look(60)
    assert not app.offer.isVisible()                        # over before it was answered
    app.meet = object()
    next_meeting()
    app.meet = None
    look(60)
    assert not app.offer.isVisible()                        # recorded and stopped early: not asked again
    monkeypatch.setattr(app, "has_key", lambda: False)
    next_meeting()
    assert not app.offer.isVisible()                        # without a key there would be no notes
    monkeypatch.setattr(app, "has_key", lambda: True)
    next_meeting()
    app.settings["meeting_offer"] = False
    look(5)
    assert not app.offer.isVisible()                        # switched off, also while the question is open


def test_next_meeting_can_start_while_the_last_one_is_processed(app, monkeypatch):
    from ucap import app as app_mod

    class Session:
        def __init__(self, app, record=None, people=()):
            self.m, self.state = record or app.meetings.new(people), "recording"
        def start(self, device): pass
        def stop(self): self.state = "processing"
        def process(self): pass
        def progress(self): return 0.5
        def elapsed(self): return 0
        loop = None
    monkeypatch.setattr(app_mod, "MeetingSession", Session)
    app.win._meet_people = "Budi,  Sari ,"
    app.offer.ask("Zoom")
    app.meeting_toggle()                                    # started with the hotkey: the question is answered
    first = app.meet
    assert first.m["people"] == ["Budi", "Sari"] and not app.offer.isVisible()
    app.meeting_toggle()
    app.meeting_toggle()
    assert app.meet is not first and set(app.jobs) == {first.m["id"], app.meet.m["id"]}
    first.state = "done"
    first.m["status"] = "done"
    app._on_meeting_done(first.m["id"])
    assert set(app.jobs) == {app.meet.m["id"]}              # the running one is untouched
