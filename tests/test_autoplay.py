import sys
import unittest
from unittest import mock

import chess

import common

if sys.platform != "win32":
    raise unittest.SkipTest("Windows only")

import autoplay as P

REGION = [300, 150, 640, 640]
MOVE = chess.Move.from_uci("e2e4")


class TitleTests(unittest.TestCase):
    def test_bot_pages(self):
        for title in ("Play Chess Online Against the Computer - Chess.com - Google Chrome",
                      "Çevrimiçi Satrancı Bilgisayara Karşı Oyna - Chess.com - Opera",
                      "Your turn - Play Stockfish level 3 • lichess.org — Mozilla Firefox",
                      "Sıra sizde - Oyna Stockfish seviye 1 • lichess.org - Opera",
                      "Analysis board • lichess.org - Microsoft​ Edge", "Analiz tahtası • lichess.org",
                      "Chess Bots - Example Chess"):
            with self.subTest(title=title):
                self.assertTrue(P.is_bot_page(title))

    def test_other_pages(self):
        for title in ("Your turn - Play Magnus123 • lichess.org - Google Chrome",
                      "Play Chess Online for Free - Chess.com", "lichess.org • Free Online Chess",
                      "Your turn - Play stockfish-fan • lichess.org", "Your turn - Play bot_hunter • lichess.org",
                      "Your turn - Play analysis_king • lichess.org", "Robot news", ""):
            with self.subTest(title=title):
                self.assertFalse(P.is_bot_page(title))


class SafetyTests(unittest.TestCase):
    def setUp(self):
        self.clicks = []
        self.state = {"window_at": lambda x, y: 7, "window_title": lambda h: "Play Stockfish level 3 • lichess.org",
                      "window_program": lambda h: "chrome.exe", "window_rect": lambda h: (0, 0, 1920, 1080),
                      "screen_rect": lambda: (0, 0, 1920, 1080), "browser_focused": lambda h: True,
                      "_click": lambda x, y: self.clicks.append((x, y))}

    def play(self, region=REGION, move=MOVE, white=True, **changes):
        with mock.patch.multiple(P, **{**self.state, **changes}), mock.patch.object(P, "_u"), \
                mock.patch.object(P.time, "sleep"), mock.patch.object(P.ctypes, "byref"):
            return P.play(region, white, move)

    def refused(self, text, **changes):
        self.assertIn(text, self.play(**changes))
        self.assertEqual(self.clicks, [])

    def test_clicks_the_right_squares(self):
        self.assertIsNone(self.play())
        self.assertEqual(self.clicks, [(660, 670), (660, 510)])
        self.clicks.clear()
        self.assertIsNone(self.play(white=False))
        self.assertEqual(self.clicks, [(580, 270), (580, 430)])

    def test_promotion(self):
        self.assertIsNone(self.play(move=chess.Move.from_uci("a7a8n")))
        self.assertEqual(self.clicks[2], (340, 270))

    def test_every_browser(self):
        for name in P.BROWSERS:
            self.assertIsNone(self.play(window_program=lambda h: name))

    def test_refusals(self):
        self.refused("not in a browser", window_program=lambda h: "code.exe")
        self.refused("not a bot", window_title=lambda h: "Your turn - Play Magnus123 • lichess.org")
        self.refused("covers the board", window_at=lambda x, y: x + y)
        self.refused("make it active", browser_focused=lambda h: False)
        self.refused("inside the browser", window_rect=lambda h: (400, 0, 1920, 1080))
        self.refused("off the screen", region=[1500, 150, 640, 640])
        self.refused("off the screen", region=[-20, 150, 640, 640])
        self.refused("off the screen", region=[0, 0, 0, 0])

    def test_second_monitor_on_the_left(self):
        self.assertIsNone(self.play(region=[-1600, 100, 640, 640], screen_rect=lambda: (-1920, 0, 1920, 1080),
                                    window_rect=lambda h: (-1920, 0, 0, 1080)))

    def test_stops_when_page_changes_between_clicks(self):
        titles = iter(("Stockfish", "Bank"))
        self.assertIn("not a bot", self.play(window_title=lambda h: next(titles)))
        self.assertEqual(len(self.clicks), 1)

    def test_windows_calls_work(self):
        hwnd = P.window_at(5, 5)
        self.assertIsInstance(P.window_title(hwnd), str)
        self.assertTrue(P.window_program(hwnd).endswith(".exe"))
        left, top, right, bottom = P.screen_rect()
        self.assertTrue(right > left and bottom > top)


if __name__ == "__main__":
    unittest.main()
