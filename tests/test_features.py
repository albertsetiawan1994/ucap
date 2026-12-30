from datetime import date
from types import SimpleNamespace

import pytest

from ucap import gemini_client as gc
from ucap import meetings, storage, transcriber
from ucap.errors import UcapError
from ucap.commands import split_send
from ucap.hotkey import HotkeyListener, HotkeyMachine
from ucap.styles import style_for_app


# ---- voice "send" command ----
def test_split_send_strips_trailing_phrase():
    assert split_send("Oke, aku otw ya. Tekan enter") == ("Oke, aku otw ya.", True)
    assert split_send("see you at 5, press enter.") == ("see you at 5", True)
    assert split_send("Tolong kirim pesan ini ke Budi") == ("Tolong kirim pesan ini ke Budi", False)
    assert split_send("press Enter") == ("", True)
    assert split_send("") == ("", False)


def test_style_off_is_accepted_per_app_only():
    assert style_for_app("game.exe", {"game.exe": "off"}, "casual") == "off"
    assert style_for_app("x.exe", {}, "off") == "casual"  # 'off' is never a default style


# ---- stats ----
def test_stats_summary_and_streak(tmp_path):
    st = storage.Stats(tmp_path / "stats.json")
    st.add(60, 30, "2026-11-22")
    st.add(120, 60, "2026-11-23")
    st.add(30, 15, "2026-11-24")
    st.add(10, 5, "2026-11-10")
    s = st.summary(date(2026, 11, 24))
    assert s["words_total"] == 220 and s["count_total"] == 4
    assert s["words_today"] == 30 and s["words_week"] == 210
    assert s["streak"] == 3 and round(s["wpm"]) == 120
    assert storage.Stats(tmp_path / "stats.json").summary(date(2026, 11, 24))["words_total"] == 220  # persisted
    assert st.summary(date(2026, 11, 26))["streak"] == 0  # gap of 2 days breaks it
    assert storage.Stats(tmp_path / "none.json").summary(date(2026, 11, 24))["wpm"] == 0


# ---- export / import ----
def test_export_excludes_secrets_and_import_validates(tmp_path):
    s = storage.Settings(tmp_path / "s.json")
    s["keys"].append({"id": "1", "label": "A", "enabled": True, "invalid": False})
    s["dictionary"] = ["Kubernetes"]
    data = storage.export_settings(s)
    assert "keys" not in data and "model_list" not in data and data["dictionary"] == ["Kubernetes"]
    t = storage.Settings(tmp_path / "t.json")
    applied = storage.import_settings(t, {**data, "keys": [{"id": "9"}], "language": 5, "snippets": ["bad"],
                                          "bogus": 1})
    assert t["dictionary"] == ["Kubernetes"] and t["keys"] == [] and t["language"] == "auto"
    assert t["snippets"] == [] and "dictionary" in applied and "bogus" not in applied


# ---- command mode prompt / generate ----
def test_command_prompt_and_instruction():
    p = gc.build_command_prompt("casual", ["Kubernetes"])
    assert "spoken instruction" in p and "ONLY the resulting text" in p and "- Kubernetes" in p
    assert "never translate" not in p.lower()  # translating is a normal voice command
    assert "<<<\nhalo\n>>>" in gc.command_instruction("halo")


class _Pool:
    def __init__(self):
        self.k = [{"id": "1", "label": "A"}]

    def usable(self): return self.k
    def blocked_until(self, *_): return 0
    def count(self, *_): pass
    def secret_of(self, _): return "s"


def test_generate_passes_text_contents_and_custom_timeout():
    seen = {}

    def factory(_):
        def gen(**kw):
            seen.update(kw)
            return SimpleNamespace(text=" hi ")
        return SimpleNamespace(models=SimpleNamespace(generate_content=gen))

    r = gc.generate(_Pool(), "m", "SYS", ["q"], client_factory=factory, timeout_ms=120_000, budget_s=300)
    assert r["text"] == "hi" and seen["contents"] == ["q"]
    assert seen["config"].http_options.timeout == 120_000


# ---- meetings ----
OLD = [{"id": "a", "title": "Anggaran", "started": "2026-11-01", "secs": 60, "summary": "bahas biaya",
        "transcript": "x" * 50},
       {"id": "b", "title": "Desain", "started": "2026-11-02", "secs": 60, "summary": "bahas logo",
        "transcript": "Pak Budi setuju logo biru " + "y" * 50}]                 # records made before version 1.4


def new_meeting(**fields):
    return {"id": "c0ffee01", "title": "Gudang", "started": "2026-12-02 09:00", "secs": 600, "summary": "",
            "status": "done", "people": [], "names": {}, "guessed": [], "failed": [], "upto": 600.0, "models": [],
            "turns": [[5.0, 65.0, "S1", "id", "Harga naik dua belas persen."],
                      [66.0, 90.0, "S2", "nan", "Wa bo ai."], [400.0, 420.0, "ME", "id", "Baik."]], **fields}


def test_meeting_store_roundtrip(tmp_path):
    ms = meetings.MeetingStore(tmp_path / "m.json")
    m = ms.new(["Budi"])
    (ms.folder(m["id"])).mkdir(parents=True)
    again = meetings.MeetingStore(tmp_path / "m.json")
    assert again.items[0]["people"] == ["Budi"] and [x["id"] for x in again.mark_interrupted()] == [m["id"]]
    assert again.items[0]["status"] == "incomplete" and again.mark_interrupted() == []
    ms.remove(m["id"])
    assert ms.items == [] and not ms.folder(m["id"]).exists()
    for bad in ("..", "a/b", ""):
        with pytest.raises(ValueError):
            ms.folder(bad)                                       # an id can never point outside the folder


def test_old_audio_is_deleted_but_never_of_an_unfinished_meeting(tmp_path):
    import os
    ms = meetings.MeetingStore(tmp_path / "m.json")
    done, fresh, unfinished = ms.new(), ms.new(), ms.new()
    for m, status, age in ((done, "done", 15), (fresh, "done", 13), (unfinished, "incomplete", 90)):
        m["status"] = status
        f = ms.folder(m["id"]) / "audio.mp3"
        f.parent.mkdir(parents=True)
        f.write_bytes(b"x")
        os.utime(f, (f.stat().st_mtime - age * 86400,) * 2)
    ms.prune_audio()
    assert [ms.folder(m["id"]).exists() for m in (done, fresh, unfinished)] == [False, True, True]


def test_parse_title():
    assert meetings.parse_title("# Rapat Q4\n\n- a") == "Rapat Q4"
    assert meetings.title_of({"title": "", "started": "2026-12-01 10:00"}) == "Rapat 2026-12-01 10:00"


def test_transcript_shows_speaker_time_language_and_gaps():
    text = meetings.transcript_text(new_meeting(names={"S1": "Budi"}, failed=[[500.0, 600.0]]))
    assert "[00:05] Budi (Indonesia): Harga naik" in text and "[01:06] Pembicara 2 (Hokkien): Wa bo ai." in text
    assert "[01:30-06:40] tidak ada ucapan" in text and "[08:20-10:00] belum ditranskripsi" in text
    assert "[06:40] Anda (Indonesia): Baik." in text
    assert "[06:40] You (Indonesian)" in meetings.transcript_text(new_meeting(), "en")
    assert meetings.language_shares(new_meeting()) == "Indonesia 77%, Hokkien 23%"
    assert meetings.transcript_text(OLD[0]) == "x" * 50


def test_naming_a_speaker_also_corrects_the_notes():
    m = new_meeting(summary="Pembicara 2 menolak. Pembicara 21 diam. **Pembicara 2** - kirim data", guessed=["S2"])
    meetings.rename_speakers(m, {"S2": " Bu Sari ", "S1": ""})
    assert m["summary"] == "Bu Sari menolak. Pembicara 21 diam. **Bu Sari** - kirim data"
    assert m["names"] == {"S2": "Bu Sari"} and m["guessed"] == []
    meetings.rename_speakers(m, {"S2": ""})
    assert "**Pembicara 2** - kirim data" in m["summary"] and m["names"] == {}


def test_context_prefers_relevant_transcripts_within_budget():
    ctx = meetings.build_context(OLD, "siapa yang setuju logo biru?", budget=200)
    assert "bahas biaya" in ctx and "bahas logo" in ctx          # notes always included
    assert "Pak Budi setuju" in ctx and "x" * 50 not in ctx      # budget keeps only the relevant transcript
    many = [new_meeting(id=f"{i:08x}", summary="n" * 900, started=f"2026-01-{i + 1:02d}") for i in range(30)]
    ctx = meetings.build_context(many, "apa?", budget=10_000)
    assert len(ctx) < 13_000 and all(m["id"] in ctx for m in many)           # bounded, yet every meeting is mentioned
    assert ctx.count("n" * 900) == 5 and ctx.index("2026-01-30") < ctx.index("2026-01-01")
    ctx = meetings.build_context(OLD, "who approved it?")        # no shared word: transcripts are still sent
    assert "Pak Budi setuju" in ctx and "x" * 50 in ctx
    assert ctx.index("Transcript of #b") < ctx.index("Transcript of #a")     # newest first


def test_questions_know_today_and_the_chat_so_far():
    import time
    assert time.strftime("%Y-%m-%d") in meetings.qa_prompt()
    assert meetings.chat_so_far([]) == ""
    past = meetings.chat_so_far([(f"q{i}", f"a{i}") for i in range(9)])
    assert "Q: q8\nA: a8" in past and "q2" not in past           # the last six


def test_sources_become_links():
    items = [new_meeting(title="Harga [final]")]
    out = meetings.link_sources("Naik 12% [#c0ffee01 1:02:05]. Setuju [#c0ffee01]. Palsu [#deadbeef 00:01].", items)
    assert out == "Naik 12% ([Harga final, 1:02:05](m:c0ffee01:3725)). Setuju ([Harga final](m:c0ffee01:)). Palsu ."
    assert meetings.link_sources("Naik [#c0ffee01 1:02:05].", items, items[0]) == "Naik ([1:02:05](m:c0ffee01:3725))."
    assert meetings.link_times("- a [12:34]\n- b [x](t:1)") == "- a [12:34](t:754)\n- b [x](t:1)"


def test_notes_request_carries_earlier_promises_but_not_ai_suggestions():
    before = new_meeting(id="aaaa0001", started="2026-12-01 09:00", title="Gudang I",
                         summary="# Gudang I\n## Tindak lanjut\n- **Budi** - kirim harga [01:00]\n"
                                 "## Saran tindak lanjut (AI)\n- Saran: cek stok")
    later = new_meeting(id="aaaa0003", started="2026-12-09 09:00", title="Nanti", summary="rahasia nanti")
    text = meetings.notes_request(new_meeting(people=["Budi"]), [later, new_meeting(), before])
    assert "kirim harga" in text and "Gudang I (2026-12-01 09:00)" in text and "People expected: Budi" in text
    assert "Saran: cek stok" not in text and "rahasia nanti" not in text
    assert "Harga naik dua belas persen" in text and "Hokkien 23%" in text


def test_prompts_mention_language_and_dictionary():
    assert "- Budi" in transcriber.turns_prompt("id", ["Budi"]) and "- Budi" in transcriber.check_prompt("id", ["Budi"])
    assert "action items" in meetings.summary_prompt().lower()
    assert "not in the notes" in meetings.qa_prompt().lower()


# ---- hotkey listener with several machines ----
def test_listener_feeds_every_machine():
    log = []
    m1 = HotkeyMachine("ctrl+windows", lambda m: log.append(("d", m)), lambda: None, lambda r: None)
    m2 = HotkeyMachine("ctrl+alt", lambda m: log.append(("c", m)), lambda: None, lambda r: None)
    ln = HotkeyListener([m1, m2])
    for name in ("ctrl", "alt"):
        ln._on_event(SimpleNamespace(scan_code=1, name=name, event_type="down"))
    assert log == [("c", "hold")]


# ---- selection capture ----
class _Clip:
    def __init__(self, text):
        self.text = text

    def snapshot(self): return self.text
    def set_text(self, t): self.text = t
    def get_text(self): return self.text
    def restore(self, snap): self.text = snap


def test_copy_selection_returns_selected_text_and_restores_clipboard():
    from ucap import inserter
    clip = _Clip("old")
    sel = inserter.copy_selection(clip, lambda: clip.set_text("dipilih") or True, sleep=lambda _: None)
    assert sel == "dipilih" and clip.text == "old"
    clip = _Clip("old")
    assert inserter.copy_selection(clip, lambda: True, sleep=lambda _: None) == "" and clip.text == "old"


# ---- hotkey conflicts ----
def test_combos_conflict_same_or_subset():
    from ucap.hotkey import combos_conflict
    assert combos_conflict("ctrl+alt", "alt+ctrl")
    assert combos_conflict("ctrl+windows", "ctrl+windows+shift")  # one fires inside the other
    assert not combos_conflict("ctrl+windows", "alt+windows")
    assert not combos_conflict("alt+windows", "alt+shift+z")


# ---- meeting list helpers ----
def test_search_and_markdown():
    ms = [{"id": "a", "title": "Anggaran", "summary": "biaya", "transcript": "x", "started": "d", "secs": 60},
          {"id": "b", "title": "Desain", "summary": "logo", "transcript": "Pak Budi setuju", "started": "d", "secs": 60}]
    assert [m["id"] for m in meetings.search(ms, "budi")] == ["b"]
    assert [m["id"] for m in meetings.search(ms, "  ")] == ["a", "b"]
    md = meetings.to_markdown(ms[1])
    assert md.startswith("# Desain") and "logo" in md and "Pak Budi setuju" in md


# ---- audio folder ----
def test_prune_audio_keeps_newest_and_corrected(tmp_path, monkeypatch):
    import os
    monkeypatch.setenv("APPDATA", str(tmp_path / "data"))
    (storage.data_dir() / "accuracy.json").write_text('{"0.wav": {"text": "halo", "wrong": 1}}', encoding="utf-8")
    for i in range(5):
        f = tmp_path / f"{i}.wav"
        f.write_bytes(b"x")
        os.utime(f, (i, i))
    storage.prune_audio(tmp_path, limit=2)
    assert sorted(p.name for p in tmp_path.glob("*.wav")) == ["0.wav", "3.wav", "4.wav"]


# ---- system audio ----
def _rms(x):
    import numpy as np
    return float(np.sqrt((x.astype(float) ** 2).mean()))


def test_resampling_keeps_speech_and_does_not_fold_high_sounds_into_it():
    import numpy as np
    from ucap import audio
    t = np.arange(48000) / 48000
    for freq, low, high in ((1000, 6900, 7200), (14000, 0, 50)):               # 14 kHz would come back as 10 kHz
        x = (np.sin(2 * np.pi * freq * t) * 10000).astype(np.int16)
        out = audio.Resampler(48000, 24000)(np.stack([x, x], axis=1))
        assert abs(out.size - 24000) <= 1 and low <= _rms(out[500:-500]) <= high
    x = (np.random.default_rng(0).standard_normal(44100) * 3000).astype(np.int16)
    whole, stream = audio.Resampler(44100, 24000)(x), audio.Resampler(44100, 24000)
    parts = np.concatenate([stream(x[i:i + 777]) for i in range(0, x.size, 777)])
    assert np.array_equal(parts, whole[:parts.size]) and whole.size - parts.size <= 1      # no seams


def test_quiet_microphone_is_raised_only_while_the_speakers_are_silent():
    import numpy as np
    from ucap import audio
    rng, block = np.random.default_rng(0), 2400
    noise = lambda level: (rng.standard_normal(block * 40) * level).astype(np.int16)  # noqa: E731
    quiet, silence, loud = noise(300), np.zeros(block * 40, np.int16), noise(4000)
    out, levels = audio.Mixer()(quiet, silence, block)
    assert _rms(out[block * 5:]) > 5 * _rms(quiet) and levels.shape == (40, 2) and levels[:, 1].max() == 0
    with_echo, _ = audio.Mixer()(noise(300), loud, block)
    alone, _ = audio.Mixer()(silence, loud, block)
    assert abs(_rms(with_echo[block * 5:]) - _rms(alone[block * 5:])) < 0.05 * _rms(alone[block * 5:])


def test_last_days_fills_gaps(tmp_path):
    st = storage.Stats(tmp_path / "s.json")
    st.add(40, 10, "2026-11-22")
    st.add(5, 2, "2026-11-24")
    days = st.last_days(4, date(2026, 11, 24))
    assert [(d.isoformat(), w) for d, w in days] == [("2026-11-21", 0), ("2026-11-22", 40), ("2026-11-23", 0),
                                                      ("2026-11-24", 5)]


# ---- dictionary suggestions / languages ----
def test_suggest_terms_ignores_sentence_starts_and_known():
    from ucap.dictionary import suggest_terms
    texts = ["Besok kita bahas Kubernetes dengan Budi.", "Kirim ke Budi soal Kubernetes. Halo semuanya.",
             "Halo, Budi sudah tahu. Halo lagi", "pakai iPhone dan iPhone lain"]
    assert suggest_terms(texts, ["budi"]) == ["Kubernetes", "iPhone"]  # Halo only starts sentences; Budi known


def test_language_rule_covers_more_languages():
    assert "uses Japanese" in gc.build_system_prompt("ja", "casual")
    assert "uses Indonesian" in gc.build_system_prompt("id", "casual")
    assert "code-switching" in gc.build_system_prompt("zz", "casual")


# ---- window context / code editors ----
def test_prompt_window_title_and_code_mode():
    from ucap.styles import is_code_editor
    p = gc.build_system_prompt("auto", "casual", window_title='Budi "Ketua" - WhatsApp\n' + "x" * 300)
    assert "Budi 'Ketua' - WhatsApp" in p and "never copy it" in p and "x" * 121 not in p
    assert "code editor" not in p and "Context" not in gc.build_system_prompt("auto", "casual")
    assert "user_id" in gc.build_system_prompt("auto", "casual", code=True)
    assert is_code_editor("Code.exe") and not is_code_editor("WhatsApp.exe") and not is_code_editor("")


# ---- update check ----
def test_update_check():
    from ucap import updater
    rel = {"tag_name": "v1.2.0", "html_url": "https://github.com/me/ucap/releases/tag/v1.2.0"}
    assert updater.check("1.1.0", "me/ucap", lambda url: rel) == {"version": "1.2.0", "url": rel["html_url"]}
    assert updater.check("1.2.0", "me/ucap", lambda url: rel) is None              # same version
    assert updater.check("1.1.0", "", lambda url: rel) is None                     # no repo configured
    assert updater.check("1.1.0", "me/ucap", lambda url: {**rel, "html_url": "https://evil.example/x"}) is None

    def boom(url):
        raise OSError("offline")
    assert updater.check("1.1.0", "me/ucap", boom) is None
    assert updater.parse_version("v2") == (2, 0, 0) and updater.parse_version("beta") == ()


# ---- speakers / AI suggestions / meeting window ----
def test_names_come_only_from_cues_and_samples_are_explained():
    p = transcriber.names_prompt(["Pak Budi", "Sari"])
    assert "silakan Pak Budi" in p and "no name is better than a wrong name" in p and "Pak Budi, Sari" in p
    assert "S1, ME" in transcriber.turns_prompt("id", voices=["S1", "ME"])
    assert "voice samples" not in transcriber.turns_prompt("id")


def test_summary_prompt_has_participants_and_ai_suggestions():
    p = meetings.summary_prompt()
    assert "## Peserta" in p and "## Saran tindak lanjut (AI)" in p and "suggestion" in p.lower()


def test_pick_meeting_window():
    from ucap.screen import pick_meeting_window
    wins = [(1, "chrome.exe", "Docs - Google Chrome"), (2, "chrome.exe", "Meet - abc-defg-hij - Google Chrome"),
            (3, "Zoom.exe", "Zoom Meeting")]
    assert pick_meeting_window(wins) == 3                      # a meeting app beats a browser tab
    assert pick_meeting_window(wins[:2]) == 2
    assert pick_meeting_window([(8, "chrome.exe", "Meet \u2013 abc-defg-hij - Google Chrome")]) == 8   # with a dash
    assert pick_meeting_window(wins[:1]) == 0
    chats = [(4, "WhatsApp.Root.exe", "WhatsApp"), (5, "ms-teams.exe", "Chat | Microsoft Teams"),
             (6, "chrome.exe", "Zoom pricing - Google Chrome")]
    assert pick_meeting_window(chats) == 0                     # open chat apps / random tabs are never captured
    assert pick_meeting_window(chats + [(7, "ms-teams.exe", "Meeting with Sari | Microsoft Teams")]) == 7


def test_pick_meeting_window_whole_words_only():
    from ucap.screen import pick_meeting_window
    chats = [(1, "ms-teams.exe", "Chat | Callum Smith | Microsoft Teams"),
             (2, "slack.exe", "Slack | meeting-notes | Acme"),
             (3, "ms-teams.exe", "Rapat Mingguan (Saluran) | Microsoft Teams"),
             (4, "slack.exe", "Slack | rapat | Acme")]
    assert pick_meeting_window(chats) == 0
    assert pick_meeting_window(chats + [(5, "slack.exe", "Huddle in #general | Slack")]) == 5
    assert pick_meeting_window([(6, "ms-teams.exe", "Meeting with Sari | Microsoft Teams")]) == 6


def test_qa_prompt_flags_ai_suggestions():
    assert "Saran tindak lanjut (AI)" in meetings.qa_prompt() and "not decisions" in meetings.qa_prompt()


# ---- Hokkien, mixed languages, romanization ----
def test_hokkien_and_mixed_language_rules():
    p = gc.build_system_prompt("nan", "casual")
    assert "Hokkien" in p and "Never translate" in p and "Chinese characters" in p
    auto = gc.build_system_prompt("auto", "casual")
    assert "code-switching" in auto and "own script" in auto and "Hokkien" in auto
    assert "other languages stay" in gc.build_system_prompt("ja", "casual")


def test_romanization_rule_only_when_on():
    on = gc.build_system_prompt("auto", "casual", romanize=True)
    assert "Pinyin" in on and "(Wǒmen" in on
    # tone-marked Hokkien romanization belongs to the Chinese-character mode, not to the chat spelling
    assert "Pe̍h-ōe-jī with tone marks" in gc.romanize_rule("nan")
    assert not any("Pe̍h-ōe-jī" in gc.build_system_prompt(x, "casual", romanize=True) for x in ("auto", "nan_mdn"))
    assert "Pinyin" not in gc.build_system_prompt("auto", "casual")
    assert "Pinyin" in transcriber.turns_prompt("zh", romanize=True)
    assert "Pinyin" in transcriber.check_prompt(romanize=True) and "Pinyin" not in transcriber.check_prompt()
    assert "Pinyin" in meetings.summary_prompt(romanize=True) and "Pinyin" not in meetings.summary_prompt()


def test_count_words_handles_scripts_without_spaces():
    from ucap.snippets import count_words
    assert count_words("Halo semua, apa kabar?") == 4
    assert count_words("我们明天开会。(Wǒmen míngtiān kāihuì.)") == 6      # 6 hanzi; romanization not counted twice
    assert count_words("今日は雨です (Kyō wa ame desu)") == 6
    assert count_words("Rapat jam 5 (lihat lampiran)") == 5              # normal parentheses still count
    assert count_words("") == 0
    assert count_words("Привет всем. (Privet vsem.)") == 2              # period before the bracket
    assert count_words("我们明天开会. (Wǒmen míngtiān kāihuì.)") == 6


def test_medan_hokkien_is_latin_and_mixed():
    p = gc.build_system_prompt("nan_mdn", "casual")
    assert "Medan" in p and "Penang" in p and "Never write Chinese characters" in p
    assert "kamsia" in p and "Indonesian and English words keep" in p
    assert "Medan" in gc.build_system_prompt("auto", "casual")          # auto also writes Indonesian Hokkien in Latin
    assert "Medan" in transcriber.turns_prompt("nan_mdn") and "Medan" in transcriber.check_prompt("nan_mdn")
    from ucap.ui.settings_window import LANGS
    assert LANGS.index("nan_mdn") == LANGS.index("nan") + 1


# ---- dropped / quiet words, Hokkien meaning ----
def test_quiet_audio_is_boosted_but_loud_audio_untouched():
    import numpy as np
    from ucap import audio
    rng = np.random.default_rng(1)
    quiet = (rng.standard_normal(audio.SAMPLE_RATE) * 400).astype(np.int16)
    boosted = audio.normalize(quiet)
    assert boosted.dtype == np.int16 and np.abs(boosted).max() > 3 * np.abs(quiet).max()
    assert np.abs(boosted.astype(np.int32)).max() <= 32767
    loud = (rng.standard_normal(audio.SAMPLE_RATE) * 9000).astype(np.int16)
    assert np.array_equal(audio.normalize(loud), loud)                  # never turned down
    assert audio.normalize(np.zeros(10, np.int16)).tolist() == [0] * 10
    assert audio.is_usable(quiet)                                      # soft speech is not thrown away


def test_prompts_never_drop_words_and_keep_particles():
    p = gc.build_system_prompt("auto", "casual")
    assert "Never drop words" in p and "lah" in p and "best guess" in p
    assert "Never drop words" in transcriber.turns_prompt("auto")


def test_hokkien_meaning_hint_in_edits_and_notes():
    c = gc.build_command_prompt("casual", [], "nan_mdn")
    assert "gua (I)" in c and "similar-looking" in c
    assert "gua (I)" not in gc.build_command_prompt("casual", [], "id")
    assert "gua (I)" in meetings.summary_prompt(language="nan_mdn")
    assert "gua (I)" in meetings.summary_prompt()                       # auto may contain Hokkien too
    assert "gua (I)" not in meetings.summary_prompt(language="id")


def test_hokkien_written_as_spoken_in_auto_and_medan():
    for lang in ("auto", "nan_mdn"):
        p = gc.build_system_prompt(lang, "formal")
        assert "exactly as they were said" in p and "'cai' is not 'cari'" in p and "not fillers" in p
        assert "exactly as they were said" in transcriber.check_prompt(lang)
    assert "exactly as they were said" not in gc.build_system_prompt("id", "casual")


def test_dictation_writes_exact_words_first():
    p = gc.build_system_prompt("en", "formal", ["Kubernetes"], code=True, romanize=True)
    assert p.endswith(gc.OUTPUT_FORMAT) and "<heard>" in gc.USER_INSTRUCTION
    assert "Never put a term from this list in place of a different word" in p
    assert "never rephrase" in transcriber.turns_prompt("id")
    assert "thau ke (boss)" in gc.build_system_prompt("auto", "casual")


def test_automatic_language_knows_as_much_hokkien_as_medan_mode():
    from ucap import hokkien
    for lang in ("auto", "nan_mdn"):
        for p in (gc.build_system_prompt(lang, "casual"), transcriber.check_prompt(lang), transcriber.turns_prompt(lang)):
            assert hokkien.RULE in p and hokkien.WORD_LIST in p
        assert "Batak" in gc.build_system_prompt("auto", "casual")     # any language, not only the usual three
        for p in (gc.build_command_prompt("casual", [], lang), meetings.summary_prompt(language=lang), meetings.qa_prompt(lang)):
            assert hokkien.WORD_LIST in p
    assert not any("cekoe" in gc.build_system_prompt(x, "casual") for x in ("id", "en", "zh", "ms"))
    assert "cekoe" not in meetings.qa_prompt("id")


def test_medan_word_list_is_clean():
    import re
    from ucap import hokkien
    assert sum(words.count("(") for words in hokkien.WORDS.values()) > 900
    assert hokkien.WORD_LIST.isascii()                             # chat spelling: no tone marks, no hanzi
    for topic, words in hokkien.WORDS.items():                      # every word has a meaning, brackets are balanced
        assert re.fullmatch(r"(?:[^()]+ \([^()]+\)(?:, |$))+", words), topic
    listed = set(re.findall(r"[a-z]+", re.sub(r"\([^()]*\)", "", " ".join(hokkien.WORDS.values()).lower())))
    assert not listed & {"lan", "lanciau", "chibai", "cibai", "simi"}   # swear words, or not Medan usage
    assert {"ciak", "hamik", "cumik", "talok", "tongkim", "macai", "emcai", "boe", "boi", "mia"} <= listed
    # spelled without the puff of air that the sound does not have, and the other way round
    assert not listed & {"chua", "chiau", "ciama", "cengkhi"} and {"cua", "ciau", "chiama", "chengkhi"} <= listed


# ---- meeting notes readability ----
def test_summary_prompt_headings_are_bare():
    p = meetings.summary_prompt()
    for h in ("## Peserta", "## Ringkasan", "## Kelanjutan rapat sebelumnya", "## Pembahasan", "## Keputusan",
              "## Tindak lanjut", "## Belum terjawab", "## Saran tindak lanjut (AI)"):
        assert h + "\n" in p + "\n", h                      # heading alone on its line: nothing for Gemini to copy
    assert "Never copy these instructions" in p


def test_clean_summary_strips_echoed_instructions():
    md = ("# Rapat\n## Ringkasan  (3-6 sentences)\nIsi.\n"
          "## Saran tindak lanjut (AI)  (3-5 extra suggestions ... Start each bullet with 'Saran:'.)\n- Saran: x")
    out = meetings.clean_summary(md)
    assert "## Ringkasan\nIsi." in out and "## Saran tindak lanjut (AI)\n- Saran: x" in out
    assert "3-6 sentences" not in out and meetings.clean_summary("## Tindak lanjut\n- a") == "## Tindak lanjut\n- a"


# ---- refused answers, one-shot hotkeys, accuracy test ----
def test_refused_answer_goes_to_the_next_model_instead_of_passing_for_silence():
    asked = []

    def factory(_):
        def gen(**kw):
            asked.append(kw["model"])
            reason = "RECITATION" if len(asked) == 1 else "MAX_TOKENS" if len(asked) == 2 else "STOP"
            return SimpleNamespace(text="separuh" if len(asked) < 3 else "utuh",
                                   candidates=[SimpleNamespace(finish_reason=reason)])
        return SimpleNamespace(models=SimpleNamespace(generate_content=gen))

    r = gc.generate(_Pool(), "a", "S", ["q"], client_factory=factory, chain=("b", "c"))
    assert r["text"] == "utuh" and asked == ["a", "b", "c"]
    asked.clear()
    with pytest.raises(UcapError) as err:
        gc.generate(_Pool(), "a", "S", ["q"], client_factory=factory, chain=())
    assert err.value.code == "refused"


def test_denied_speech_model_does_not_disable_the_key():
    class Denied(Exception):
        code = 403

    def factory(_):
        def gen(**kw):
            raise Denied("PERMISSION_DENIED")
        return SimpleNamespace(models=SimpleNamespace(generate_content=gen))

    pool, marked = _Pool(), []
    pool.mark_invalid = marked.append
    for blame in (False, True):
        with pytest.raises(UcapError):
            gc.generate(pool, "m", None, ["q"], client_factory=factory, chain=(), blame_key=blame)
    assert marked == ["1"]


def test_one_shot_hotkey_runs_once_per_press(monkeypatch):
    import keyboard
    bound = {}
    monkeypatch.setattr(keyboard, "add_hotkey", lambda combo, cb: bound.setdefault("cb", cb))
    ln, ran = HotkeyListener([]), []
    ln.set_extra("meeting", "alt+shift+m", lambda: ran.append(1))
    for _ in range(20):
        bound["cb"]()                                            # Windows repeats a key that is held down
    assert ran == [1]
    ln._on_event(SimpleNamespace(scan_code=50, name="m", event_type="up"))
    bound["cb"]()
    assert ran == [1, 1]


def test_bare_modifiers_are_no_one_shot_hotkey(tmp_path):
    import json
    from ucap.hotkey import is_modifiers_only
    assert is_modifiers_only("ctrl+shift") and is_modifiers_only("left ctrl+alt") and not is_modifiers_only("ctrl+f9")
    f = tmp_path / "s.json"
    f.write_text(json.dumps({"meeting_hotkey": "ctrl+shift", "hotkey": "ctrl+windows"}), encoding="utf-8")
    s = storage.Settings(f)
    assert s["meeting_hotkey"] == "alt+shift+m" and s.reset_hotkeys == ["meeting_hotkey"]
    assert s["hotkey"] == "ctrl+windows"                         # hold-to-talk may be modifiers only
    assert storage.import_settings(s, {"meeting_hotkey": "ctrl+shift"}) == []


def test_wrong_words():
    from ucap.accuracy import wrong_words
    assert wrong_words("Saya mau makan, ya.", "saya mau makan ya") == (0, 4)
    assert wrong_words("wa ai khi lo", "wa ai kilo") == (2, 4)
    assert wrong_words("我们开会。(Wǒmen kāihuì.)", "我们开灰") == (1, 4)
    assert wrong_words("", "halo") == (1, 0) and wrong_words("halo", "") == (1, 1)


def test_accuracy_test_uses_own_corrections_and_no_fallback_model(tmp_path, monkeypatch):
    from ucap import accuracy
    for name in ("20261201-100000", "20261201-100500", "20261201-101000"):
        (tmp_path / f"{name}.wav").write_bytes(b"RIFF")
    c = accuracy.Corrections(tmp_path, tmp_path / "accuracy.json")
    history = [{"time": "2026-12-01 10:05:04", "text": "yang kedua"}, {"time": "2026-12-01 10:00:03", "text": "pertama"}]
    assert [f.stem[-6:] for f in c.files()] == ["101000", "100500", "100000"]
    assert [c.heard_then(f, history) for f in c.files()] == ["", "yang kedua", "pertama"]
    assert [c.recording_of(h).stem[-6:] for h in history] == ["100500", "100000"]
    assert c.recording_of({"time": "2026-12-01 12:00:00", "text": "tanpa rekaman"}) is None
    c.save(c.files()[0], "salah simpan")
    c.save(c.files()[0], "  ")                                      # emptied: the correction is taken back
    c.save(c.files()[1], "yang kedua")
    c.save(c.files()[2], "yang pertama")
    again = accuracy.Corrections(tmp_path, tmp_path / "accuracy.json")
    assert [t for _, t in again.corrected()] == ["yang kedua", "yang pertama"]

    def transcribe(wav, pool, model, prompt, available, chain, examples, **k):
        assert (chain == () or model == "gemini-3.8-flash") and examples == []
        if model == "gemini-3.8-flash":                            # the second listener settles the difference
            return {"text": "<heard>x</heard><text>yang pertama</text>", "switched": False}
        if model == "rusak":
            raise UcapError("busy")
        return {"text": "<heard>x</heard><text>yang kedua</text>"}

    monkeypatch.setattr(gc, "transcribe", transcribe)
    monkeypatch.setattr("ucap.dictation._speech", lambda *a: "y")
    rows = accuracy.compare(None, ["bagus", "rusak"], again, "id", [])
    assert [(r["model"], r["twice"], r["wrong"]) for r in rows] == [
        ("bagus", False, 0.25), ("bagus", True, 0.25), ("rusak", False, None)]
    assert accuracy.compare(None, ["bagus"], again, "id", [], cancelled=lambda: True) == []


def _recordings(folder, n, seconds=2.0):
    import numpy as np
    from ucap.audio import to_wav
    noise = (np.random.default_rng(0).standard_normal(int(16000 * seconds)) * 2000).astype(np.int16)
    for i in range(n):
        (folder / f"20261201-1000{i:02d}.wav").write_bytes(to_wav(noise))


def test_corrected_recordings_become_examples(tmp_path):
    from ucap import accuracy
    _recordings(tmp_path, 10)
    c = accuracy.Corrections(tmp_path, tmp_path / "accuracy.json")
    files = c.files()
    for i, f in enumerate(files[:4]):
        c.save(f, f"kalimat {i}", f"kalimat {i}")
    assert c.examples() == []                                      # one to four examples can do harm
    c.save(files[9], "wa ai khi lo", "bola kaki low")              # the oldest, but Ucap got it wrong
    sounds = c.examples()
    assert [t for *_, t in sounds] == ["wa ai khi lo", "kalimat 0", "kalimat 1", "kalimat 2", "kalimat 3"]
    assert all(mime == "audio/mp3" and len(data) < 0.3 * files[0].stat().st_size for data, mime, _ in sounds)
    assert "wa ai khi lo" not in [t for *_, t in c.examples(without=files[9])]   # a test must not see its answer
    c.save(files[9], "wa ai khi lo ya")                            # edited later, the history is gone: still first
    assert c.examples()[0][2] == "wa ai khi lo ya"
    for f in files[4:9]:
        c.save(f, "lagi", "lagi")
    assert len(c.examples()) == accuracy.EXAMPLES


def test_examples_stay_within_a_minute_and_survive_a_broken_file(tmp_path):
    from ucap import accuracy
    _recordings(tmp_path, 6, seconds=16.0)
    c = accuracy.Corrections(tmp_path, tmp_path / "accuracy.json")
    for f in c.files():
        c.save(f, "teks")
    assert len(c.examples()) == 3                                  # 3 x 16 s; a fourth would exceed 60 s
    accuracy._sound.cache_clear()
    c.files()[0].write_bytes(b"RIFF")
    assert len(c.examples()) == 3


def test_accuracy_file_of_the_first_version_still_works(tmp_path):
    from ucap import accuracy
    _recordings(tmp_path, 1)
    (tmp_path / "accuracy.json").write_text('{"20261201-100000.wav": "halo semua"}', encoding="utf-8")
    c = accuracy.Corrections(tmp_path, tmp_path / "accuracy.json")
    assert [t for _, t in c.corrected()] == ["halo semua"]


def test_accuracy_test_waits_for_a_minute_limit_but_not_for_a_daily_one(tmp_path, monkeypatch):
    from ucap import accuracy
    file, slept, calls = tmp_path / "a.wav", [], []
    file.write_bytes(b"RIFF")
    clock = SimpleNamespace(time=lambda: 1000.0, monotonic=lambda: 0.0, sleep=slept.append)
    monkeypatch.setattr(accuracy, "time", clock)

    def transcribe(*a, **k):
        calls.append(1)
        if len(calls) == 1:
            raise UcapError("quota")
        return {"text": "halo"}

    monkeypatch.setattr(gc, "transcribe", transcribe)
    assert accuracy._hear(SimpleNamespace(earliest_reset=lambda: 1030.0), "m", "p", file, twice=False) == ("halo", 0.0)
    assert slept == [31.0]
    calls.clear()
    with pytest.raises(UcapError):
        accuracy._hear(SimpleNamespace(earliest_reset=lambda: 50_000.0), "m", "p", file, twice=False)
    assert len(slept) == 1


def test_correction_replaces_the_draft_unless_it_looks_invented():
    ok = transcriber._is_better
    assert ok("Saya mau ke gudang besok", "Saya mau ke gudang besok pagi", "id")
    assert not ok("Saya mau ke gudang besok", "Terima kasih sudah menonton", "id")
    assert ok("Bola kaki low", "Wa ai khi lo", "nan")            # drafts of Hokkien are usually wrong
    mixed = ("Bola kaki low, besok saja", "Wa ai khi lo, besok saja ya, soalnya hujan deras")
    assert ok(*mixed, "id, nan") and not ok(*mixed, "id")          # also when most words are Indonesian
    assert [transcriber.short_lang(x) for x in ("id, nan", "cmn-Hans-CN", ["nan", "id"], None)] == ["id", "zh", "nan", ""]
    assert not ok("Bola", "", "nan") and ok("我们开会", "我们开会。(Wǒmen kāihuì.)", "zh")


# ---- devices ----
def test_speaker_recording_fills_gaps_but_not_the_hours_a_pc_slept(monkeypatch):
    import sys

    import numpy as np

    from ucap import audio
    made = {}

    class PyAudio:
        def get_default_wasapi_loopback(self): return {"defaultSampleRate": 48000.0, "maxInputChannels": 2, "index": 7}
        def terminate(self): made["closed"] = True

        def open(self, **kw):
            made.update(kw)
            return SimpleNamespace(stop_stream=lambda: None, close=lambda: None)

    monkeypatch.setitem(sys.modules, "pyaudiowpatch", SimpleNamespace(PyAudio=PyAudio, paInt16=8, paContinue=0))
    clock = {"t": 100.0}
    monkeypatch.setattr(audio.time, "monotonic", lambda: clock["t"])
    rec = audio.LoopbackRecorder(24000)
    rec.start()
    assert made["rate"] == 48000 and made["input_device_index"] == 7

    def play(seconds):
        n = int(48000 * seconds)
        tone = (np.sin(np.arange(n) * 0.05) * 9000).astype(np.int16)
        clock["t"] += seconds
        assert made["stream_callback"](np.repeat(tone, 2).tobytes(), n, None, 0) == (None, 0)

    play(1.0)
    clock["t"] += 2.0                                            # nothing plays: Windows delivers nothing
    play(0.5)
    out = rec.drain()
    assert abs(out.size - 3.5 * 24000) < 50 and _rms(out[int(1.2 * 24000):int(2.8 * 24000)]) == 0
    assert _rms(out[1000:20000]) > 5000 and _rms(out[int(3.05 * 24000):int(3.45 * 24000)]) > 5000
    clock["t"] += 9 * 3600
    assert rec.drain().size == 0                                 # not nine hours of zeros
    play(1.0)
    assert abs(rec.drain().size - 24000) < 50
    rec.stop()
    assert made["closed"]


def test_default_microphone_goes_through_the_windows_mapper(monkeypatch):
    import sys

    from ucap import audio
    opened = []
    devices = [{"name": "Microsoft Sound Mapper - Input", "max_input_channels": 2}, {"name": "Mic", "max_input_channels": 1}]
    sd = SimpleNamespace(query_hostapis=lambda: [{"name": "Other", "devices": [1]}, {"name": "MME", "devices": [0, 1]}],
                         query_devices=lambda i: devices[i],
                         InputStream=lambda **kw: opened.append(kw) or SimpleNamespace(start=lambda: None))
    monkeypatch.setitem(sys.modules, "sounddevice", sd)
    audio.Recorder().start(None, 24000)
    audio.Recorder().start(1)
    devices[0]["name"] = "Something else"
    audio.Recorder().start(None)
    assert [(o["device"], o["samplerate"]) for o in opened] == [(0, 24000), (1, 16000), (None, 16000)]


def test_default_output_can_be_read():
    from ucap import audio
    assert isinstance(audio.default_output(), str)


def test_the_user_is_only_singled_out_in_a_clear_online_meeting():
    import numpy as np

    from ucap.speakers import find_me

    def who(turns, playing):
        levels = np.zeros((6000, 2), int)
        for s, e in playing:
            levels[s * 10:e * 10, 1] = 500
        return find_me([[float(s), float(e), w, "id", "x"] for s, e, w in turns],
                       SimpleNamespace(levels=lambda a, b: levels), 600.0)

    online = [(0, 30, "S1"), (30, 60, "S2"), (60, 90, "S1"), (90, 130, "S3")]
    assert who(online, [(30, 60), (90, 130)]) == "S1"
    assert who([*online, (130, 131, "S9")], [(30, 60), (90, 130)]) == "S1"           # a cough is no second person
    assert who([*online, (130, 160, "S4")], [(30, 60), (90, 130)]) is None           # a colleague at the same PC
    assert who([(0, 300, "S1"), (300, 320, "S2")], [(300, 320)]) is None             # one speaker, one short video
    assert who(online, []) is None                                                   # everybody in one room
