import os

import chess
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

ASSETS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets")
LETTERS = "KQRBNP"
THEMES = {
    "chesscom": ((210, 236, 235), (82, 149, 115)),
    "lichess": ((181, 217, 240), (99, 136, 181)),
    "dark": ((84, 78, 74), (52, 47, 44)),
    "low_contrast": ((142, 150, 152), (126, 134, 137)),
}


def load_set(name, folder=ASSETS):
    sheet = cv2.imread(os.path.join(folder, name + ".png"), cv2.IMREAD_UNCHANGED)
    size = sheet.shape[0] // 2
    out = {}
    for row, white in enumerate((True, False)):
        for col, letter in enumerate(LETTERS):
            key = letter if white else letter.lower()
            out[key] = sheet[row * size:(row + 1) * size, col * size:(col + 1) * size]
    return out


def flat_set(name="cburnett"):
    out = {}
    for letter, sprite in load_set(name).items():
        flat = sprite.copy()
        flat[:, :, :3] = (248, 248, 248) if letter.isupper() else (82, 83, 86)
        out[letter] = flat
    return out


def wood_texture(side, seed=3):
    rng = np.random.default_rng(seed)
    out = np.zeros((side, side, 3), np.float32)
    edges = np.rint(np.linspace(0, side, 9)).astype(int)
    for r in range(8):
        for c in range(8):
            h, w = edges[r + 1] - edges[r], edges[c + 1] - edges[c]
            base = np.array((150, 200, 228) if (r + c) % 2 == 0 else (62, 104, 150), np.float32)
            grain = cv2.GaussianBlur(rng.normal(0, 1, (h, w)).astype(np.float32), (0, 0), sigmaX=14, sigmaY=1.1)
            grain *= 9 / max(1e-6, grain.std())
            tone = rng.normal(0, 5)
            out[edges[r]:edges[r + 1], edges[c]:edges[c + 1]] = base + (grain + tone)[:, :, None]
    return np.clip(out, 0, 255).astype(np.uint8)


def draw_board(fen, side, theme="lichess", pieces=None, white_bottom=True, coords=True, last_move=None):
    if isinstance(theme, np.ndarray):
        img = cv2.resize(theme, (side, side), interpolation=cv2.INTER_AREA).astype(np.float32)
        light, dark = (210, 225, 235), (70, 90, 110)
    elif theme == "wood":
        img = wood_texture(side).astype(np.float32)
        light, dark = (150, 200, 228), (62, 104, 150)
    else:
        light, dark = THEMES[theme]
        img = np.zeros((side, side, 3), np.float32)
    flat = not isinstance(theme, np.ndarray) and theme != "wood"
    edges = np.rint(np.linspace(0, side, 9)).astype(int)
    pieces = pieces or load_set("cburnett")
    board = chess.Board(fen)
    marked = [chess.parse_square(s) for s in (last_move or ())]
    for r in range(8):
        for c in range(8):
            y0, y1, x0, x1 = edges[r], edges[r + 1], edges[c], edges[c + 1]
            cell = img[y0:y1, x0:x1]
            if flat:
                cell[:] = light if (r + c) % 2 == 0 else dark
            sq = chess.square(c, 7 - r) if white_bottom else chess.square(7 - c, r)
            if sq in marked:
                cell[:] = cell * 0.59 + np.array((0, 199, 155), np.float32) * 0.41
    if coords:
        pil = Image.fromarray(cv2.cvtColor(img.astype(np.uint8), cv2.COLOR_BGR2RGB))
        d = ImageDraw.Draw(pil)
        font = _font(max(9, side // 46))
        for i in range(8):
            rank = str(8 - i) if white_bottom else str(i + 1)
            file = "abcdefgh"[i if white_bottom else 7 - i]
            d.text((edges[0] + 3, edges[i] + 1), rank, fill=(dark if i % 2 == 0 else light)[::-1], font=font)
            d.text((edges[i + 1] - 3, side - 2), file, fill=(light if i % 2 == 0 else dark)[::-1], font=font, anchor="rb")
        img = cv2.cvtColor(np.array(pil), cv2.COLOR_RGB2BGR).astype(np.float32)
    for sq, piece in board.piece_map().items():
        f, k = chess.square_file(sq), chess.square_rank(sq)
        c, r = (f, 7 - k) if white_bottom else (7 - f, k)
        w, h = edges[c + 1] - edges[c], edges[r + 1] - edges[r]
        sprite = cv2.resize(pieces[piece.symbol()], (w, h), interpolation=cv2.INTER_AREA).astype(np.float32)
        a = sprite[:, :, 3:] / 255
        cell = img[edges[r]:edges[r + 1], edges[c]:edges[c + 1]]
        cell[:] = cell * (1 - a) + sprite[:, :, :3] * a
    return np.clip(img, 0, 255).astype(np.uint8)


def _font(size):
    for name in ("segoeui.ttf", "arial.ttf", "DejaVuSans.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default()


def screen(board, size=(1920, 1080), at=(300, 150), light_page=False, sidebar=True):
    w, h = size
    side = board.shape[0]
    bg, panel, fg = ((237, 235, 233), (255, 255, 255), (60, 60, 60)) if light_page else ((22, 21, 18), (38, 36, 33), (186, 186, 186))
    pil = Image.new("RGB", (w, h), bg)
    d = ImageDraw.Draw(pil)
    d.rectangle((0, 0, w, 38), fill=(222, 225, 230) if light_page else (32, 33, 36))
    for i in range(4):
        d.rounded_rectangle((8 + i * 210, 6, 210 + i * 210, 37), 8, fill=panel)
        d.text((20 + i * 210, 12), f"Tab {i} - Play Stockfish", fill=fg, font=_font(13))
    d.rounded_rectangle((90, 44, w - 200, 70), 13, fill=panel)
    d.text((110, 48), "https://example.org/analysis/standard", fill=fg, font=_font(14))
    d.line((0, 76, w, 76), fill=(90, 90, 90))
    x, y = at
    if sidebar:
        sx = x + side + 24
        if sx + 160 < w:
            right = min(w - 8, sx + 340)
            for j, clock in enumerate(("10:00", "09:41")):
                cy = y + j * (side - 60)
                d.rectangle((sx, cy, sx + 150, cy + 58), fill=(56, 90, 34) if j else panel)
                d.text((sx + 10, cy + 2), clock, fill=(255, 255, 255) if j or not light_page else fg, font=_font(42))
            top = y + 80
            for i in range(max(0, (side - 170) // 26)):
                d.rectangle((sx, top + i * 26, right, top + i * 26 + 25), fill=panel if i % 2 else bg)
                d.text((sx + 8, top + i * 26 + 3), f"{i + 1}.   Nf{i % 8 + 1}      Bxc{i % 8 + 1}+", fill=fg, font=_font(15))
        for i in range(8):
            if x > 150:
                d.rounded_rectangle((12, y + i * 44, x - 30, y + i * 44 + 36), 6, fill=panel)
                d.text((24, y + i * 44 + 8), f"Menu item {i}", fill=fg, font=_font(14))
    out = cv2.cvtColor(np.array(pil), cv2.COLOR_RGB2BGR)
    out[y:y + side, x:x + side] = board
    return out
