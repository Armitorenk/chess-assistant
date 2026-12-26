import os
import tempfile
import unittest
from unittest import mock

import chess
import chess.engine
import numpy as np

from common import MIDDLE, START, A, R, T


class FakeEngine:
    def analyse(self, board, limit, multipv=None, root_moves=None):
        moves = root_moves or list(board.legal_moves)[:multipv or 1]
        infos = [{"pv": [m], "score": chess.engine.PovScore(chess.engine.Cp(30 - i), board.turn)}
                 for i, m in enumerate(moves)]
        return infos if multipv else infos[0]

    def quit(self):
        pass

    close = quit


class TrackerTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.dir = folder.name
        self.img = np.zeros((1080, 1920, 3), np.uint8)
        for target, name, value in (
                (A, "CALIB_PATH", os.path.join(self.dir, "calibration.npz")),
                (A, "REGION_PATH", os.path.join(self.dir, "region.json")),
                (A, "GAMES_DIR", os.path.join(self.dir, "games")),
                (A, "BASE", self.dir),
                (A, "grab", lambda r: self.img[r[1]:r[1] + r[3], r[0]:r[0] + r[2]].copy()),
                (T, "grab_screen", lambda: (self.img.copy(), (0, 0))),
                (T.autoplay, "my_turn_from_title", lambda region: None)):
            patch = mock.patch.object(target, name, value)
            patch.start()
            self.addCleanup(patch.stop)

    def show(self, board, theme="lichess", pieces=None, at=(300, 150), side=640, white=True):
        fen = board if isinstance(board, str) else board.fen()
        self.img = R.screen(R.draw_board(fen, side, theme, pieces, white), at=at)

    def tracker(self):
        return T.Tracker(engine_factory=FakeEngine)

    def run_steps(self, t, count):
        events = []
        for _ in range(count):
            t.last_search = 0.0
            events += t.step()
        return events

    def statuses(self, events):
        return [e[1] for e in events if e[0] == "status"]

    def play(self, t, game, moves, **kw):
        events = []
        for uci in moves:
            game.push_uci(uci)
            self.show(game, **kw)
            events += self.run_steps(t, 5)
            self.assertEqual(t.board.fen(), game.fen())
        return events

    def test_full_game_and_pgn(self):
        t, game = self.tracker(), chess.Board()
        self.show(game)
        events = self.run_steps(t, 4)
        self.assertIn(("newgame", "White"), events)
        self.assertTrue(any(e[0] == "suggestion" for e in events))
        events = self.play(t, game, ("e2e4", "e7e5", "g1f3", "b8c6", "f1b5", "g8f6", "e1g1"))
        self.assertTrue(any(e[0] == "quality" for e in events))
        t.close()
        saved = os.listdir(A.GAMES_DIR)
        self.assertEqual(len(saved), 1)
        with open(os.path.join(A.GAMES_DIR, saved[0]), encoding="utf-8") as f:
            self.assertIn("4. O-O", f.read())

    def test_black_at_bottom(self):
        t, game = self.tracker(), chess.Board()
        self.show(game, white=False)
        self.assertIn(("newgame", "Black"), self.run_steps(t, 4))
        self.play(t, game, ("d2d4", "g8f6"), white=False)

    def test_10_joins_mid_game_with_known_pieces(self):
        self.show(START)
        self.run_steps(self.tracker(), 4)
        self.show(MIDDLE)
        t = self.tracker()
        self.run_steps(t, 5)
        self.assertEqual(t.board.piece_map(), chess.Board(MIDDLE).piece_map())

    def test_09_switching_site_relearns(self):
        t = self.tracker()
        self.show(START, "chesscom", R.flat_set("merida"))
        self.run_steps(t, 4)
        self.show(MIDDLE)
        events = self.run_steps(t, 14)
        self.assertIsNone(t.calib)
        self.assertTrue(any("don't match" in s for s in self.statuses(events)))
        game = chess.Board()
        self.show(game)
        self.assertIn(("newgame", "White"), self.run_steps(t, 4))
        self.play(t, game, ("e2e4", "c7c5"))

    def test_09_old_calibration_file(self):
        np.savez_compressed(A.CALIB_PATH, masks=np.zeros((32, 54, 54), bool), letters=np.array(["P"] * 32),
                            brights=np.zeros(32), meta=np.array([0.1, 200.0, 50.0]))
        self.show(MIDDLE)
        t = self.tracker()
        self.assertTrue(any("older version" in s for s in self.statuses(self.run_steps(t, 4))))
        self.show(START)
        self.assertIn(("newgame", "White"), self.run_steps(t, 4))

    def test_calibration_stops_after_failures(self):
        pieces = R.load_set("cburnett")
        self.show(START, pieces={k: pieces[k.upper()] for k in pieces})
        t = self.tracker()
        with mock.patch.object(A, "start_side", wraps=A.start_side) as learn:
            events = self.run_steps(t, 40)
        self.assertEqual(learn.call_count, T.CALIB_TRIES)
        self.assertTrue(any("Couldn't learn the pieces" in s for s in self.statuses(events)))
        self.show(MIDDLE)
        self.run_steps(t, 2)
        self.show(START)
        self.assertIn(("newgame", "White"), self.run_steps(t, 4))

    def test_no_board_does_not_crash(self):
        t = self.tracker()
        self.assertTrue(any("Couldn't find the board" in s for s in self.statuses(self.run_steps(t, 5))))

    def test_board_moves_during_game(self):
        t, game = self.tracker(), chess.Board()
        self.show(game)
        self.run_steps(t, 4)
        self.play(t, game, ("e2e4",))
        self.show(game, at=(420, 210), side=560)
        self.run_steps(t, 30)
        self.assertLessEqual(max(abs(a - b) for a, b in zip(t.region, (420, 210, 560, 560))), 2)
        self.play(t, game, ("e7e5",), at=(420, 210), side=560)

    def test_stale_saved_region(self):
        with open(A.REGION_PATH, "w", encoding="utf-8") as f:
            f.write("[1100, 300, 500, 500]")
        self.show(START)
        t = self.tracker()
        self.assertIn(("newgame", "White"), self.run_steps(t, T.UNCALIBRATED_STEPS + 6))

    @unittest.skipUnless(os.path.exists(A.ENGINE_PATH), "engine/stockfish.exe is missing")
    def test_real_stockfish(self):
        t = T.Tracker(think=0.3)
        self.addCleanup(t.close)
        self.show(START)
        suggestion = next(e[1] for e in self.run_steps(t, 4) if e[0] == "suggestion")
        self.assertIn(chess.Move.from_uci(suggestion["uci"]), chess.Board().legal_moves)


if __name__ == "__main__":
    unittest.main()
