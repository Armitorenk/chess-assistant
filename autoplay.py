import ctypes
import os
import re
import time
from ctypes import wintypes

import chess

BOT_TITLE = re.compile(
    r"(?<![\w-])(?:"
    r"bilgisayar\w*|yapay zeka|computers?|computador\w*|ordenador|ordinateur|komputer\w*|компьютер\w*"
    r"|bots?|botlar\w*|stockfish|cpu"
    r"|analysis|analiz\w*|análisis|analyse|analisi"
    r")(?![\w-])", re.I)
BROWSERS = {
    "chrome.exe", "msedge.exe", "firefox.exe", "opera.exe", "opera_gx.exe", "brave.exe", "vivaldi.exe",
    "chromium.exe", "arc.exe", "zen.exe", "librewolf.exe", "waterfox.exe", "floorp.exe", "thorium.exe",
    "browser.exe", "iexplore.exe"}
MY_TURN_TITLE = re.compile(r"your turn|s[ıi]ra (sende|sizde|senin|sizin)", re.I)
THEIR_TURN_TITLE = re.compile(r"waiting for opponent|rakip bekleniyor", re.I)
PROMO_ORDER = [chess.QUEEN, chess.KNIGHT, chess.ROOK, chess.BISHOP]

GA_ROOT = 2
QUERY_LIMITED = 0x1000
SM_VIRTUAL = (76, 77, 78, 79)
LEFTDOWN, LEFTUP = 0x0002, 0x0004

_u = ctypes.WinDLL("user32")
_u.WindowFromPoint.argtypes, _u.WindowFromPoint.restype = [wintypes.POINT], wintypes.HWND
_u.GetAncestor.argtypes, _u.GetAncestor.restype = [wintypes.HWND, wintypes.UINT], wintypes.HWND
_u.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]


_u.GetForegroundWindow.restype = wintypes.HWND
_u.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
_u.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
_k = ctypes.WinDLL("kernel32")
_k.OpenProcess.argtypes, _k.OpenProcess.restype = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD], wintypes.HANDLE
_k.CloseHandle.argtypes = [wintypes.HANDLE]
_k.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR,
                                          ctypes.POINTER(wintypes.DWORD)]


def window_at(x, y):
    return _u.GetAncestor(_u.WindowFromPoint(wintypes.POINT(int(x), int(y))), GA_ROOT)


def window_title(hwnd):
    buf = ctypes.create_unicode_buffer(512)
    _u.GetWindowTextW(hwnd, buf, 512)
    return buf.value


def title_at(x, y):
    return window_title(window_at(x, y))


def _window_pid(hwnd):
    pid = wintypes.DWORD()
    _u.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return pid.value


def window_program(hwnd):
    handle = _k.OpenProcess(QUERY_LIMITED, False, _window_pid(hwnd))
    if not handle:
        return ""
    try:
        size = wintypes.DWORD(1024)
        buf = ctypes.create_unicode_buffer(size.value)
        if not _k.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size)):
            return ""
        return os.path.basename(buf.value).lower()
    finally:
        _k.CloseHandle(handle)


def window_rect(hwnd):
    rect = wintypes.RECT()
    _u.GetWindowRect(hwnd, ctypes.byref(rect))
    return rect.left, rect.top, rect.right, rect.bottom


def screen_rect():
    left, top, width, height = (_u.GetSystemMetrics(i) for i in SM_VIRTUAL)
    return left, top, left + width, top + height


def browser_focused(hwnd):
    front = _u.GetForegroundWindow()
    return front == hwnd or (bool(front) and _window_pid(front) == os.getpid())


def is_bot_page(title):
    return bool(BOT_TITLE.search(title))


def _inside(region, rect):
    x, y, side, _ = region
    return x >= rect[0] and y >= rect[1] and x + side <= rect[2] and y + side <= rect[3]


def check_target(region, points):
    if len(region) != 4 or region[2] <= 0 or not _inside(region, screen_rect()):
        return "Auto-play waiting: part of the board is off the screen"
    windows = {window_at(*p) for p in points}
    if len(windows) != 1 or None in windows:
        return "Auto-play waiting: another window covers the board"
    hwnd = windows.pop()
    if window_program(hwnd) not in BROWSERS:
        return "Auto-play waiting: the board is not in a browser window"
    if not is_bot_page(window_title(hwnd)):
        return "Auto-play waiting: this is not a bot or analysis page"
    if not _inside(region, window_rect(hwnd)):
        return "Auto-play waiting: the board is not fully inside the browser"
    if not browser_focused(hwnd):
        return "Auto-play waiting: click the browser window to make it active"
    return None


def my_turn_from_title(region):
    x, y, side, _ = region
    title = title_at(int(x + side / 2), int(y + side / 2))
    if MY_TURN_TITLE.search(title):
        return True
    if THEIR_TURN_TITLE.search(title):
        return False
    return None


def click_points(region, white_bottom, mv):
    x0, y0, side, _ = region
    cell = side / 8

    def point(sq, down=0):
        f, r = chess.square_file(sq), chess.square_rank(sq)
        col, row = (f, 7 - r) if white_bottom else (7 - f, r)
        return int(round(x0 + (col + 0.5) * cell)), int(round(y0 + (row + down + 0.5) * cell))

    pts = [point(mv.from_square), point(mv.to_square)]
    if mv.promotion:
        pts.append(point(mv.to_square, PROMO_ORDER.index(mv.promotion)))
    return pts


def _click(x, y):
    _u.SetCursorPos(int(x), int(y))
    time.sleep(0.06)
    _u.mouse_event(LEFTDOWN, 0, 0, 0, 0)
    time.sleep(0.05)
    _u.mouse_event(LEFTUP, 0, 0, 0, 0)


def play(region, white_bottom, mv):
    pts = click_points(region, white_bottom, mv)
    problem = check_target(region, pts)
    if problem:
        return problem
    old = wintypes.POINT()
    _u.GetCursorPos(ctypes.byref(old))
    try:
        for i, p in enumerate(pts):
            if i:
                time.sleep(0.35 if i == 2 else 0.15)
                problem = check_target(region, pts)
                if problem:
                    return problem
            _click(*p)
    finally:
        time.sleep(0.08)
        _u.SetCursorPos(old.x, old.y)
    return None
