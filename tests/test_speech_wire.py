"""The real Google SDK against a local stand-in that answers in the shape Google documents (aistudio.google.com/docs/
transcribe). Guards the request path and fields, and that a refused speech model falls back without blaming the key."""
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import numpy as np
import pytest

from ucap import gemini_client, transcriber
from ucap.audio import Mixer
from ucap.keypool import KeyPool
from ucap.meeting_audio import MeetingAudio


def _part(text, label, lang, start):
    words = [{"word": w, "startOffset": f"{start + i * 0.4:.3f}s", "endOffset": f"{start + i * 0.4 + 0.3:.3f}s"}
             for i, w in enumerate(text.split())]
    return {"text": text, "audioTranscription": {"text": text, "speakerLabel": label, "languageCode": lang, "words": words}}


SPEECH = [_part("Selamat pagi semua.", "spk:0", "id-ID", 1.1), _part("Good morning.", "spk:1", "en-US", 3.0)]
GENERAL = [{"text": json.dumps([{"s": "00:01", "e": "00:02", "who": "N1", "lang": "id", "text": "Dari model umum."}])}]


@pytest.fixture
def server(monkeypatch):
    from google import genai
    from google.genai import types
    seen = []

    class Handler(BaseHTTPRequestHandler):
        refuse = None  # HTTP status for the speech model

        def do_POST(self):
            seen.append((self.path, json.loads(self.rfile.read(int(self.headers["Content-Length"])))))
            speech = transcriber.SPEECH_MODEL in self.path
            if speech and self.refuse:
                code, out = self.refuse, {"error": {"code": self.refuse, "message": "no", "status": "PERMISSION_DENIED"}}
            else:
                code, out = 200, {"candidates": [{"content": {"role": "model", "parts": SPEECH if speech else GENERAL},
                                                  "finishReason": "STOP"}]}
            data = json.dumps(out).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *a): pass

    srv = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    client = genai.Client(api_key="not-a-real-key",
                          http_options=types.HttpOptions(base_url=f"http://127.0.0.1:{srv.server_port}"))
    monkeypatch.setattr(gemini_client, "_make_client", lambda key: client)
    yield Handler, seen
    srv.shutdown()


@pytest.fixture
def sound(tmp_path):
    a = MeetingAudio(tmp_path / "x")
    a.open()
    x = (np.random.default_rng(0).standard_normal(a.rate * 5) * 2000).astype(np.int16)
    a.write(*Mixer()(x, x * 0, a.rate // 10), last=True)
    a.close()
    return a


def run(sound, language="id"):
    keys = [{"id": "1", "label": "A", "enabled": True}]
    ids = iter(range(1, 9))
    tr = transcriber.Transcriber(KeyPool(keys, lambda _: "not-a-real-key"), "", None, language)
    tr.names = ["Budi", "Kubernetes"]
    return tr.segment(sound, 0.0, 5.0, [], lambda: f"S{next(ids)}"), keys[0], tr


def test_request_and_answer_follow_googles_documentation(server, sound):
    _, seen = server
    turns, _, tr = run(sound)
    path, body = seen[0]
    assert path == "/v1beta/models/gemini-transcribe-1:generateContent" and len(seen) == 1
    cfg = {k.replace("_", "").lower(): v for k, v in body["generationConfig"]["audioTranscriptionConfig"].items()}
    assert cfg == {"diarization": True, "wordtimestamp": True, "customvocabulary": ["Budi", "Kubernetes"],
                   "languagecodes": ["id-ID", "en-US"]}
    assert "systemInstruction" not in body and "temperature" not in body["generationConfig"]
    assert turns == [[1.1, 2.2, "S1", "id", "Selamat pagi semua."], [3.0, 3.7, "S2", "en", "Good morning."]]
    assert tr.models == ["gemini-transcribe-1"]


@pytest.mark.parametrize("status", [400, 403, 404])
def test_refused_speech_model_falls_back_and_keeps_the_key(server, sound, status):
    handler, seen = server
    handler.refuse = status
    turns, key, _ = run(sound)
    assert [t[4] for t in turns] == ["Dari model umum."] and not key.get("invalid")
    assert seen[1][0].startswith("/v1beta/models/gemini-3.8-flash:")


def test_corrected_recordings_are_sent_as_answered_requests(server):
    import base64
    _, seen = server
    pool = KeyPool([{"id": "1", "label": "A", "enabled": True}], lambda _: "not-a-real-key")
    examples = [(b"one", "audio/mp3", "wa ai khi lo"), (b"two", "audio/mp3", "lu ciak liau boe")]
    gemini_client.transcribe(b"new", pool, "gemini-3.5-flash-lite", "SYS", examples=examples)
    contents = seen[0][1]["contents"]
    assert [c["role"] for c in contents] == ["user", "model", "user", "model", "user"]
    assert [base64.b64decode(c["parts"][0]["inlineData"]["data"]) for c in contents[::2]] == [b"one", b"two", b"new"]
    assert all(c["parts"][1]["text"] == gemini_client.USER_INSTRUCTION for c in contents[::2])
    assert contents[1]["parts"][0]["text"] == "<heard>wa ai khi lo</heard>\n<text>wa ai khi lo</text>"
    gemini_client.transcribe(b"new", pool, "gemini-3.5-flash-lite", "SYS")
    assert [c["role"] for c in seen[1][1]["contents"]] == ["user"]   # nothing corrected yet: as before


def test_dictation_with_two_listeners_as_google_documents_it(server):
    from ucap import dictation
    dictation._no_speech_model.clear()
    _, seen = server
    pool = KeyPool([{"id": "1", "label": "A", "enabled": True}], lambda _: "not-a-real-key")
    r = dictation.dictate(b"RIFF", pool, "gemini-3.5-flash-lite", "SYS", names=["Kubernetes"])
    by_model = {path.split("/")[-1].split(":")[0]: (path, body) for path, body in seen}
    assert set(by_model) == {"gemini-3.5-flash-lite", "gemini-transcribe-1", "gemini-3.8-flash"} and len(seen) == 3
    path, body = by_model["gemini-transcribe-1"]
    cfg = {k.replace("_", "").lower(): v for k, v in body["generationConfig"]["audioTranscriptionConfig"].items()}
    assert path.startswith("/v1beta/") and cfg == {"customvocabulary": ["Kubernetes"]} and "systemInstruction" not in body
    path, body = by_model["gemini-3.8-flash"]
    assert body["generationConfig"]["thinkingConfig"] == {"thinking_level": "LOW"}   # Gemini reads both spellings
    assert "B: Selamat pagi semua. Good morning." in body["contents"][0]["parts"][1]["text"]
    assert r["model"] == "gemini-3.8-flash"


def test_mixed_speech_is_checked_by_the_general_model(server, sound):
    _, seen = server
    turns, *_ = run(sound, "auto")
    assert len(seen) == 2 and "Draft transcript" in json.dumps(seen[1][1]) and len(turns) == 2
