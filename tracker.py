import json
import os
import subprocess
import time

import cv2
import numpy as np
import mss
import mss.exception
import chess
import chess.engine

import autoplay
import vision as A

AUTOPLAY_TRIES = 3
AUTOPLAY_RETRY = 2.5
LOST_STEPS = 12
UNCALIBRATED_STEPS = 40
CALIB_TRIES = 5
MISMATCH_STEPS = 10
SEARCH_MIN_SIDE = 160
MIN_CORNERS = 34
CORNER_MIN = 4.0
CORNER_CAP = 14.0
PITCH_CANDIDATES = 6


def grab_screen():
    with mss.mss() as s:
        mon = s.monitors[0]
        img = np.ascontiguousarray(np.array(s.grab(mon))[:, :, :3])
    return img, (mon["left"], mon["top"])


def _corner_map(img):
    k = 3
    means = cv2.boxFilter(img, cv2.CV_32F, (k, k), borderType=cv2.BORDER_REPLICATE)
    h, w = img.shape[:2]
    d = k + 1
    out = np.zeros((h, w), np.float32)
    near, far = 0, d
    tl = means[near:h - far, near:w - far]
    tr = means[near:h - far, far:w]
    bl = means[far:h, near:w - far]
    br = means[far:h, far:w]
    light = np.minimum(tl, br) - np.maximum(tr, bl)
    dark = np.minimum(tr, bl) - np.maximum(tl, br)
    signed = np.where(light > 0, light, np.where(dark > 0, -dark, 0))
    uneven = np.maximum(np.abs(tl - br), np.abs(tr - bl))
    signed[np.abs(signed) < np.maximum(CORNER_MIN, uneven * 0.5)] = 0
    if signed.ndim == 3:
        pick = np.abs(signed).argmax(axis=2)[:, :, None]
        signed = np.take_along_axis(signed, pick, axis=2)[:, :, 0]
    out[2:2 + signed.shape[0], 2:2 + signed.shape[1]] = np.clip(signed / CORNER_CAP, -1, 1)
    return cv2.blur(out, (3, 3))


def _pitches(corners, low, high):
    h, w = corners.shape
    padded = np.zeros((cv2.getOptimalDFTSize(h), cv2.getOptimalDFTSize(w)), np.float32)
    padded[:h, :w] = corners
    spec = cv2.dft(padded, flags=cv2.DFT_COMPLEX_OUTPUT)
    power = (spec ** 2).sum(axis=2)
    auto = cv2.dft(power, flags=cv2.DFT_INVERSE | cv2.DFT_REAL_OUTPUT | cv2.DFT_SCALE)
    lags = np.arange(low, high + 1)
    power = np.minimum(-auto[0, lags], -auto[lags, 0]) + auto[lags, lags]
    peak = np.pad(power, 1, constant_values=-np.inf)
    peak = (power >= peak[:-2]) & (power >= peak[2:]) & (power > 0)
    order = [i for i in np.argsort(-power) if peak[i]]
    picked = []
    for i in order:
        if all(abs(lags[i] - p) > 1 for p in picked):
            picked.append(int(lags[i]))
        if len(picked) == PITCH_CANDIDATES:
            break
    return picked


def _alternating_sum(arr, steps, axis):
    size = arr.shape[axis] - steps[-1]
    total = None
    for i, step in enumerate(steps):
        part = arr[step:step + size] if axis == 0 else arr[:, step:step + size]
        if total is None:
            total = part.copy()
        elif i % 2:
            total -= part
        else:
            total += part
    return total


def _fit_grid(corners, pitch):
    h, w = corners.shape
    steps = [int(round(i * pitch)) for i in range(1, 8)]
    if int(8 * pitch) > min(h, w):
        return None
    votes = _alternating_sum(_alternating_sum(corners, steps, 1), steps, 0)
    votes = votes[:max(1, int(h - 8 * pitch) + 2), :max(1, int(w - 8 * pitch) + 2)]
    y, x = np.unravel_index(int(votes.argmax()), votes.shape)
    hits = 0
    for j, sy in enumerate(steps):
        for i, sx in enumerate(steps):
            cy, cx = y + sy, x + sx
            area = corners[max(0, cy - 1):cy + 2, max(0, cx - 1):cx + 2]
            hits += (area.max() if (i + j) % 2 == 0 else -area.min()) > 0
    return hits, float(votes[y, x]) * pitch, int(x), int(y), pitch


def _checker_valid(img, region):
    x0, y0, side, _ = region
    h, w = img.shape[:2]
    cell = side / 8
    if x0 < -2 or y0 < -2 or x0 + side > w + 2 or y0 + side > h + 2:
        return False
    p = max(2, int(cell * 0.12))
    colors = np.zeros((8, 8, 3), np.float32)
    for r in range(8):
        for c in range(8):
            left, right = int(x0 + c * cell) + 2, int(x0 + (c + 1) * cell) - 2
            top, bottom = int(y0 + r * cell) + 2, int(y0 + (r + 1) * cell) - 2
            left, top = max(0, left), max(0, top)
            patches = [img[ys, xs].reshape(-1, 3)
                       for ys in (slice(top, top + p), slice(bottom - p, bottom))
                       for xs in (slice(left, left + p), slice(right - p, right))]
            colors[r, c] = np.median(np.concatenate(patches), axis=0)
    light_mask = np.add.outer(np.arange(8), np.arange(8)) % 2 == 0
    light, dark = np.median(colors[light_mask], axis=0), np.median(colors[~light_mask], axis=0)
    if np.abs(light - dark).max() < CORNER_MIN:
        return False
    closer = np.linalg.norm(colors - light, axis=2) < np.linalg.norm(colors - dark, axis=2)
    return float((closer == light_mask).mean()) >= 0.9


def find_board(img, offset=(0, 0)):
    h, w = img.shape[:2]
    base = 0.5 if max(h, w) > 1000 else 1.0
    for scale in (base, base / 2):
        small = img if scale == 1.0 else cv2.resize(img, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
        corners = _corner_map(small)
        low = max(7, int(SEARCH_MIN_SIDE * scale / 8))
        high = min(small.shape[:2]) // 8
        if high <= low or np.count_nonzero(corners) < MIN_CORNERS:
            continue
        if scale == base:
            trials = [p + d for p in _pitches(corners, low, high) for d in (-0.5, 0.0, 0.5)]
        else:
            trials = np.arange(low, high + 0.01, 0.25)
        fits = [_fit_grid(corners, pitch) for pitch in trials]
        coarse = sorted((f for f in fits if f is not None), key=lambda t: -t[1])[:3]
        fits = []
        for rough_fit in coarse:
            trials = [_fit_grid(corners, rough_fit[4] + d) for d in (-0.3, -0.15, 0.0, 0.15, 0.3)]
            trials = [t for t in trials if t is not None and t[0] >= MIN_CORNERS]
            if trials:
                fits.append(max(trials, key=lambda t: t[1]))
        for _, _, x, y, pitch in sorted(fits, key=lambda t: -t[1]):
            side = int(round(8 * pitch / scale))
            rough = [int(round(x / scale)), int(round(y / scale)), side, side]
            region = A.refine_region(rough, img)
            if _checker_valid(img, region):
                return [region[0] + offset[0], region[1] + offset[1], region[2], region[3]]
    return None


def find_board_near(img, region, offset=(0, 0)):
    x, y, side, _ = region
    pad = max(16, side // 6)
    x0, y0 = max(0, x - offset[0] - pad), max(0, y - offset[1] - pad)
    x1, y1 = x - offset[0] + side + pad, y - offset[1] + side + pad
    crop = img[y0:max(y0, y1), x0:max(x0, x1)]
    if min(crop.shape[:2]) < A.MIN_SIDE:
        return None
    found = find_board(crop, (x0 + offset[0], y0 + offset[1]))
    if found is None or abs(found[2] - side) > side * 0.2:
        return None
    return found


def looks_like_board(img):
    side = min(img.shape[:2])
    return _checker_valid(img, (0, 0, side, side))


def _load_region():
    try:
        with open(A.REGION_PATH, encoding="utf-8") as f:
            region = [int(v) for v in json.load(f)]
        return region if len(region) == 4 and region[2] >= A.MIN_SIDE else None
    except (OSError, ValueError, TypeError):
        return None


def _load_calib():
    if not os.path.exists(A.CALIB_PATH):
        return None, None
    try:
        return A.load_calib(), None
    except A.CalibrationError as ex:
        return None, f"Ignoring old piece data: {ex}. Start a new game and I'll learn the pieces"
    except Exception:
        return None, "The saved piece data can't be read. Start a new game and I'll learn the pieces"


def _start_engine():
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    return chess.engine.SimpleEngine.popen_uci(A.ENGINE_PATH, creationflags=flags)


class Tracker:
    def __init__(self, think=1.0, engine_factory=None):
        self.think = think
        self.needs_engine_file = engine_factory is None
        self.engine_factory = engine_factory or _start_engine
        self.engine = None
        self.search_fails = 0
        self.region = _load_region()
        self.manual = self.region is not None
        self.saved_region = self.manual
        self.last_region = None
        self.calib, self.calib_note = _load_calib()
        self.calib_tries = 0
        self.calib_blocked = False
        self.mismatch = 0
        self.pending_region = None
        self.start_seen = 0
        self.uncalibrated = 0
        self.white_bottom = True
        self.board = None
        self.turn_known = True
        self.title_turn = None
        self.suggested = None
        self.stable, self.stable_count = None, 0
        self.fails = 0
        self.no_king = 0
        self.last_search = 0.0
        self.paused = False
        self.force_flip = False
        self.request_research = False
        self.request_my_turn = False
        self.analysis = None
        self.autoplay = False
        self.play_fen, self.play_tries, self.play_time = None, 0, 0.0
        self.last_status = None
        self.exclude_rect = None

    def _status(self, ev, text):
        if text != self.last_status:
            ev.append(("status", text))
            self.last_status = text

    @property
    def me(self):
        return chess.WHITE if self.white_bottom else chess.BLACK

    def _emit_position(self, ev, last_uci=None):
        ev.append(("position", self.board.fen(), self.white_bottom, last_uci))

    def set_manual_region(self, region, image=None, origin=(0, 0)):
        refined = None if image is None else find_board_near(image, region, origin)
        if refined is None:
            refined = A.refine_region(region, image, origin)
        self.pending_region = refined
        with open(A.REGION_PATH, "w", encoding="utf-8") as f:
            json.dump(refined, f)
        return refined

    def _region_found(self, ev):
        self.no_king = 0
        self.mismatch = 0
        self.uncalibrated = 0
        self.start_seen = 0
        self.calib_tries = 0
        self.calib_blocked = False
        self.last_status = None
        self.suggested = None
        ev.append(("region", self.region))
        if self.board is not None:
            self._emit_position(ev, self.board.peek().uci() if self.board.move_stack else None)

    def _lose_board(self, ev):
        self.no_king = 0
        self.mismatch = 0
        self.last_region, self.region = self.region, None
        self.manual = False
        self._status(ev, "Lost the board — searching again…")
        ev.append(("region", None))

    def _calibration_failed(self, ev, reason):
        self.calib = None
        self.calib_tries += 1
        if self.calib_tries >= CALIB_TRIES:
            self.calib_blocked = True
            self._status(ev, f"Couldn't learn the pieces: {reason}. Try '✋ Pick board' or another piece set / board theme")
        else:
            self._status(ev, f"Learning the pieces… ({self.calib_tries}/{CALIB_TRIES})")

    def _learn_start(self, ev, sqs):
        try:
            white_bottom = A.start_side(sqs)
            calib = A.calibrate(self.region, white_bottom, sqs)
        except A.CalibrationError as ex:
            self._calibration_failed(ev, ex)
            return False
        self.save(ev)
        self.white_bottom = white_bottom
        self.calib = calib
        self.calib_note = None
        self.calib_tries = 0
        try:
            A.save_calib(calib)
        except OSError:
            ev.append(("notice", "Couldn't save the piece data — I'll relearn it next time"))
        self.board = chess.Board()
        self.turn_known = True
        self.suggested = None
        self.analysis = None
        self.uncalibrated = 0
        self.mismatch = 0
        self.stable, self.stable_count, self.fails = None, 0, 0
        ev.append(("turn_unknown", False))
        self._emit_position(ev)
        ev.append(("newgame", "White" if self.white_bottom else "Black"))
        return True

    def _wrong_pieces(self, ev, img):
        self.mismatch += 1
        if self.mismatch < MISMATCH_STEPS:
            return
        self.mismatch = 0
        if not looks_like_board(img):
            self._lose_board(ev)
            return
        self.save(ev)
        self.calib = None
        self.calib_note = "These pieces don't match what I learned. Start a new game here and I'll learn them"
        self._status(ev, self.calib_note)

    def save(self, ev=None):
        if self.board is not None and self.board.move_stack:
            path = A.save_game(self.board, self.me)
            if ev is not None and path:
                ev.append(("saved", path))
        self.board = None

    def _drop_engine(self):
        engine, self.engine = self.engine, None
        if engine is not None:
            try:
                engine.close()
            except Exception:
                pass

    def close(self):
        try:
            self.save()
        finally:
            if self.engine:
                try:
                    self.engine.quit()
                except Exception:
                    self._drop_engine()

    def step(self):
        ev = []
        if self.paused:
            self._status(ev, "Paused")
            return ev
        if self.needs_engine_file and not os.path.exists(A.ENGINE_PATH):
            self._status(ev, "Stockfish not found — press 'Choose Stockfish' or add engine/stockfish.exe")
            return ev

        if self.request_research:
            self.request_research = False
            self.region = None
            self.last_region = None
            self.manual = False
            self.last_search = 0.0
        pending, self.pending_region = self.pending_region, None
        if pending is not None:
            self.region = pending
            self.manual = True
            self.saved_region = False
            self._region_found(ev)
        if self.force_flip:
            self.force_flip = False
            self.white_bottom = not self.white_bottom
            if self.board is not None:
                self.suggested = None
                self._emit_position(ev)

        if self.region is None:
            if time.time() - self.last_search < 1.5:
                return ev
            self.last_search = time.time()
            self._status(ev, "Looking for a chessboard on screen…")
            img, off = grab_screen()
            if self.exclude_rect:
                x, y, w, h = self.exclude_rect
                x, y = x - off[0], y - off[1]
                img[max(0, y):max(0, y + h), max(0, x):max(0, x + w)] = 40
            reg = find_board_near(img, self.last_region, off) if self.last_region else None
            self.last_region = None
            reg = reg or find_board(img, off)
            if reg is None:
                self.search_fails += 1
                if self.search_fails == 3:
                    small = cv2.resize(img, None, fx=0.5, fy=0.5, interpolation=cv2.INTER_AREA)
                    cv2.imwrite(os.path.join(A.BASE, "board_not_found.png"), small)
                if self.search_fails >= 3:
                    self._status(ev, "Couldn't find the board — show it with '✋ Pick board'")
                return ev
            self.search_fails = 0
            self.region = reg
            self._region_found(ev)

        try:
            img = A.grab(self.region)
        except mss.exception.ScreenShotError:
            self._lose_board(ev)
            return ev
        sqs = A.describe_all(A.squares(img))

        if (A.occupancy(sqs) == A.START_OCC).all():
            if self.calib_blocked:
                return ev
            fresh = self.board is None or self.board.move_stack or not self.turn_known
            if fresh or self.calib is None:
                self.start_seen += 1
                if self.start_seen < 2:
                    return ev
                self.start_seen = 0
                if not self._learn_start(ev, sqs):
                    return ev
        else:
            self.start_seen = 0
            self.calib_tries = 0
            self.calib_blocked = False

        if self.calib is None:
            self._status(ev, self.calib_note or "Board found. Start a new game (waiting for the starting position)…")
            self.uncalibrated += 1
            if self.uncalibrated > UNCALIBRATED_STEPS:
                self.uncalibrated = 0
                if not self.manual or (self.saved_region and not looks_like_board(img)):
                    self.region = None
                    self.manual = False
            return ev

        seen, trusted = A.read_board_checked(self.region, self.calib, self.white_bottom, sqs)
        if not trusted:
            self._wrong_pieces(ev, img)
            return ev
        self.mismatch = 0
        kings = [p.color for p in seen.values() if p.piece_type == chess.KING]
        if sorted(kings) != [chess.BLACK, chess.WHITE]:
            self.no_king += 1
            if self.no_king > LOST_STEPS:
                self._lose_board(ev)
            return ev
        self.no_king = 0

        if self.board is None and not self._adopt(ev, seen):
            return ev
        if not self.turn_known and seen == A.placement(self.board):
            mine = autoplay.my_turn_from_title(self.region)
            if mine is not None and mine == self.title_turn:
                self.board.turn = self.me if mine else not self.me
                self.turn_known = True
                ev.append(("turn_unknown", False))
            self.title_turn = mine
        else:
            self.title_turn = None

        if self.request_my_turn and not self.turn_known:
            self.request_my_turn = False
            self.board.turn = self.me
            self.turn_known = True
            ev.append(("turn_unknown", False))

        analysed = False
        if self.turn_known and self.board.turn == self.me and self.suggested != self.board.fen()                 and not self.board.is_game_over():
            self._status(ev, "Your turn — thinking…")
            suggestion = self._analyse()
            if suggestion is None:
                return ev
            ev.append(("suggestion", suggestion))
            self.suggested = suggestion["fen"]
            analysed = True
            self._status(ev, "Your turn")
        elif self.turn_known and self.board.turn != self.me and not self.board.is_game_over():
            self._status(ev, "Waiting for your opponent's move…")
        elif not self.turn_known:
            self._status(ev, "Working out whose turn it is — waiting for a move (or press 'My turn')")
        if self.board.is_game_over():
            self._status(ev, f"Game over: {self.board.result()}")

        if seen == A.placement(self.board):
            self.stable_count, self.fails = 0, 0
            if self.autoplay and not analysed:
                self._autoplay(ev)
            return ev
        if seen == self.stable:
            self.stable_count += 1
        else:
            self.stable, self.stable_count = seen, 0
        if self.stable_count < 2:
            return ev

        moves = A.find_move(self.board, seen)
        if moves is None and not self.turn_known:
            alt = self.board.copy()
            alt.turn = not alt.turn
            moves = A.find_move(alt, seen)
            if moves:
                self.board = alt
        if moves:
            if not self.turn_known:
                self.turn_known = True
                ev.append(("turn_unknown", False))
            for mv in moves:
                who = "You" if self.board.turn == self.me else "Opponent"
                san = self.board.san(mv)
                if who == "You":
                    quality = self._judge(mv)
                    if quality is not None:
                        ev.append(("quality", quality))
                self.board.push(mv)
                ev.append(("move", who, san))
            self.fails = 0
            self._emit_position(ev, moves[-1].uci())
        else:
            self.fails += 1
            if self.fails >= 20:
                self.save(ev)
                self._adopt(ev, seen)
        return ev

    def _adopt(self, ev, seen):
        if seen != self.stable:
            self.stable, self.stable_count = seen, 0
            return False
        turns = [t for t in (self.me, not self.me) if A.board_from_seen(seen, t).is_valid()]
        if not turns:
            self._status(ev, "Can't read a legal position — waiting for the board to be fully visible")
            return False
        self.board = A.board_from_seen(seen, turns[0])
        self.turn_known = len(turns) == 1
        self.title_turn = None
        self.suggested = None
        self.analysis = None
        self.fails = 0
        self._emit_position(ev)
        ev.append(("turn_unknown", not self.turn_known))
        return True

    def set_autoplay(self, on):
        self.play_fen = None
        self.play_tries = 0
        self.play_time = 0.0
        self.last_status = None
        self.autoplay = on

    def _autoplay(self, ev):
        fen = self.board.fen()
        if not self.turn_known or self.board.turn != self.me or self.suggested != fen                 or self.board.is_game_over():
            return
        if self.analysis is None or self.analysis[0] != fen or not self.analysis[1]:
            self.suggested = None
            return
        pv = self.analysis[1][0].get("pv")
        if not pv or pv[0] not in self.board.legal_moves:
            self.analysis = None
            self.suggested = None
            return
        if self.play_fen != fen:
            self.play_fen, self.play_tries, self.play_time = fen, 0, 0.0
        if self.play_tries >= AUTOPLAY_TRIES:
            self._status(ev, "Auto-play: the board didn't react — start the game, then tick it again")
            return
        if time.time() - self.play_time < AUTOPLAY_RETRY:
            return
        if self.paused or not self.autoplay:
            return
        problem = autoplay.play(self.region, self.white_bottom, pv[0])
        if problem:
            self._status(ev, problem)
            return
        self.play_tries += 1
        self.play_time = time.time()

    def _engine_analyse(self, think, **kw):
        for attempt in (1, 2):
            if self.engine is None:
                self.engine = self.engine_factory()
            try:
                return self.engine.analyse(self.board, chess.engine.Limit(time=think), **kw)
            except (chess.engine.EngineError, TimeoutError):
                self._drop_engine()
                if attempt == 2:
                    raise

    def _lines(self, think):
        fen = self.board.fen()
        if self.analysis is None or self.analysis[0] != fen:
            infos = self._engine_analyse(think, multipv=3)
            lines = [i for i in infos if i.get("pv") and i.get("score") is not None]
            if not lines:
                self.analysis = None
                return []
            self.analysis = (fen, lines)
        return self.analysis[1]

    def _judge(self, mv):
        b = self.board
        think = min(self.think, 0.6)
        lines = self._lines(think)
        if not lines:
            return None
        best = lines[0]["pv"][0]
        played = next((i for i in lines if i["pv"][0] == mv), None)
        if played is None:
            played = self._engine_analyse(think, root_moves=[mv])
            if played.get("score") is None:
                return None
        before = A.win_percent(lines[0]["score"], self.me)
        after = A.win_percent(played["score"], self.me)
        second = A.win_percent(lines[1]["score"], self.me) if len(lines) > 1 else None
        san = b.san(mv)
        return {
            "rating": A.rate_move(before, after, mv == best or san.endswith("#"), second, b.legal_moves.count()),
            "san": san,
            "uci": mv.uci(),
            "loss": max(0.0, before - after),
            "best_san": b.san(best),
            "best_from": chess.square_name(best.from_square),
            "best_to": chess.square_name(best.to_square),
            "is_best": mv == best,
        }

    def _analyse(self):
        b = self.board
        infos = self._lines(self.think)
        if not infos:
            return None
        best = infos[0]
        mv = best["pv"][0]
        why = A.explain(b, mv)
        return {
            "fen": b.fen(),
            "san": b.san(mv),
            "uci": mv.uci(),
            "piece": chess.piece_name(b.piece_at(mv.from_square).piece_type),
            "from": chess.square_name(mv.from_square),
            "to": chess.square_name(mv.to_square),
            "eval": A.fmt_score(best["score"], self.me),
            "white_cp": _white_cp(best["score"]),
            "note": why,
            "line": b.variation_san(best["pv"][:8]),
            "alts": [(b.san(i["pv"][0]), A.fmt_score(i["score"], self.me)) for i in infos[1:]],
        }


def _white_cp(score):
    s = score.white()
    if s.is_mate():
        return 10000 if s.mate() > 0 else -10000
    return s.score()
