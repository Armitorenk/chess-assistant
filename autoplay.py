"""
Auto-play: makes a move on the on-screen board with two mouse clicks (Windows only).

Bots only: a click is sent only if the window under the board has a title that says it is
a computer / bot / analysis page. That also stops us from clicking on a window covering the board.
"""
import ctypes
import re
import time
from ctypes import wintypes

import chess

BOT_TITLE = re.compile(r"bilgisayar|computer|\bbot(s|lar\w*)?\b|stockfish|analysis|analiz", re.I)
PROMO_ORDER = [chess.QUEEN, chess.KNIGHT, chess.ROOK, chess.BISHOP]   # picker order, from the edge inwards

GA_ROOT = 2
LEFTDOWN, LEFTUP = 0x0002, 0x0004

_u = ctypes.WinDLL("user32")
_u.WindowFromPoint.argtypes, _u.WindowFromPoint.restype = [wintypes.POINT], wintypes.HWND
_u.GetAncestor.argtypes, _u.GetAncestor.restype = [wintypes.HWND, wintypes.UINT], wintypes.HWND
_u.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]


def title_at(x, y):
    """Title of the top-level window at a screen point."""
    hwnd = _u.GetAncestor(_u.WindowFromPoint(wintypes.POINT(x, y)), GA_ROOT)
    buf = ctypes.create_unicode_buffer(512)
    _u.GetWindowTextW(hwnd, buf, 512)
    return buf.value


def click_points(region, white_bottom, mv):
    """Screen points to click for a move: from, to and (for a promotion) the piece in the picker."""
    x0, y0, side, _ = region
    cell = side / 8

    def point(sq, down=0):
        f, r = chess.square_file(sq), chess.square_rank(sq)
        col, row = (f, 7 - r) if white_bottom else (7 - f, r)
        return int(x0 + (col + 0.5) * cell), int(y0 + (row + down + 0.5) * cell)

    pts = [point(mv.from_square), point(mv.to_square)]
    if mv.promotion:
        pts.append(point(mv.to_square, PROMO_ORDER.index(mv.promotion)))
    return pts


def _click(x, y):
    _u.SetCursorPos(x, y)
    time.sleep(0.04)
    _u.mouse_event(LEFTDOWN, 0, 0, 0, 0)
    time.sleep(0.03)
    _u.mouse_event(LEFTUP, 0, 0, 0, 0)


def play(region, white_bottom, mv):
    """Makes the move. Returns None if the clicks were sent, otherwise why they were not."""
    pts = click_points(region, white_bottom, mv)
    if not all(BOT_TITLE.search(title_at(*p)) for p in pts):
        return "Auto-play waiting: board is covered or this is not a bot page"
    old = wintypes.POINT()
    _u.GetCursorPos(ctypes.byref(old))
    try:
        for i, p in enumerate(pts):
            if i:
                time.sleep(0.35 if i == 2 else 0.1)      # the promotion picker needs a moment to open
            _click(*p)
    finally:
        time.sleep(0.05)
        _u.SetCursorPos(old.x, old.y)
    return None
