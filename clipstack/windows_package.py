from functools import lru_cache
import sys


PRIVACY_POLICY_URL = "https://taxclip-privacy.astralarena17.chatgpt.site/"
STARTUP_TASK_ID = "TaxClipStartup"


@lru_cache(maxsize=1)
def is_packaged() -> bool:
    if sys.platform != "win32":
        return False

    import ctypes
    from ctypes import wintypes

    get_package_name = ctypes.windll.kernel32.GetCurrentPackageFullName
    get_package_name.argtypes = (ctypes.POINTER(wintypes.UINT), wintypes.LPWSTR)
    get_package_name.restype = wintypes.LONG
    length = wintypes.UINT()
    return get_package_name(ctypes.byref(length), None) == 122  # ERROR_INSUFFICIENT_BUFFER
