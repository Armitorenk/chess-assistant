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
DEFAULT_ENGINE_PATH = os.path.join(BASE, "engine", "stockfish.exe")
ENGINE_CONFIG_PATH = os.path.join(BASE, "engine_path.txt")
CALIB_PATH = os.path.join(BASE, "calibration.npz")
REGION_PATH = os.path.join(BASE, "region.json")
GAMES_DIR = os.path.join(BASE, "games")

SQ = 64
MARGIN = 5
MIN_SIDE = 80
CORNER = 9
NOISE_RANK = 60
OCC_THR = 0.06
EDGE_CAP = 40.0
MIN_SIDE_GAP = 25.0
MIN_TRUST = 0.86
CALIB_VERSION = 2


def _load_engine_path():
    if not os.path.exists(DEFAULT_ENGINE_PATH):
        try:
            with open(ENGINE_CONFIG_PATH, encoding="utf-8") as f:
                path = f.read().strip()
            if os.path.isfile(path):
                return path
        except (OSError, UnicodeDecodeError):
            pass
    return DEFAULT_ENGINE_PATH


ENGINE_PATH = _load_engine_path()


def set_engine_path(path):
    global ENGINE_PATH
    with open(ENGINE_CONFIG_PATH, "w", encoding="utf-8") as f:
        f.write(path)
    ENGINE_PATH = path


def grab(region):
    with mss.mss() as s:
        mon = {"left": region[0], "top": region[1], "width": region[2], "height": region[3]}
        img = np.array(s.grab(mon))[:, :, :3]
    return np.ascontiguousarray(img)


def _signed_profile(gray, start, cell):
    diff = np.diff(gray, axis=1)
    pos = (np.arange(gray.shape[0]) + 0.5 - start) / cell
    row = np.floor(pos).astype(int)
    sign = np.where(row % 2 == 0, 1.0, -1.0)
    sign[(row < 0) | (row > 7) | (np.abs(pos - np.rint(pos)) < 0.04)] = 0
    limit = np.clip(diff, -EDGE_CAP, EDGE_CAP)
    return (limit * sign[:, None]).sum(axis=0)


def _line_scores(profile, count, cell):
    idx = np.rint(np.arange(count)[:, None] + np.arange(1, 8) * cell).astype(int) - 1
    signs = np.where(np.arange(1, 8) % 2 == 0, 1.0, -1.0)
    return (profile[np.clip(idx, 0, len(profile) - 1)] * signs).sum(axis=1)


def refine_region(region, image=None, origin=(0, 0)):
    x, y, side, _ = (int(v) for v in region)
    pad = max(4, side // 40)
    if image is None:
        with mss.mss() as s:
            mon = s.monitors[0]
        left, top = mon["left"], mon["top"]
        right, bottom = left + mon["width"], top + mon["height"]
    else:
        left, top = origin
        right, bottom = left + image.shape[1], top + image.shape[0]
    x0, y0 = max(left, x - pad), max(top, y - pad)
    x1, y1 = min(right, x + side + pad), min(bottom, y + side + pad)
    w, h = x1 - x0, y1 - y0
    if min(w, h) < MIN_SIDE:
        return [x, y, side, side]
    if image is None:
        img = grab([x0, y0, w, h])
    else:
        img = image[y0 - top:y1 - top, x0 - left:x1 - left]
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY).astype(np.float32)
    gx = _signed_profile(gray, y - y0, side / 8)
    gy = _signed_profile(gray.T, x - x0, side / 8)
    best, best_score = [x, y, side, side], 0.0
    for s2 in range(max(MIN_SIDE, side - pad), min(side + pad, w, h) + 1):
        sx = _line_scores(gx, w - s2 + 1, s2 / 8)
        sy = _line_scores(gy, h - s2 + 1, s2 / 8)
        dx, dy = int(sx.argmax()), int(sy.argmax())
        score = float(sx[dx] + sy[dy])
        if score > best_score:
            best_score, best = score, [x0 + dx, y0 + dy, s2, s2]
    return best


def squares(img):
    img = cv2.resize(img, (SQ * 8, SQ * 8), interpolation=cv2.INTER_AREA)
    return [[img[r * SQ:(r + 1) * SQ, c * SQ:(c + 1) * SQ] for c in range(8)] for r in range(8)]


def _background(sq):
    sq = sq[MARGIN:-MARGIN, MARGIN:-MARGIN]
    n = CORNER
    corners = np.stack([sq[:n, :n], sq[:n, -n:]]).reshape(2, -1, 3).astype(np.float32)
    bg = np.median(corners.reshape(-1, 3), axis=0)
    noise = float(np.percentile(np.abs(corners - bg).max(axis=2), 75, axis=1).mean())
    return sq, bg, noise


def _segment(sq, noise=None):
    sq, bg, own = _background(sq)
    thr = max(9.0, min(48.0, 6.0 + (own if noise is None else noise) * 3.4))
    diff = np.abs(sq.astype(np.float32) - bg).max(axis=2)
    mask = cv2.morphologyEx((diff > thr).astype(np.uint8), cv2.MORPH_OPEN, np.ones((2, 2), np.uint8))
    cnts, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    size = mask.shape[0]
    lo, hi = int(size * 0.28), int(size * 0.72)
    keep = []
    if mask[lo:hi, lo:hi].mean() < 0.02:
        cnts = []
    for cnt in cnts:
        x, y, w, h = cv2.boundingRect(cnt)
        if cv2.contourArea(cnt) > 15 and x < hi and x + w > lo and y < hi and y + h > lo:
            keep.append(cnt)
    filled = np.zeros_like(mask)
    if keep:
        cv2.drawContours(filled, keep, -1, 1, thickness=cv2.FILLED)
    return sq, filled


def describe(sq, noise=None):
    sq, filled = _segment(sq, noise)
    gray = cv2.cvtColor(sq, cv2.COLOR_BGR2GRAY)
    if filled.any():
        inner = cv2.erode(filled, np.ones((3, 3), np.uint8))
        body = (inner if inner.sum() >= 30 else filled).astype(bool)
        lab = cv2.cvtColor(sq, cv2.COLOR_BGR2LAB)[body]
        color = np.median(lab, axis=0).astype(np.float32)
        bright = float(gray[body].mean())
        gx, gy = cv2.Sobel(gray, cv2.CV_32F, 1, 0), cv2.Sobel(gray, cv2.CV_32F, 0, 1)
        edge = float((np.hypot(gx, gy)[body] > 120).mean())
    else:
        color, bright, edge = np.zeros(3, np.float32), 0.0, 0.0
    tone = cv2.GaussianBlur(gray, (5, 5), 0).astype(np.float32)
    return {"mask": filled.astype(bool), "area": float(filled.mean()), "bright": bright, "edge": edge,
            "color": color, "tone": tone}


def features(sq):
    d = describe(sq)
    return d["mask"], d["area"], d["bright"]


def iou(a, b):
    u = np.logical_or(a, b).sum()
    return np.logical_and(a, b).sum() / u if u else 0.0


START_ROWS = {
    0: "rnbqkbnr", 1: "pppppppp", 6: "PPPPPPPP", 7: "RNBQKBNR"}
START_OCC = np.array([[r in START_ROWS] * 8 for r in range(8)])


class CalibrationError(Exception):
    pass


def describe_all(sqs):
    if isinstance(sqs[0][0], dict):
        return sqs
    noise = np.array([[_background(sqs[r][c])[2] for c in range(8)] for r in range(8)])
    parity = np.add.outer(np.arange(8), np.arange(8)) % 2
    level = [float(np.percentile(noise[parity == p], NOISE_RANK)) for p in (0, 1)]
    return [[describe(sqs[r][c], level[parity[r, c]]) for c in range(8)] for r in range(8)]


def _occupied(info):
    return np.array([[d["area"] > OCC_THR for d in row] for row in info])


def occupancy(sqs):
    return _occupied(describe_all(sqs))


def _start_side(info):
    if not (_occupied(info) == START_OCC).all():
        raise CalibrationError("this is not the starting position")
    pairs = [(info[r][c]["mask"], info[r][7 - c]["mask"]) for r in (0, 7) for c in (0, 2)]
    pairs += [(info[r][0]["mask"], info[r][c]["mask"]) for r in (1, 6) for c in range(1, 8)]
    if float(np.median([iou(a, b) for a, b in pairs])) < 0.7:
        raise CalibrationError("the piece shapes are not clear enough")
    top = np.array([info[r][c]["bright"] for r in (0, 1) for c in range(8)])
    bottom = np.array([info[r][c]["bright"] for r in (6, 7) for c in range(8)])
    gap = float(np.median(bottom) - np.median(top))
    if abs(gap) < MIN_SIDE_GAP:
        raise CalibrationError("White and Black pieces look too similar")
    return gap > 0


def start_side(sqs):
    return _start_side(describe_all(sqs))


def calibrate(region, white_bottom, sqs=None):
    if sqs is None:
        sqs = squares(grab(region))
    info = describe_all(sqs)
    if _start_side(info) != bool(white_bottom):
        raise CalibrationError("could not tell which side is White")
    letters, found = [], []
    for r, row in START_ROWS.items():
        for c in range(8):
            letters.append(row[c] if white_bottom else START_ROWS[7 - r][7 - c])
            found.append(info[r][c])
    brights = np.array([d["bright"] for d in found], np.float32)
    white = np.array([x.isupper() for x in letters])
    empty_max = max(info[r][c]["area"] for r in range(2, 6) for c in range(8))
    calib = {
        "empty_thr": float((min(d["area"] for d in found) + empty_max) / 2),
        "w_bright": float(np.median(brights[white])), "b_bright": float(np.median(brights[~white])),
        "letters": letters, "brights": brights,
        "masks": np.array([d["mask"] for d in found]),
        "areas": np.array([d["area"] for d in found], np.float32),
        "edges": np.array([d["edge"] for d in found], np.float32),
        "colors": np.array([d["color"] for d in found], np.float32),
        "tones": np.array([d["tone"] for d in found], np.float32),
    }
    seen, _ = _read(info, calib, white_bottom)
    if seen != placement(chess.Board()):
        raise CalibrationError("some pieces look the same to me")
    return calib


CALIB_ARRAYS = ("masks", "brights", "areas", "edges", "colors", "tones")


def save_calib(c):
    np.savez_compressed(CALIB_PATH, version=np.array(CALIB_VERSION), letters=np.array(c["letters"]),
                        meta=np.array([c["empty_thr"], c["w_bright"], c["b_bright"]]),
                        **{k: c[k] for k in CALIB_ARRAYS})


def load_calib():
    with np.load(CALIB_PATH, allow_pickle=False) as d:
        if "version" not in d.files or int(d["version"]) != CALIB_VERSION:
            raise CalibrationError("the saved calibration is from an older version")
        calib = {k: d[k] for k in CALIB_ARRAYS}
        calib["letters"] = [str(x) for x in d["letters"]]
        calib["empty_thr"], calib["w_bright"], calib["b_bright"] = (float(v) for v in d["meta"])
    count, size = len(calib["letters"]), SQ - 2 * MARGIN
    if count != 32 or calib["masks"].shape != (count, size, size) or calib["tones"].shape != (count, size, size):
        raise CalibrationError("the saved calibration is damaged")
    return calib


def _match(d, calib):
    masks = calib["masks"]
    both = np.logical_and(masks, d["mask"])
    common = both.sum(axis=(1, 2))
    shape = common / np.maximum(1, np.logical_or(masks, d["mask"]).sum(axis=(1, 2)))
    gap = (np.abs(calib["tones"] - d["tone"]) * both).sum(axis=(1, 2)) / np.maximum(1, common)
    tone = 1 - np.minimum(1, gap / 100)
    color = 1 - np.minimum(1, np.linalg.norm(calib["colors"] - d["color"], axis=1) / 120)
    bright = 1 - np.minimum(1, np.abs(calib["brights"] - d["bright"]) / 120)
    edge = 1 - np.minimum(1, np.abs(calib["edges"] - d["edge"]) * 2)
    fill = np.minimum(calib["areas"], d["area"]) / np.maximum(calib["areas"], d["area"])
    return 0.45 * shape + 0.25 * tone + 0.10 * color + 0.08 * bright + 0.05 * edge + 0.07 * fill


def _settle_kings(scores):
    for king, others in (("K", "QRBNP"), ("k", "qrbnp")):
        lead = {pos: s[king] - max(s[x] for x in others) for pos, s in scores.items()}
        side = [pos for pos, s in scores.items() if max(s, key=s.get) in king + others]
        if not side:
            continue
        chosen = max(side, key=lead.get)
        for pos in side:
            if pos != chosen:
                scores[pos][king] = -1.0
            elif -0.04 < lead[pos] <= 0:
                scores[pos][king] = max(scores[pos].values()) + 1e-6


def _read(info, calib, white_bottom):
    scores = {}
    for r in range(8):
        for c in range(8):
            if info[r][c]["area"] < calib["empty_thr"]:
                continue
            best = {}
            for letter, s in zip(calib["letters"], _match(info[r][c], calib)):
                best[letter] = max(best.get(letter, 0.0), float(s))
            scores[(r, c)] = best
    trust = float(np.median([max(s.values()) for s in scores.values()])) if scores else 0.0
    _settle_kings(scores)
    pieces = {}
    for (r, c), s in scores.items():
        file, rank = (c, 7 - r) if white_bottom else (7 - c, r)
        pieces[chess.square(file, rank)] = chess.Piece.from_symbol(max(s, key=s.get))
    return pieces, trust


def read_board_checked(region, calib, white_bottom, sqs=None):
    if sqs is None:
        sqs = squares(grab(region))
    info = describe_all(sqs)
    pieces, trust = _read(info, calib, white_bottom)
    return pieces, trust >= MIN_TRUST


def read_board(region, calib, white_bottom, sqs=None):
    return read_board_checked(region, calib, white_bottom, sqs)[0]


def placement(board):
    return {sq: board.piece_at(sq) for sq in chess.SQUARES if board.piece_at(sq)}


def find_move(board, seen):
    for mv in list(board.legal_moves):
        board.push(mv)
        ok = placement(board) == seen
        board.pop()
        if ok:
            return [mv]
    for mv in list(board.legal_moves):
        board.push(mv)
        for mv2 in list(board.legal_moves):
            board.push(mv2)
            ok = placement(board) == seen
            board.pop()
            if ok:
                board.pop()
                return [mv, mv2]
        board.pop()
    return None


def board_from_seen(seen, turn):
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
    s = score.pov(pov)
    if s.is_mate():
        return 100.0 if s > chess.engine.Cp(0) else 0.0
    return 100 / (1 + math.exp(-0.00368208 * max(-1000, min(1000, s.score()))))


def rate_move(win_before, win_after, is_best, second_win=None, legal_count=2):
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


def save_game(board, me):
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
