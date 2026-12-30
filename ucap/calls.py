"""Notice that an online meeting has begun, so that Ucap can ask whether to record it.

A call uses the microphone, also while the user is muted. Which programs do that right now comes from Windows' Core
Audio; browsers must also show a meeting in a tab title. Everything is looked at on this PC only, nothing is kept.
"""
from __future__ import annotations

import ctypes
import re
from ctypes import POINTER, byref, c_int, c_uint, c_void_p, wintypes

from .screen import BROWSERS

# These use the microphone only for calls ...
CALL_APPS = {"zoom.exe": "Zoom", "zoomhybridconf.exe": "Zoom", "webex.exe": "Webex", "ciscocollabhost.exe": "Webex",
             "atmgr.exe": "Webex", "ms-teams.exe": "Microsoft Teams", "ms-teams_modulehost.exe": "Microsoft Teams",
             "teams.exe": "Microsoft Teams", "slack.exe": "Slack", "skype.exe": "Skype", "lark.exe": "Lark"}
# ... and these for voice messages too, so only a long use is a call.
CHAT_APPS = {"whatsapp.exe": "WhatsApp", "whatsapp.root.exe": "WhatsApp", "telegram.exe": "Telegram",
             "line.exe": "LINE"}
WEB_CALLS = {"meet": "Google Meet", "zoom": "Zoom", "teams": "Microsoft Teams", "webex": "Webex", "jitsi": "Jitsi",
             "whereby": "Whereby"}  # word in the title of a browser tab -> name
LISTENING = re.compile(r"\b(zoom|webex) (meeting|webinar)\b")  # window of a meeting joined without a microphone
CALL_S, CHAT_S = 10, 60  # shorter microphone use is a sound test or a voice message
GONE_S = 30  # a meeting not noticed for this long is over (changing rooms or devices takes a few seconds)


class Watch:
    """Follows one meeting at a time and reports its beginning once."""

    def __init__(self):
        self.since: dict[str, float] = {}  # program using the microphone -> since when
        self.name, self.program, self.seen = "", "", 0.0  # the meeting going on, and when it was last noticed

    def check(self, users: set[str], windows: list[tuple[int, str, str]], now: float) -> str | None:
        """Name of a meeting that has just begun, "" when the last one is over, None when nothing changed."""
        self.since = {u: self.since.get(u, now) for u in users}
        name, program = self._running([(exe.lower(), title.lower()) for _, exe, title in windows], now)
        if self.name and (self.program in users or name == self.name):  # a browser may show another tab meanwhile
            self.seen = now
        elif name:
            self.name, self.program, self.seen = name, program, now
            return name
        elif self.name and now - self.seen > GONE_S:
            self.name = ""
            return ""
        return None

    def _running(self, windows: list[tuple[str, str]], now: float) -> tuple[str, str]:
        for program, since in self.since.items():
            if program in CHAT_APPS and now - since >= CHAT_S:
                return CHAT_APPS[program], program
            if now - since < CALL_S:
                continue
            if program in CALL_APPS:
                return CALL_APPS[program], program
            for exe, title in windows if program in BROWSERS else ():
                word = re.search(rf"\b({'|'.join(WEB_CALLS)})\b", title) if exe == program else None
                if word:
                    return WEB_CALLS[word.group(1)], program
        return next(((CALL_APPS[exe], exe) for exe, title in windows if exe in CALL_APPS and LISTENING.search(title)),
                    ("", ""))


# ---- Core Audio ----------------------------------------------------------------

class _Com:
    """A COM object whose methods are called by their number in the Windows headers; no installed package has these."""

    def __init__(self, pointer):
        self.pointer = pointer

    def __call__(self, number: int, *args) -> None:
        methods = ctypes.cast(self.pointer, POINTER(POINTER(c_void_p)))[0]
        ctypes.CFUNCTYPE(ctypes.HRESULT, c_void_p)(methods[number])(self.pointer, *args)  # OSError when it fails

    def get(self, number: int, *args) -> "_Com":
        out = c_void_p()
        self(number, *args, byref(out))
        return _Com(out)

    def __del__(self):
        if self.pointer:
            self(2)  # Release


def _guid(text: str):
    out = (ctypes.c_byte * 16)()
    ctypes.OleDLL("ole32").CLSIDFromString(ctypes.c_wchar_p(text), byref(out))
    return byref(out)


def _mic_pids() -> set[int]:
    """Processes recording from a microphone right now. (The list behind Windows' privacy settings is no substitute:
    Windows 11 26H2 no longer keeps it up to date in the registry.)"""
    out, everywhere, active = c_void_p(), 23, 1
    ctypes.WinDLL("ole32").CoInitialize(None)  # Qt has done this in the app; without it every call below fails
    ctypes.OleDLL("ole32").CoCreateInstance(_guid("{BCDE0395-E52F-467C-8E3D-C4579291692E}"), None, everywhere,
                                            _guid("{A95664D2-9614-4F35-A746-DE8DB63617E6}"), byref(out))
    microphones, n, pids = _Com(out).get(3, 1, active), c_uint(), set()  # EnumAudioEndpoints(eCapture)
    microphones(3, byref(n))  # GetCount
    for i in range(n.value):
        manager = microphones.get(4, i).get(3, _guid("{77AA99A0-1BD6-484F-8BC7-2C654C9A9B6F}"), everywhere, None)
        sessions, count = manager.get(5), c_int()  # GetSessionEnumerator
        sessions(3, byref(count))
        for j in range(count.value):
            session, state, pid = sessions.get(4, j), c_int(), wintypes.DWORD()
            session(3, byref(state))  # GetState
            if state.value == active:
                session.get(0, _guid("{BFB7FF88-7239-4FC9-8FA2-07C950BE9C6D}"))(14, byref(pid))  # GetProcessId
                pids.add(pid.value)
    return pids


def mic_users() -> set[str]:
    """Names of the programs recording from a microphone right now. Raises OSError when Windows cannot tell."""
    import psutil
    names = set()
    for pid in _mic_pids():
        try:
            p = psutil.Process(pid)
            while p.name().lower() == "msedgewebview2.exe":  # the browser inside Teams or WhatsApp
                p = p.parent()
            names.add(p.name().lower())
        except (psutil.Error, AttributeError):  # gone meanwhile
            pass
    return names
