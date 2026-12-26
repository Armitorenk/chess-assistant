"""
Shared helpers for the Chess Assistant: screen capture, piece recognition,
move matching, engine-output formatting and PGN saving.
"""
import os
import math
import datetime

import cv2
import numpy as np
import mss
import chess
import chess.engine
import chess.pgn

BASE = os.path.dirname(os.path.abspath(__file__))
ENGINE_PATH = os.path.join(BASE, "engine", "stockfish.exe")
CALIB_PATH = os.path.join(BASE, "calibration.npz")
REGION_PATH = os.path.join(BASE, "region.json")
GAMES_DIR = os.path.join(BASE, "games")

SQ = 64          # every square is resized to this
MARGIN = 5       # pixels cropped from each square edge (skips highlight borders)


# ---------------------------------------------------------------- screen
def grab(region):
    """Screenshot of region [x, y, w, h] as a BGR array."""
    with mss.mss() as s:
        mon = {"left": region[0], "top": region[1], "width": region[2], "height": region[3]}
        img = np.array(s.grab(mon))[:, :, :3]
    return np.ascontiguousarray(img)


def refine_region(region):
    """Nudges a selection by a few pixels so it lines up best with the square grid."""
    x, y, side, _ = region
    best, best_score = region, -1
    pad = max(4, side // 40)
    img = grab([x - pad, y - pad, side + 2 * pad, side + 2 * pad])
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY).astype(np.float32)
    gx = np.abs(np.diff(gray, axis=1)).sum(axis=0)
    gy = np.abs(np.diff(gray, axis=0)).sum(axis=1)
    for ds in range(-pad, pad + 1):
        s2 = side + ds
        cell = s2 / 8
        for dx in range(0, 2 * pad - max(ds, 0) + 1):
            sx = sum(gx[min(len(gx) - 1, int(round(dx + i * cell)))] for i in range(1, 8))
            for dy in range(0, 2 * pad - max(ds, 0) + 1):
                sy = sum(gy[min(len(gy) - 1, int(round(dy + i * cell)))] for i in range(1, 8))
                if sx + sy > best_score:
                    best_score, best = sx + sy, [x - pad + dx, y - pad + dy, s2, s2]
    return best


# ---------------------------------------------------------------- square features
def squares(img):
    """Splits a board image into 8x8 squares in screen order (row 0 = top)."""
    img = cv2.resize(img, (SQ * 8, SQ * 8), interpolation=cv2.INTER_AREA)
    return [[img[r * SQ:(r + 1) * SQ, c * SQ:(c + 1) * SQ] for c in range(8)] for r in range(8)]


def features(sq):
    """Separates the piece from the square background: returns (silhouette mask, filled ratio,
    piece brightness). The background colour is estimated from the square's border, so
    last-move highlights do not matter."""
    sq = sq[MARGIN:-MARGIN, MARGIN:-MARGIN].astype(np.int16)
    border = np.concatenate([sq[0], sq[-1], sq[:, 0], sq[:, -1]])
    bg = np.median(border, axis=0)
    diff = np.abs(sq - bg).max(axis=2)
    mask = (diff > 38).astype(np.uint8)
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((2, 2), np.uint8))
    cnts, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    filled = np.zeros_like(mask)
    cnts = [c for c in cnts if cv2.contourArea(c) > 15]
    if cnts:
        cv2.drawContours(filled, cnts, -1, 1, thickness=cv2.FILLED)
    area = filled.mean()
    if filled.sum() > 0:
        gray = cv2.cvtColor(sq.astype(np.uint8), cv2.COLOR_BGR2GRAY)
        bright = float(np.median(gray[filled.astype(bool)]))
    else:
        bright = 0.0
    return filled.astype(bool), area, bright


def iou(a, b):
    u = np.logical_or(a, b).sum()
    return np.logical_and(a, b).sum() / u if u else 0.0


# ---------------------------------------------------------------- calibration
START_ROWS = {  # screen row -> pieces (white at the bottom)
    0: "rnbqkbnr", 1: "pppppppp", 6: "PPPPPPPP", 7: "RNBQKBNR"}


def calibrate(region, white_bottom):
    """Learns what each piece looks like from a board in the starting position."""
    sqs = squares(grab(region))
    templates = {}   # letter -> [mask, ...]
    brights = {"w": [], "b": []}
    empty_areas = []
    for r in range(8):
        for c in range(8):
            m, area, br = features(sqs[r][c])
            if r in START_ROWS:
                letter = START_ROWS[r][c]
                if not white_bottom:                  # black at the bottom: board rotated 180°
                    letter = START_ROWS[7 - r][7 - c]
                templates.setdefault(letter, []).append(m)
                brights["w" if letter.isupper() else "b"].append(br)
            else:
                empty_areas.append(area)
    piece_min = min(m.mean() for ms in templates.values() for m in ms)
    empty_max = max(empty_areas)
    calib = {
        "empty_thr": float((piece_min + empty_max) / 2),
        "w_bright": float(np.median(brights["w"])), "b_bright": float(np.median(brights["b"])),
        "letters": [], "masks": [],
    }
    for letter, ms in templates.items():
        for m in ms:
            calib["letters"].append(letter)
            calib["masks"].append(m)
    return calib


def save_calib(c):
    np.savez_compressed(CALIB_PATH, masks=np.array(c["masks"]), letters=np.array(c["letters"]),
                        meta=np.array([c["empty_thr"], c["w_bright"], c["b_bright"]]))


def load_calib():
    d = np.load(CALIB_PATH)
    return {"masks": list(d["masks"]), "letters": [str(x) for x in d["letters"]],
            "empty_thr": float(d["meta"][0]), "w_bright": float(d["meta"][1]),
            "b_bright": float(d["meta"][2])}


# ---------------------------------------------------------------- reading the board
def read_board(region, calib, white_bottom):
    """Reads the on-screen board and returns {square: chess.Piece}."""
    sqs = squares(grab(region))
    mid = (calib["w_bright"] + calib["b_bright"]) / 2
    pieces = {}
    for r in range(8):
        for c in range(8):
            m, area, br = features(sqs[r][c])
            if area < calib["empty_thr"]:
                continue
            is_white = br > mid
            if calib["w_bright"] < calib["b_bright"]:
                is_white = not is_white
            best, best_s = None, -1
            for letter, tm in zip(calib["letters"], calib["masks"]):
                if letter.isupper() != is_white:
                    continue
                s = iou(m, tm)
                if s > best_s:
                    best_s, best = s, letter
            if best is None:
                continue
            file, rank = (c, 7 - r) if white_bottom else (7 - c, r)
            pieces[chess.square(file, rank)] = chess.Piece.from_symbol(best)
    return pieces


def placement(board):
    return {sq: board.piece_at(sq) for sq in chess.SQUARES if board.piece_at(sq)}


def find_move(board, seen):
    """Finds the legal move(s) that take the known position to the one on screen."""
    for mv in board.legal_moves:
        board.push(mv)
        ok = placement(board) == seen
        board.pop()
        if ok:
            return [mv]
    for mv in board.legal_moves:           # one move was missed in between
        board.push(mv)
        for mv2 in board.legal_moves:
            board.push(mv2)
            ok = placement(board) == seen
            board.pop()
            if ok:
                board.pop()
                return [mv, mv2]
        board.pop()
    return None


def board_from_seen(seen, turn):
    """Builds a board from a read position (castling rights guessed from home squares)."""
    b = chess.Board(None)
    for sq, p in seen.items():
        b.set_piece_at(sq, p)
    b.turn = turn
    rights = ""
    if b.piece_at(chess.E1) == chess.Piece.from_symbol("K"):
        if b.piece_at(chess.H1) == chess.Piece.from_symbol("R"): rights += "K"
        if b.piece_at(chess.A1) == chess.Piece.from_symbol("R"): rights += "Q"
    if b.piece_at(chess.E8) == chess.Piece.from_symbol("k"):
        if b.piece_at(chess.H8) == chess.Piece.from_symbol("r"): rights += "k"
        if b.piece_at(chess.A8) == chess.Piece.from_symbol("r"): rights += "q"
    b.set_castling_fen(rights or "-")
    return b


# ---------------------------------------------------------------- engine output
def fmt_score(score, pov):
    s = score.pov(pov)
    if s.is_mate():
        m = s.mate()
        return f"You {'mate' if m > 0 else 'get mated'} in {abs(m)}"
    cp = s.score() / 100
    if abs(cp) < 0.3:
        verdict = "equal"
    elif cp > 0:
        verdict = "you're better" if cp < 2 else "you're winning"
    else:
        verdict = "opponent is better" if cp > -2 else "you're losing"
    return f"{cp:+.2f} ({verdict})"


def win_percent(score, pov):
    """Winning chance (0-100) of `pov` — same Lichess formula as review/src/lib/winprob.ts."""
    s = score.pov(pov)
    if s.is_mate():
        return 100.0 if s > chess.engine.Cp(0) else 0.0
    return 100 / (1 + math.exp(-0.00368208 * max(-1000, min(1000, s.score()))))


def rate_move(win_before, win_after, is_best, second_win=None, legal_count=2):
    """Name of a move's quality; thresholds match review/src/lib/classify.ts."""
    if legal_count == 1:
        return "Forced"
    if is_best:
        only_move = second_win is not None and win_before - second_win >= 10
        return "Great" if only_move and second_win < 85 and win_before >= 30 else "Best"
    loss = win_before - win_after
    for limit, name in ((2, "Excellent"), (5, "Good"), (10, "Inaccuracy"), (20, "Mistake")):
        if loss < limit:
            return name
    return "Blunder"


def explain(board, mv):
    """Short note on what a move does (capture, promotion, castling, check, mate)."""
    parts = []
    if board.is_capture(mv):
        victim = board.piece_at(mv.to_square) or chess.Piece(chess.PAWN, not board.turn)
        parts.append(f"takes the {chess.piece_name(victim.piece_type)}")
    if mv.promotion:
        parts.append("promotes")
    if board.is_castling(mv):
        parts.append("castles: king to safety")
    board.push(mv)
    if board.is_checkmate():
        parts.append("CHECKMATE!")
    elif board.is_check():
        parts.append("check")
    board.pop()
    return ", ".join(parts)


# ---------------------------------------------------------------- saving games
def save_game(board, me):
    """Saves the game as PGN in games/ (the Game Review app reads it from there)."""
    if not board.move_stack:
        return None
    os.makedirs(GAMES_DIR, exist_ok=True)
    game = chess.pgn.Game.from_board(board)
    now = datetime.datetime.now()
    game.headers["Event"] = "Training vs bot"
    game.headers["Site"] = "Chess Assistant"
    game.headers["Date"] = now.strftime("%Y.%m.%d")
    game.headers["White"] = "You" if me == chess.WHITE else "Bot"
    game.headers["Black"] = "You" if me == chess.BLACK else "Bot"
    game.headers["Result"] = board.result() if board.is_game_over() else "*"
    path = os.path.join(GAMES_DIR, now.strftime("%Y-%m-%d_%H-%M-%S") + ".pgn")
    with open(path, "w", encoding="utf-8") as f:
        print(game, file=f)
    return path
