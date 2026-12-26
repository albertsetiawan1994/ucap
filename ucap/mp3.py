"""Speech to MP3 with the encoder that ships with Windows, so meeting recordings stay small without another package.

Constant bit rate: every frame has the same size and length, so a time range of the file is a byte range. Frames
can be cut and joined freely, and a file that ends abruptly (crash, power loss) still plays up to that point.
"""
from __future__ import annotations

import ctypes
import os
import struct
from ctypes import wintypes

RATE = 24000  # the codec takes 48 kbps only from 24 kHz up
KBPS = 48
FRAME_SAMPLES = 576
FRAME_BYTES = 72 * KBPS * 1000 // RATE
FRAME_SECONDS = FRAME_SAMPLES / RATE

_ACM_DRIVERADDF_FUNCTION = 0x3
_BLOCKALIGN, _START, _END = 0x4, 0x10, 0x20


class _StreamHeader(ctypes.Structure):  # ACMSTREAMHEADER
    _fields_ = [("cbStruct", wintypes.DWORD), ("fdwStatus", wintypes.DWORD), ("dwUser", ctypes.c_size_t),
                ("pbSrc", ctypes.c_void_p), ("cbSrcLength", wintypes.DWORD), ("cbSrcLengthUsed", wintypes.DWORD),
                ("dwSrcUser", ctypes.c_size_t), ("pbDst", ctypes.c_void_p), ("cbDstLength", wintypes.DWORD),
                ("cbDstLengthUsed", wintypes.DWORD), ("dwDstUser", ctypes.c_size_t),
                ("dwReservedDriver", wintypes.DWORD * (15 if ctypes.sizeof(ctypes.c_void_p) == 8 else 10))]


_driver = None  # opened once per process


def _codec():
    """(msacm32, driver handle). Raises OSError when Windows has no MP3 encoder (e.g. an "N" edition)."""
    global _driver
    acm = ctypes.WinDLL("msacm32")
    p = ctypes.c_void_p
    acm.acmDriverAddW.argtypes = [p, p, p, wintypes.LPARAM, wintypes.DWORD]
    acm.acmDriverOpen.argtypes = [p, p, wintypes.DWORD]
    acm.acmStreamOpen.argtypes = [p, p, ctypes.c_char_p, ctypes.c_char_p, p, ctypes.c_size_t, ctypes.c_size_t,
                                  wintypes.DWORD]
    for name in ("acmStreamPrepareHeader", "acmStreamConvert", "acmStreamUnprepareHeader"):
        getattr(acm, name).argtypes = [p, p, wintypes.DWORD]
    acm.acmStreamClose.argtypes = [p, wintypes.DWORD]
    if _driver is None:
        dll = ctypes.WinDLL(os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "l3codecp.acm"))
        hid, had = p(), p()
        proc = ctypes.cast(dll.DriverProc, p)
        # registered for this process only; nothing on the system changes
        if acm.acmDriverAddW(ctypes.byref(hid), dll._handle, proc.value, 0, _ACM_DRIVERADDF_FUNCTION) \
                or acm.acmDriverOpen(ctypes.byref(had), hid, 0):
            raise OSError("Windows MP3 encoder unavailable")
        _driver = (had, dll)
    return acm, _driver[0]


class Encoder:
    """Feed mono int16 samples at RATE, get complete MP3 frames back. Raises OSError without the Windows codec."""

    def __init__(self):
        self._acm, driver = _codec()
        pcm = struct.pack("<HHIIHHH", 1, 1, RATE, RATE * 2, 2, 16, 0)
        mp3 = struct.pack("<HHIIHHHHIHHH", 0x55, 1, RATE, KBPS * 125, 1, 0, 12, 1, 2, FRAME_BYTES, 1, 0)
        self._stream = ctypes.c_void_p()
        if self._acm.acmStreamOpen(ctypes.byref(self._stream), driver, pcm, mp3, None, 0, 0, 0):
            raise OSError("Windows MP3 encoder refused the format")
        self._rest, self._flags = b"", _START

    def encode(self, samples, last: bool = False) -> bytes:
        data = self._rest + samples.astype("<i2").tobytes()
        if not data:
            return b""
        src = ctypes.create_string_buffer(data, len(data))
        dst = ctypes.create_string_buffer(len(data) // 4 + 8192)
        h = _StreamHeader(cbStruct=ctypes.sizeof(_StreamHeader), pbSrc=ctypes.addressof(src), cbSrcLength=len(data),
                          pbDst=ctypes.addressof(dst), cbDstLength=len(dst))
        ref = ctypes.byref(h)
        if self._acm.acmStreamPrepareHeader(self._stream, ref, 0):
            raise OSError("MP3 encoding failed")
        try:
            if self._acm.acmStreamConvert(self._stream, ref, self._flags | (_END if last else _BLOCKALIGN)):
                raise OSError("MP3 encoding failed")
            self._flags = 0
            self._rest = data[h.cbSrcLengthUsed:]
            return dst.raw[:h.cbDstLengthUsed]
        finally:
            h.cbSrcLength, h.cbDstLength = len(data), len(dst)
            self._acm.acmStreamUnprepareHeader(self._stream, ref, 0)

    def close(self) -> None:
        if self._stream:
            self._acm.acmStreamClose(self._stream, 0)
            self._stream = None
