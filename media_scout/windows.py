"""Windows Explorer integration."""

import ctypes
from ctypes import wintypes
from pathlib import Path


def reveal_file(path: Path) -> None:
    """Open the parent folder and select the file at its full path."""
    initialize = ctypes.oledll.ole32.CoInitializeEx
    initialize.argtypes = [ctypes.c_void_p, wintypes.DWORD]
    uninitialize = ctypes.windll.ole32.CoUninitialize
    uninitialize.restype = None

    parse = ctypes.oledll.shell32.SHParseDisplayName
    parse.argtypes = [wintypes.LPCWSTR, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p),
                      wintypes.DWORD, ctypes.c_void_p]
    select = ctypes.oledll.shell32.SHOpenFolderAndSelectItems
    select.argtypes = [ctypes.c_void_p, wintypes.UINT, ctypes.c_void_p, wintypes.DWORD]
    free = ctypes.windll.ole32.CoTaskMemFree
    free.argtypes = [ctypes.c_void_p]
    free.restype = None

    initialize(None, 2)  # COINIT_APARTMENTTHREADED
    item = ctypes.c_void_p()
    try:
        parse(str(path), None, ctypes.byref(item), 0, None)
        select(item, 0, None, 0)
    finally:
        free(item)
        uninitialize()
