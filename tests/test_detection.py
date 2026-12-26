import unittest

import numpy as np

from common import ENDGAME, MIDDLE, START, A, R, T


class DetectionTests(unittest.TestCase):
    def check(self, theme="lichess", side=640, at=(300, 150), size=(1920, 1080), fen=START, **kw):
        page = {k: kw.pop(k) for k in ("light_page", "sidebar") if k in kw}
        img = R.screen(R.draw_board(fen, side, theme, **kw), size, at, **page)
        found = T.find_board(img)
        self.assertIsNotNone(found, "board not found")
        for got, want in zip(found, (*at, side, side)):
            self.assertLessEqual(abs(got - want), 2, f"{found} instead of {(*at, side)}")

    def test_01_chesscom_colours(self):
        self.check("chesscom", 744)

    def test_02_lichess_colours(self):
        self.check("lichess", 744)

    def test_04_dark_theme(self):
        self.check("dark", 640)
        self.check("dark", 640, fen=MIDDLE, white_bottom=False)

    def test_05_wood(self):
        self.check("wood", 640)
        self.check("wood", 744, fen=MIDDLE)

    def test_05b_low_contrast(self):
        self.check("low_contrast", 640, fen=ENDGAME)

    def test_06_coordinates_on_and_off(self):
        self.check(coords=True)
        self.check(coords=False)

    def test_07_window_sizes(self):
        for size, side, at in (((1024, 700), 400, (60, 120)), ((1366, 768), 560, (180, 110)),
                               ((1536, 864), 681, (250, 100)), ((2560, 1440), 1200, (500, 120)),
                               ((3840, 2160), 1720, (700, 200)), ((900, 1000), 320, (15, 130))):
            with self.subTest(size=size, side=side):
                self.check(size=size, side=side, at=at)

    def test_08_clock_and_move_list(self):
        for light in (False, True):
            with self.subTest(light=light):
                self.check(sidebar=True, light_page=light, fen=MIDDLE, last_move=("d7", "d5"))

    def test_page_without_board(self):
        page = R.screen(np.full((700, 700, 3), 30, np.uint8))
        self.assertIsNone(T.find_board(page))

    def test_text_noise_and_table(self):
        noise = np.random.default_rng(1).integers(0, 255, (900, 1600, 3), dtype=np.uint8)
        self.assertIsNone(T.find_board(noise))
        table = np.full((900, 1600, 3), 250, np.uint8)
        table[::40] = 0
        table[:, ::40] = 0
        self.assertIsNone(T.find_board(table))

    def test_monitor_offset(self):
        img = R.screen(R.draw_board(START, 640))
        x, y, side, _ = T.find_board(img, (-1920, 40))
        self.assertLessEqual(max(abs(x + 1620), abs(y - 190), abs(side - 640)), 2)

    def test_search_near_last_position(self):
        img = R.screen(R.draw_board(MIDDLE, 640))
        near = T.find_board_near(img, [310, 140, 640, 640])
        self.assertLessEqual(max(abs(near[0] - 300), abs(near[1] - 150)), 2)
        self.assertIsNone(T.find_board_near(img, [1250, 300, 640, 640]))

    def test_rough_manual_selection(self):
        img = R.screen(R.draw_board(MIDDLE, 640))
        region = A.refine_region([306, 144, 636, 636], img)
        self.assertLessEqual(max(abs(region[0] - 300), abs(region[1] - 150), abs(region[2] - 640)), 2)


if __name__ == "__main__":
    unittest.main()
