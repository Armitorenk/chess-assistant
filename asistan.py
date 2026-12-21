"""
Satranç Antrenman Asistanı - bota karşı oynarken ekrandaki tahtayı okur,
Stockfish ile en iyi hamleyi ve nedenini (değerlendirme + devam çizgisi) söyler.

Akış:
  1) Rengini ve düşünme süresini sorar.
  2) Ekranda tahtanın yerini fareyle seçersin (bir kere; kaydedilir).
  3) Taş tanıma için tahta BAŞLANGIÇ POZİSYONUNDAyken kalibrasyon yapar (tema başına bir kere).
  4) Ekranı izler; her hamleyi otomatik algılar, sıra sana gelince en iyi hamleyi yazar.
"""
import os
import sys
import time
import json
import datetime

import cv2
import numpy as np
import mss
import chess
import chess.engine
import chess.pgn

BASE = os.path.dirname(os.path.abspath(__file__))
ENGINE_PATH = os.path.join(BASE, "engine", "stockfish.exe")
CALIB_PATH = os.path.join(BASE, "kalibrasyon.npz")
REGION_PATH = os.path.join(BASE, "bolge.json")
GAMES_DIR = os.path.join(BASE, "oyunlar")

SQ = 64          # her kare bu boyuta ölçeklenir
MARGIN = 5       # kare kenarından kırpılan piksel (vurgu çerçevelerini atlamak için)


# ---------------------------------------------------------------- ekran
def grab(region=None):
    with mss.mss() as s:
        mon = s.monitors[1] if region is None else {
            "left": region[0], "top": region[1], "width": region[2], "height": region[3]}
        img = np.array(s.grab(mon))[:, :, :3]
    return np.ascontiguousarray(img)


def select_region():
    full = grab()
    h, w = full.shape[:2]
    scale = min(1.0, 1500 / w, 850 / h)
    small = cv2.resize(full, (int(w * scale), int(h * scale)))
    print("\nAçılan pencerede fareyle TAHTANIN TAM KENARLARINI seçip ENTER'a bas (iptal: C).")
    r = cv2.selectROI("Tahtayi sec - ENTER", small, showCrosshair=False)
    cv2.destroyAllWindows()
    if r[2] < 50 or r[3] < 50:
        sys.exit("Geçerli bir bölge seçilmedi.")
    x, y, rw, rh = [int(v / scale) for v in r]
    side = min(rw, rh)                       # kare yap
    with mss.mss() as s:
        mon = s.monitors[1]
    region = [mon["left"] + x, mon["top"] + y, side, side]
    return refine_region(region)


def refine_region(region):
    """Seçimi birkaç piksel kaydırıp ızgaraya en iyi oturan konumu bulur."""
    x, y, side, _ = region
    best, best_score = region, -1
    pad = max(4, side // 40)
    img = grab([x - pad, y - pad, side + 2 * pad, side + 2 * pad])
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY).astype(np.float32)
    gx = np.abs(np.diff(gray, axis=1)).sum(axis=0)
    gy = np.abs(np.diff(gray, axis=0)).sum(axis=1)
    for ds in range(-pad, pad + 1, 1):
        s2 = side + ds
        cell = s2 / 8
        for dx in range(0, 2 * pad - max(ds, 0) + 1):
            sx = sum(gx[min(len(gx) - 1, int(round(dx + i * cell)))] for i in range(1, 8))
            for dy in range(0, 2 * pad - max(ds, 0) + 1):
                sy = sum(gy[min(len(gy) - 1, int(round(dy + i * cell)))] for i in range(1, 8))
                if sx + sy > best_score:
                    best_score, best = sx + sy, [x - pad + dx, y - pad + dy, s2, s2]
    return best


# ---------------------------------------------------------------- kare özellikleri
def squares(img):
    """8x8 kareyi ekrandaki düzene göre (satır 0 = üst) döndürür."""
    img = cv2.resize(img, (SQ * 8, SQ * 8), interpolation=cv2.INTER_AREA)
    return [[img[r * SQ:(r + 1) * SQ, c * SQ:(c + 1) * SQ] for c in range(8)] for r in range(8)]


def features(sq):
    """Arka planı kareden ayırıp taş siluetini (maske) ve taşın parlaklığını çıkarır.
    Arka plan rengi kare kenarlarından tahmin edildiği için son-hamle vurguları sorun olmaz."""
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


# ---------------------------------------------------------------- kalibrasyon
START_ROWS = {  # ekrandaki satır -> taşlar (beyaz altta)
    0: "rnbqkbnr", 1: "pppppppp", 6: "PPPPPPPP", 7: "RNBQKBNR"}


def calibrate(region, white_bottom):
    sqs = squares(grab(region))
    templates = {}   # harf -> [maske, ...]
    brights = {"w": [], "b": []}
    empty_areas = []
    for r in range(8):
        for c in range(8):
            m, area, br = features(sqs[r][c])
            if r in START_ROWS:
                letter = START_ROWS[r][c]
                if not white_bottom:                  # siyah altta: tahta 180° döner
                    letter = START_ROWS[7 - r][7 - c]
                templates.setdefault(letter, []).append(m)
                brights["w" if letter.isupper() else "b"].append(br)
            else:
                empty_areas.append(area)
    piece_min = min(m.mean() for ms in templates.values() for m in ms)
    empty_max = max(empty_areas)
    if piece_min <= empty_max * 1.5 or piece_min < 0.05:
        print(f"  ! Taş/boş ayrımı zayıf (taş min {piece_min:.3f}, boş max {empty_max:.3f}).")
        print("    Tahta başlangıç pozisyonunda mı ve seçim tam tahtayı mı kapsıyor?")
    wb, bb = np.median(brights["w"]), np.median(brights["b"])
    if wb <= bb:
        print("  ! Beyaz taşlar siyahlardan koyu görünüyor: renk/yön ayarı yanlış olabilir.")
    calib = {
        "empty_thr": float((piece_min + empty_max) / 2),
        "w_bright": float(wb), "b_bright": float(bb),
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


# ---------------------------------------------------------------- tahta okuma
def read_board(region, calib, white_bottom):
    """Ekrandaki tahtayı okuyup {kare: chess.Piece} sözlüğü döndürür."""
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
    """Bilinen pozisyondan ekrandaki pozisyona götüren yasal hamle(leri) bulur."""
    for mv in board.legal_moves:
        board.push(mv)
        ok = placement(board) == seen
        board.pop()
        if ok:
            return [mv]
    for mv in board.legal_moves:           # arada bir hamle kaçırıldıysa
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


# ---------------------------------------------------------------- motor
def fmt_score(score, pov):
    s = score.pov(pov)
    if s.is_mate():
        m = s.mate()
        return f"{abs(m)} hamlede MAT" + (" yapıyorsun" if m > 0 else " yiyorsun")
    cp = s.score() / 100
    if abs(cp) < 0.3:
        verdict = "denge"
    elif cp > 0:
        verdict = "sen öndesin" if cp < 2 else "kazanan durumdasın"
    else:
        verdict = "rakip önde" if cp > -2 else "kaybeden durumdasın"
    return f"{cp:+.2f} ({verdict})"


def explain(board, mv):
    parts = []
    if board.is_capture(mv):
        victim = board.piece_at(mv.to_square) or chess.Piece(chess.PAWN, not board.turn)
        parts.append(f"{chess.piece_name(victim.piece_type)} alıyor")
    if mv.promotion:
        parts.append("terfi")
    if board.is_castling(mv):
        parts.append("rok: şahı güvene alıyor")
    board.push(mv)
    if board.is_checkmate():
        parts.append("MAT!")
    elif board.is_check():
        parts.append("şah çekiyor")
    board.pop()
    return ", ".join(parts)


TR_PIECES = {"pawn": "piyon", "knight": "at", "bishop": "fil", "rook": "kale", "queen": "vezir", "king": "şah"}


def suggest(engine, board, think, me):
    infos = engine.analyse(board, chess.engine.Limit(time=think), multipv=3)
    print("\n" + "=" * 52)
    best = infos[0]
    mv = best["pv"][0]
    piece = TR_PIECES[chess.piece_name(board.piece_at(mv.from_square).piece_type)]
    why = explain(board, mv)
    for k, v in TR_PIECES.items():
        why = why.replace(k, v)
    print(f"  EN İYİ HAMLE:  {board.san(mv)}   ({piece} {chess.square_name(mv.from_square)} -> "
          f"{chess.square_name(mv.to_square)})")
    print(f"  Değerlendirme: {fmt_score(best['score'], me)}")
    if why:
        print(f"  Not:           {why}")
    line = board.variation_san(best["pv"][:8])
    print(f"  Beklenen devam: {line}")
    if len(infos) > 1:
        print("  Alternatifler:")
        for inf in infos[1:]:
            print(f"     {board.san(inf['pv'][0]):8s} {fmt_score(inf['score'], me)}")
    print("=" * 52)


# ---------------------------------------------------------------- oyun kaydı
def save_game(board, me):
    """Oynanan oyunu oyunlar/ klasörüne PGN olarak kaydeder (analiz uygulaması buradan okur)."""
    if not board.move_stack:
        return None
    os.makedirs(GAMES_DIR, exist_ok=True)
    game = chess.pgn.Game.from_board(board)
    now = datetime.datetime.now()
    game.headers["Event"] = "Bota karşı antrenman"
    game.headers["Site"] = "Satranç Antrenman Asistanı"
    game.headers["Date"] = now.strftime("%Y.%m.%d")
    game.headers["White"] = "Sen" if me == chess.WHITE else "Bot"
    game.headers["Black"] = "Sen" if me == chess.BLACK else "Bot"
    game.headers["Result"] = board.result() if board.is_game_over() else "*"
    path = os.path.join(GAMES_DIR, now.strftime("%Y-%m-%d_%H-%M-%S") + ".pgn")
    with open(path, "w", encoding="utf-8") as f:
        print(game, file=f)
    print(f"  Oyun kaydedildi: {path}")
    return path


# ---------------------------------------------------------------- ana akış
def ask(q, options):
    while True:
        a = input(q).strip().lower()
        if a in options:
            return options[a]
        print("  Geçersiz seçim.")


def main():
    print("=" * 52)
    print("     SATRANÇ ANTRENMAN ASİSTANI (bota karşı)")
    print("=" * 52)
    me = ask("Rengin ne? [b]eyaz / [s]iyah: ", {"b": chess.WHITE, "beyaz": chess.WHITE,
                                                 "s": chess.BLACK, "siyah": chess.BLACK})
    t = input("Motor kaç saniye düşünsün? [1]: ").strip()
    think = float(t.replace(",", ".")) if t else 1.0
    white_bottom = (me == chess.WHITE)
    flip = input("Tahtada senin taşların altta mı? [E/h]: ").strip().lower()
    if flip == "h":
        white_bottom = not white_bottom

    region = None
    if os.path.exists(REGION_PATH):
        if input("Kayıtlı tahta konumu kullanılsın mı? [E/h]: ").strip().lower() != "h":
            region = json.load(open(REGION_PATH))
    if region is None:
        region = select_region()
        json.dump(region, open(REGION_PATH, "w"))
    print(f"  Tahta bölgesi: {region}")

    calib = None
    if os.path.exists(CALIB_PATH):
        if input("Kayıtlı taş kalibrasyonu kullanılsın mı? (aynı site/tema) [E/h]: ").strip().lower() != "h":
            calib = load_calib()
    start_known = False
    if calib is None:
        input("\nTahtayı BAŞLANGIÇ POZİSYONUNA getir (hiç hamle yapılmamış) ve ENTER'a bas...")
        calib = calibrate(region, white_bottom)
        save_calib(calib)
        print("  Kalibrasyon kaydedildi.")
        start_known = True

    seen = read_board(region, calib, white_bottom)
    if start_known or placement(chess.Board()) == seen:
        board = chess.Board()
        print("  Başlangıç pozisyonu algılandı.")
    else:
        turn = ask("Oyun ortasından başlıyoruz. Sıra kimde? [b]en / [r]akip: ",
                   {"b": me, "ben": me, "r": not me, "rakip": not me})
        board = board_from_seen(seen, turn)
        if not board.is_valid():
            print("  ! Okunan pozisyon geçersiz görünüyor:", board.fen())
    print("  Pozisyon:", board.fen())

    engine = chess.engine.SimpleEngine.popen_uci(ENGINE_PATH)
    print("\nEkranı izliyorum. Çıkmak için Ctrl+C.\n")
    last_suggested = None
    try:
        stable, stable_count, fails = None, 0, 0
        while not board.is_game_over():
            if board.turn == me and last_suggested != board.fen():
                suggest(engine, board, think, me)
                last_suggested = board.fen()
                print("Hamleni yap, rakibin cevabını bekliyorum...")
            time.sleep(0.25)
            s = read_board(region, calib, white_bottom)
            if s == placement(board):
                stable_count, fails = 0, 0
                continue
            # animasyon bitene kadar bekle: aynı görüntü 2 kez üst üste gelsin
            if s == stable:
                stable_count += 1
            else:
                stable, stable_count = s, 0
            if stable_count < 2:
                continue
            moves = find_move(board, s)
            if moves:
                for mv in moves:
                    who = "Sen" if board.turn == me else "Rakip"
                    print(f"  {who}: {board.san(mv)}")
                    board.push(mv)
                fails = 0
            else:
                fails += 1
                if fails == 8:
                    print("  ! Ekrandaki pozisyonu bir hamleyle eşleştiremedim "
                          "(fare tahtanın üstünde mi, taş sürükleniyor mu?).")
                if fails == 20:
                    print("  ! Pozisyonu ekrandan yeniden kuruyorum.")
                    turn = ask("  Sıra kimde? [b]en / [r]akip: ",
                               {"b": me, "ben": me, "r": not me, "rakip": not me})
                    save_game(board, me)          # yeniden kurmadan önceki kısmı kaybetme
                    board = board_from_seen(s, turn)
                    fails = 0
        print("\nOyun bitti:", board.result())
    except KeyboardInterrupt:
        print("\nÇıkılıyor.")
    finally:
        engine.quit()
        save_game(board, me)


if __name__ == "__main__":
    main()
