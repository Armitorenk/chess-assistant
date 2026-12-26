import os
import tempfile
import unittest
from unittest import mock

import chess
import numpy as np

from common import ENDGAME, MIDDLE, PROMOTING, START, A, R


def sqs(fen, side=640, theme="lichess", pieces=None, **kw):
    return A.squares(R.draw_board(fen, side, theme, pieces, **kw))


class ReadingTests(unittest.TestCase):
    def check(self, theme, pieces, side=640):
        for white in (True, False):
            start = sqs(START, side, theme, pieces, white_bottom=white)
            self.assertEqual(A.start_side(start), white)
            calib = A.calibrate(None, white, start)
            for fen in (START, MIDDLE, ENDGAME, PROMOTING):
                with self.subTest(white=white, fen=fen):
                    seen, trusted = A.read_board_checked(
                        None, calib, white, sqs(fen, side, theme, pieces, white_bottom=white, last_move=("e2", "e4")))
                    self.assertEqual(seen, chess.Board(fen).piece_map())
                    self.assertTrue(trusted)

    def test_01_chesscom_like_flat_pieces(self):
        self.check("chesscom", R.flat_set())

    def test_03_lichess_cburnett(self):
        self.check("lichess", R.load_set("cburnett"))

    def test_03b_lichess_merida(self):
        self.check("lichess", R.load_set("merida"))

    def test_04_dark_theme(self):
        self.check("dark", R.load_set("cburnett"))

    def test_05_wood(self):
        self.check("wood", R.load_set("cburnett"))

    def test_07_small_and_large(self):
        for side in (320, 455, 1200):
            with self.subTest(side=side):
                self.check("lichess", R.load_set("cburnett"), side)

    def test_off_by_one_region(self):
        calib = A.calibrate(None, True, sqs(START))
        page = np.pad(R.draw_board(MIDDLE, 640), ((4, 4), (4, 4), (0, 0)))
        self.assertEqual(A.read_board(None, calib, True, A.squares(page[5:645, 3:643])), chess.Board(MIDDLE).piece_map())


class CalibrationTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        patch = mock.patch.object(A, "CALIB_PATH", os.path.join(self.dir.name, "calibration.npz"))
        patch.start()
        self.addCleanup(patch.stop)

    def test_save_and_load(self):
        A.save_calib(A.calibrate(None, True, sqs(START)))
        self.assertEqual(A.read_board(None, A.load_calib(), True, sqs(MIDDLE)), chess.Board(MIDDLE).piece_map())

    def test_09_old_file_is_refused(self):
        np.savez_compressed(A.CALIB_PATH, masks=np.zeros((32, 54, 54), bool), letters=np.array(["P"] * 32),
                            brights=np.zeros(32), meta=np.array([0.1, 200.0, 50.0]))
        with self.assertRaises(A.CalibrationError):
            A.load_calib()

    def test_09_other_site_is_not_trusted(self):
        calib = A.calibrate(None, True, sqs(START, theme="chesscom", pieces=R.flat_set("merida")))
        self.assertFalse(A.read_board_checked(None, calib, True, sqs(MIDDLE))[1])

    def test_not_the_start(self):
        with self.assertRaises(A.CalibrationError):
            A.calibrate(None, True, sqs(MIDDLE))

    def test_same_coloured_sides(self):
        pieces = R.load_set("cburnett")
        same = {k: pieces[k.upper()] for k in pieces}
        with self.assertRaises(A.CalibrationError):
            A.calibrate(None, True, sqs(START, pieces=same))


if __name__ == "__main__":
    unittest.main()
