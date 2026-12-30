"""Two listeners per dictation: when is the first one believed, when does the stronger model decide, and what happens
when a listener is missing. Gemini is replaced by a stand-in that answers per model."""
import time
from types import SimpleNamespace as NS

import pytest

from ucap import dictation, gemini_client as gc, hokkien
from ucap.errors import UcapError

LITE, STRONG, SPEECH = "gemini-3.5-flash-lite", "gemini-3.8-flash", "gemini-transcribe-1"
WAV = b"\0" * 64000  # 2 s


def both(heard, text=None):
    return f"<heard>{heard}</heard>\n<text>{text or heard}</text>"


@pytest.fixture
def ask(monkeypatch):
    """ask(answers, **how) -> (result, requests); an answer is a text, an error code, or (seconds, text)."""
    dictation._no_speech_model.clear()
    seen, answers = [], {}

    def generate(pool, model, prompt, contents, *a, **k):
        seen.append((model, contents, k))
        answer = answers.get(model, "busy")
        if isinstance(answer, tuple):
            time.sleep(answer[0])
            answer = answer[1]
        if answer in ("busy", "model", "invalid_key", "quota"):
            raise UcapError(answer)
        return {"text": answer, "resp": NS(candidates=[]), "model": model, "label": "A", "switched": model != LITE}

    monkeypatch.setattr(gc, "generate", generate)

    def run(given, **how):
        seen.clear()
        answers.clear()
        answers.update(given)
        r = dictation.dictate(WAV, None, LITE, "SYS", **how)
        return r, [m for m, *_ in seen], seen
    yield run
    dictation._no_speech_model.clear()


def test_agreement_is_believed_at_once(ask):
    r, models, _ = ask({LITE: both("Eh besok jam 5 nggak bisa, um, oke?", "Besok jam 5 nggak bisa, oke?"),
                        SPEECH: "besok jam lima enggak bisa okay"})
    assert r["text"].endswith("<text>Besok jam 5 nggak bisa, oke?</text>")   # two ways to write the same words
    assert sorted(models) == [LITE, SPEECH]


def test_difference_is_settled_by_the_stronger_model_with_both_versions(ask):
    r, models, seen = ask({LITE: both("kirim ke Bandung"), SPEECH: "kirim ke Bandungan",
                           STRONG: both("kirim ke Bandungan")}, names=["Bandungan", "Bandungan"])
    assert gc.OUTPUT_FORMAT and r["model"] == STRONG and "Bandungan" in r["text"] and r["switched"] is False
    assert models[-1] == STRONG
    question = seen[-1][1][1]
    assert "A: kirim ke Bandung\n" in question and "B: kirim ke Bandungan\n" in question
    assert seen[-1][2]["config"]["thinking_config"].thinking_level.value.lower() == "low"
    speech = next(k for m, _, k in seen if m == SPEECH)
    assert speech["config"]["audio_transcription_config"].custom_vocabulary == ["Bandungan"]
    assert speech["api_version"] == "v1beta" and speech["blame_key"] is False


def test_first_answer_stands_when_the_others_fail_or_are_slow(ask, monkeypatch):
    first = both("halo dunia")
    assert ask({LITE: first, SPEECH: "halo dunya", STRONG: "busy"})[0]["text"] == first
    assert ask({LITE: first, SPEECH: "halo dunya", STRONG: both("")})[0]["text"] == first      # heard nothing at all
    assert ask({LITE: first, SPEECH: "busy"})[1].count(STRONG) == 0
    monkeypatch.setattr(dictation, "QUICK_S", 0.05)
    start = time.monotonic()
    assert ask({LITE: first, SPEECH: (1.0, "halo dunya"), STRONG: both("lain")})[0]["text"] == first
    monkeypatch.setattr(dictation, "STRONG_S", 0.05)
    assert ask({LITE: first, SPEECH: "halo dunya", STRONG: (1.0, both("lain"))}, language="id")[0]["text"] == first
    assert time.monotonic() - start < 1.0
    with pytest.raises(UcapError):
        ask({LITE: "quota", SPEECH: "halo"})


@pytest.mark.parametrize("code", ["model", "invalid_key"])
def test_account_without_the_speech_model_is_asked_once(ask, code):
    first = both("halo")
    assert ask({LITE: first, SPEECH: code})[1] != [LITE]
    assert ask({LITE: first, SPEECH: code})[1] == [LITE]


def test_hokkien_is_heard_by_the_stronger_model_not_by_the_speech_model(ask):
    r, models, seen = ask({LITE: both("bola kaki low"), STRONG: both("wa ai khi lo")}, language="nan_mdn")
    assert "wa ai khi lo" in r["text"] and sorted(models) == [LITE, STRONG]
    assert all(c[1] == gc.USER_INSTRUCTION for _, c, _ in seen)               # it listens on its own
    assert "bola" in ask({LITE: both("bola kaki low"), STRONG: "busy"}, language="nan_mdn")[0]["text"]
    assert ask({LITE: both("halo")}, language="nan_mdn", available=[LITE])[1] == [LITE]   # not offered to this account
    seen = ask({LITE: both("halo")}, language="nan_mdn")[2]
    assert dictation.dictate(WAV, None, LITE, "SYS", language="nan_mdn", twice=False)["text"] == both("halo") and seen


def test_strong_model_as_the_users_choice_does_not_listen_twice_to_hokkien(monkeypatch):
    asked = []
    monkeypatch.setattr(gc, "transcribe", lambda wav, pool, model, *a, **k: asked.append(model) or {"text": both("wa")})
    dictation.dictate(WAV, None, STRONG, "SYS", language="nan_mdn")
    assert asked == [STRONG]


def test_switched_off_means_one_request(ask):
    assert ask({LITE: both("halo"), SPEECH: "hai"}, twice=False)[1] == [LITE]


def test_tone_marks_never_reach_the_chat_spelling():
    for wrong, right in (("Lu tàng e lak bui.", "Lu tang e lak bui."), ("Chia̍h-pá bōe?", "Ciak pa boe?"),
                         ("Ba̍k-chiu thiàⁿ, m̄-cai án-chóaⁿ.", "Bakciu thia, emcai ancua."),
                         ("Rapat di Café Chloé", "Rapat di Cafe Chloe")):
        assert hokkien.plain(wrong, "nan_mdn") == right
    assert hokkien.plain("Besok wa bô-êng karena ada meeting.", "auto") == "Besok wa bo eng karena ada meeting."
    for other in ("Je vais à la plage, où es-tu ?", "Tôi là sinh viên.", "Wa ciak liau, à propos, déjà vu.",
                  "我们明天开会。(Wǒmen míngtiān kāihuì.)", "José ke São Paulo"):
        assert hokkien.plain(other, "auto") == other                          # other languages keep their accents
    assert hokkien.plain("Lú tàng", "nan") == "Lú tàng" and hokkien.plain("Lú tàng", "id") == "Lú tàng"
