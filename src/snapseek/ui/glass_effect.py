from __future__ import annotations
import ctypes, sys
from ctypes import wintypes
from PySide6.QtCore import QTimer, Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QWidget; DWMWA_WINDOW_CORNER_PREFERENCE = 33; DWMWA_SYSTEMBACKDROP_TYPE = 38; DWMWCP_ROUND = 2; DWMSBT_TRANSIENTWINDOW = 3
class _Margins(ctypes.Structure):
    _fields_ = [("cxLeftWidth", ctypes.c_int), ("cxRightWidth", ctypes.c_int), ("cyTopHeight", ctypes.c_int), ("cyBottomHeight", ctypes.c_int)]

def enable_frosted_window(widget: "QWidget", *, translucent_client: "bool") -> "None":
    widget.setAttribute(Qt.WA_TranslucentBackground, translucent_client); widget.setAutoFillBackground(False)
    if not translucent_client:
        return None
    elif sys.platform != "win32" or QGuiApplication.platformName().lower() != "windows":
        return None
    
    QTimer.singleShot(0, (lambda: _apply_windows_backdrop(widget)))

def _apply_windows_backdrop(widget: "QWidget") -> "None":
    try:
        if not widget.isVisible():
            QTimer.singleShot(80, (lambda: _apply_windows_backdrop(widget)))
            return None
        hwnd = wintypes.HWND(int(widget.winId()))
        dwmapi = ctypes.WinDLL("dwmapi")
        backdrop = ctypes.c_int(DWMSBT_TRANSIENTWINDOW)
        dwmapi.DwmSetWindowAttribute(hwnd, DWMWA_SYSTEMBACKDROP_TYPE, ctypes.byref(backdrop), ctypes.sizeof(backdrop))
        corner = ctypes.c_int(DWMWCP_ROUND)
        dwmapi.DwmSetWindowAttribute(hwnd, DWMWA_WINDOW_CORNER_PREFERENCE, ctypes.byref(corner), ctypes.sizeof(corner))
        margins = _Margins(-1, -1, -1, -1)
        dwmapi.DwmExtendFrameIntoClientArea(hwnd, ctypes.byref(margins))
    except RuntimeError:
        pass
    except (AttributeError,
        
        OSError, TypeError, ValueError):
        pass
