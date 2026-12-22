"""
Ön plan uygulama / süreç yardımcıları (Windows).
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Optional


def _process_name_for_hwnd(hwnd) -> Optional[str]:
    if sys.platform != "win32" or not hwnd:
        return None
    try:
        import ctypes
        from ctypes import wintypes

        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32

        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(wintypes.HWND(hwnd), ctypes.byref(pid))
        if not pid.value:
            return None

        # PROCESS_QUERY_LIMITED_INFORMATION elevated/protected processes için
        # PSAPI + PROCESS_VM_READ yaklaşımından daha güvenilir ve daha az yetki ister.
        PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
        handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid.value)
        if not handle:
            return None
        try:
            size = wintypes.DWORD(32768)
            buf = ctypes.create_unicode_buffer(size.value)
            if kernel32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size)):
                return Path(buf.value).name.lower()
        finally:
            kernel32.CloseHandle(handle)
    except Exception:
        return None
    return None


def get_foreground_process_name() -> Optional[str]:
    """Aktif pencerenin exe adını döndür (örn. chrome.exe)."""
    if sys.platform != "win32":
        return None
    try:
        import ctypes

        return _process_name_for_hwnd(ctypes.windll.user32.GetForegroundWindow())
    except Exception:
        return None


def get_clipboard_owner_process_name() -> Optional[str]:
    """Panoya son yazan pencerenin exe adını döndür (sahip yoksa None)."""
    if sys.platform != "win32":
        return None
    try:
        import ctypes

        return _process_name_for_hwnd(ctypes.windll.user32.GetClipboardOwner())
    except Exception:
        return None


# Parola yöneticilerinin "bunu kaydetme" işaretleri
CLIPBOARD_IGNORE_FORMATS = (
    "ExcludeClipboardContentFromMonitorProcessing",
    "Clipboard Viewer Ignore",
)


def clipboard_has_ignore_format() -> bool:
    """Panodaki içerik, izleyicilerden gizlenmek üzere işaretlenmiş mi?"""
    if sys.platform != "win32":
        return False
    try:
        import ctypes

        user32 = ctypes.windll.user32
        for name in CLIPBOARD_IGNORE_FORMATS:
            fmt = user32.RegisterClipboardFormatW(name)
            if fmt and user32.IsClipboardFormatAvailable(fmt):
                return True
    except Exception:
        pass
    return False


def get_clipboard_sequence_number() -> Optional[int]:
    """Windows pano sıra numarası; her pano değişiminde artar."""
    if sys.platform != "win32":
        return None
    try:
        import ctypes

        value = int(ctypes.windll.user32.GetClipboardSequenceNumber())
        return value or None
    except Exception:
        return None
