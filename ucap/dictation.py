"""One dictation, heard by two. The chosen model writes it while Google's speech model listens on its own. When both
hear the same words, that is the answer. When they differ somebody misheard, and a stronger model listens again with
both versions in front of it. The speech model knows no Hokkien, so there the stronger model is the second listener.
"""
from __future__ import annotations

import queue
import re
import threading

from . import gemini_client as gc
from .errors import UcapError
from .snippets import clean_output, split_words
from .transcriber import SPEECH_LANGS, SPEECH_MODEL, parse_speech

STRONG = ["gemini-3.8-flash", "gemini-3.6-flash"]
QUICK_S, STRONG_S = 2, 8  # how long the user waits for a second listener; long recordings get more time
FILLERS = {"eh", "emm", "ehm", "hm", "hmm", "mm", "um", "uh", "er", "erm"}  # written by one listener, not by the other
SAME = {**dict.fromkeys(("nggak", "enggak", "ngga", "engga", "ga"), "gak"), **dict.fromkeys(("oke", "okay", "okey"), "ok"),
        **{w: str(i) for line in ("nol satu dua tiga empat lima enam tujuh delapan sembilan sepuluh",
                                  "zero one two three four five six seven eight nine ten")
           for i, w in enumerate(line.split())}}  # one word written in two ways is no reason to listen again
SETTLE = (
    "Two listeners wrote this recording down and do not agree.\nA: {a}\nB: {b}\n"
    "B is a speech recogniser: very reliable in most languages, but it knows no Hokkien and writes it as "
    "similar-sounding words of another language. Listen again and settle every difference by what you hear, not by "
    "which version reads better. Keep the words on which both agree.")

_no_speech_model = threading.Event()  # set once this account turns out not to have it


def _aside(work) -> queue.Queue:
    """Runs `work` next to the caller; the queue gets its result, or None when it failed."""
    box: queue.Queue = queue.Queue()

    def run():
        try:
            box.put(work())
        except Exception:  # noqa: BLE001 - the first listener's answer is enough
            box.put(None)
    threading.Thread(target=run, daemon=True).start()
    return box


def _wait(box: queue.Queue, seconds: float):
    try:
        return box.get(timeout=seconds)
    except queue.Empty:
        return None


def words(text: str) -> list[str]:
    return [SAME.get(w, w) for w in split_words(text.casefold()) if w not in FILLERS]


def heard(answer: str) -> str:
    """The exact words of an answer in the dictation format."""
    m = re.search(r"<heard>(.*?)(?:</heard>|<text>|\Z)", answer or "", re.S)
    return m.group(1).strip() if m else clean_output(answer)


def _speech(wav: bytes, pool, language: str, names) -> str | None:
    """What the speech model hears, word for word. It takes names and terms, but no instructions."""
    from google.genai import types
    if _no_speech_model.is_set():
        return None
    cfg = types.AudioTranscriptionConfig(custom_vocabulary=list(dict.fromkeys(names))[:1000] or None,
                                         language_codes=SPEECH_LANGS.get(language))
    try:
        r = gc.generate(pool, SPEECH_MODEL, None, [types.Part.from_bytes(data=wav, mime_type="audio/wav")],
                        chain=(), blame_key=False, api_version="v1beta",
                        config={"audio_transcription_config": cfg, "temperature": None})
    except UcapError as err:
        if err.code in ("model", "invalid_key"):
            _no_speech_model.set()
        raise
    return " ".join(p["text"] for p in parse_speech(r["resp"])) or r["text"]


def dictate(wav: bytes, pool, model: str, prompt: str, available=None, language: str = "auto", names=(), examples=(),
            twice: bool = True, chain=gc.MODEL_CHAIN) -> dict:
    """Like gemini_client.transcribe, which it falls back to whenever the second listener is slow or unavailable."""
    from google.genai import types

    def strong(instruction: str = gc.USER_INSTRUCTION) -> dict | None:
        models = [m for m in STRONG if not available or m in available]
        if not models:
            return None
        r = gc.transcribe(wav, pool, models[0], prompt, available, instruction=instruction, chain=models[1:],
                          examples=examples, config={"thinking_config": types.ThinkingConfig(thinking_level="low")})
        return {**r, "switched": False} if clean_output(r["text"]) else None  # "switched" is about the user's choice

    patience = STRONG_S + len(wav) / 32000 * 0.1  # 16 kHz, 16 bit: 32000 bytes are a second
    hokkien = language in ("nan", "nan_mdn")
    if hokkien and model in STRONG:
        twice = False  # it would only hear itself
    second = _aside(strong if hokkien else lambda: _speech(wav, pool, language, names)) if twice else None
    first = gc.transcribe(wav, pool, model, prompt, available, chain=chain, examples=examples)
    if second is None:
        return first
    other = _wait(second, patience if hokkien else QUICK_S)
    if hokkien or other is None:
        return other or first
    a = heard(first["text"])
    if words(a) == words(other):
        return first
    return _wait(_aside(lambda: strong(gc.USER_INSTRUCTION + "\n\n" + SETTLE.format(a=a, b=other))), patience) or first
