"""
Otomatik takip çekirdeği (arayüzden bağımsız, test edilebilir).

- Tahtayı ekranda kendisi bulur (8x8 dama deseni arar).
- Başlangıç pozisyonunu görünce rengini/yönü anlar ve taşları kalibre eder.
- Hamleleri (seninkini ve rakibinkini) yasal hamlelerle eşleştirerek takip eder.
- Sıra sende olunca Stockfish'e sorar.
- Yeni oyun başlayınca önceki oyunu oyunlar/ klasörüne kaydeder.
"""
import os
import time

import cv2
import numpy as np
import mss
import chess
import chess.engine

import asistan as A

OCC_THR = 0.06  # karenin bu oranından fazlası "taş" pikseli ise dolu say


# ---------------------------------------------------------------- tahtayı bulma
def grab_screen():
    """Tüm monitörleri kapsayan ekran görüntüsü + sol üst köşenin ekran koordinatı."""
    with mss.mss() as s:
        mon = s.monitors[0]
        img = np.ascontiguousarray(np.array(s.grab(mon))[:, :, :3])
    return img, (mon["left"], mon["top"])


def _cluster(vals, tol):
    vals = sorted(vals)
    groups = [[vals[0]]]
    for v in vals[1:]:
        if v - groups[-1][-1] <= tol:
            groups[-1].append(v)
        else:
            groups.append([v])
    return [float(np.mean(g)) for g in groups]


def _checker_score(img, x0, y0, s):
    """Aday tahta konumu için dama deseni skoru (yüksek = daha çok tahtaya benziyor)."""
    h, w = img.shape[:2]
    if x0 < 0 or y0 < 0 or x0 + 8 * s > w or y0 + 8 * s > h:
        return -1e9
    p = max(2, int(s * 0.12))
    cols = {0: [], 1: []}
    for r in range(8):
        for c in range(8):
            x, y = int(x0 + c * s), int(y0 + r * s)
            patch = img[y + 1:y + 1 + p, x + 1:x + 1 + p].reshape(-1, 3).astype(np.float32)
            cols[(r + c) % 2].append(np.median(patch, axis=0))
    a, b = np.array(cols[0]), np.array(cols[1])
    between = np.linalg.norm(np.median(a, 0) - np.median(b, 0))
    within = np.mean(np.linalg.norm(a - np.median(a, 0), axis=1)) + np.mean(np.linalg.norm(b - np.median(b, 0), axis=1))
    return between - within


def find_board(img, offset=(0, 0)):
    """Birkaç farklı "düzlük" eşiğiyle dener (dokulu/ahşap tahtalar için)."""
    for thr in (6, 14, 26):
        reg = _find_board(img, offset, thr)
        if reg is not None:
            return reg
    return None


def _find_board(img, offset, thr):
    """
    Ekran görüntüsünde satranç tahtasını bulur; [x, y, kenar, kenar] (ekran koordinatı) ya da None.
    Yöntem: düz renkli (boş) kareleri bulur, aynı boyutta ve ızgaraya dizilmiş olanları gruplar,
    sonra dama deseni skoruyla 8x8'in tam yerini seçer.
    """
    scale = 0.5
    small = cv2.resize(img, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
    grad = cv2.morphologyEx(gray, cv2.MORPH_GRADIENT, np.ones((3, 3), np.uint8))
    flat = (grad < thr).astype(np.uint8)
    n, _, stats, _ = cv2.connectedComponentsWithStats(flat, connectivity=4)
    cands = []
    for i in range(1, n):
        x, y, w, h, area = stats[i]
        if not (10 <= w <= 160 and 10 <= h <= 160):
            continue
        if not (0.85 <= w / h <= 1.18) or area < 0.85 * w * h:
            continue
        cands.append((x, y, w, h))
    if len(cands) < 8:
        return None

    # boyuta göre grupla, en kalabalık ve ızgaraya oturan grubu seç
    best = None
    sizes = _cluster([c[2] for c in cands], 2)
    for sz in sizes:
        group = [c for c in cands if abs(c[2] - sz) <= 2.5]
        if len(group) < 8:
            continue
        cols = _cluster([c[0] for c in group], 3)
        rows = _cluster([c[1] for c in group], 3)
        diffs = [d for d in np.diff(cols).tolist() + np.diff(rows).tolist() if 0.8 * sz <= d <= 1.5 * sz]
        if not diffs:
            continue
        pitch = float(np.median(diffs))
        # her bir kare ızgara üzerinde mi? (sütun/satır başlangıçları pitch'in katları)
        x_ref, y_ref = min(cols), min(rows)
        on_grid = [c for c in group
                   if abs(((c[0] - x_ref) / pitch) - round((c[0] - x_ref) / pitch)) < 0.15
                   and abs(((c[1] - y_ref) / pitch) - round((c[1] - y_ref) / pitch)) < 0.15
                   and round((c[0] - x_ref) / pitch) < 8 and round((c[1] - y_ref) / pitch) < 8]
        if len(on_grid) >= 8 and (best is None or len(on_grid) > best[0]):
            best = (len(on_grid), pitch, x_ref, y_ref, on_grid)
    if best is None:
        return None

    _, pitch, x_ref, y_ref, group = best
    pad = (pitch - np.median([c[2] for c in group])) / 2   # düz bölge kare kenarından biraz içeride başlar
    span_c = int(round((max(c[0] for c in group) - x_ref) / pitch)) + 1
    span_r = int(round((max(c[1] for c in group) - y_ref) / pitch)) + 1
    top = (-1e9, None)
    for kx in range(0, 8 - span_c + 1):
        for ky in range(0, 8 - span_r + 1):
            x0 = x_ref - pad - kx * pitch
            y0 = y_ref - pad - ky * pitch
            sc = _checker_score(small, x0, y0, pitch)
            if sc > top[0]:
                top = (sc, (x0, y0))
    if top[1] is None or top[0] < 15:
        return None
    x0, y0 = top[1]
    side = int(round(pitch * 8 / scale))
    region = [int(round(x0 / scale)) + offset[0], int(round(y0 / scale)) + offset[1], side, side]
    return region


# ---------------------------------------------------------------- yardımcılar
def occupancy(sqs):
    return np.array([[A.features(sqs[r][c])[1] > OCC_THR for c in range(8)] for r in range(8)])


START_OCC = np.array([[r in (0, 1, 6, 7)] * 8 for r in range(8)])


def piece_brightness(sqs, rows):
    vals = [A.features(sqs[r][c])[2] for r in rows for c in range(8)]
    return float(np.median(vals))


# ---------------------------------------------------------------- takipçi
class Tracker:
    """
    step() her çağrıldığında ekranı bir kez okur ve arayüz için olay listesi döndürür:
      ("status", metin) · ("position", fen, beyaz_altta, son_hamle_uci) · ("suggestion", dict)
      ("move", kim, san) · ("saved", yol) · ("turn_unknown", bool)
    """

    def __init__(self, think=1.0, engine_factory=None):
        self.think = think
        self.engine_factory = engine_factory or (lambda: chess.engine.SimpleEngine.popen_uci(A.ENGINE_PATH))
        self.engine = None
        self.region = None
        self.manual = False
        self.search_fails = 0
        if os.path.exists(A.REGION_PATH):          # daha önce elle seçilmiş konum
            try:
                import json
                self.region = json.load(open(A.REGION_PATH))
                self.manual = True
            except Exception:
                self.region = None
        self.calib = A.load_calib() if os.path.exists(A.CALIB_PATH) else None
        self.white_bottom = True
        self.board = None
        self.turn_known = True
        self.suggested = None
        self.stable, self.stable_count = None, 0
        self.fails = 0
        self.no_king = 0
        self.last_search = 0.0
        self.paused = False
        self.force_flip = False
        self.request_research = False
        self.request_my_turn = False
        self.last_status = None
        self.exclude_rect = None   # (x, y, w, h): kendi penceremiz — tahta aranırken yok sayılır

    # -- olaylar
    def _status(self, ev, text):
        if text != self.last_status:
            ev.append(("status", text))
            self.last_status = text

    @property
    def me(self):
        return chess.WHITE if self.white_bottom else chess.BLACK

    def _emit_position(self, ev, last_uci=None):
        ev.append(("position", self.board.fen(), self.white_bottom, last_uci))

    def set_manual_region(self, region):
        """Kullanıcının fareyle seçtiği bölgeyi kullan ve kaydet."""
        import json
        self.region = A.refine_region(region)
        self.manual = True
        self.no_king = 0
        self.last_status = None
        json.dump(self.region, open(A.REGION_PATH, "w"))
        return self.region

    def save(self, ev=None):
        if self.board is not None and self.board.move_stack:
            path = A.save_game(self.board, self.me)
            if ev is not None and path:
                ev.append(("saved", path))
        self.board = None

    def close(self):
        self.save()
        if self.engine:
            try:
                self.engine.quit()
            except Exception:
                pass

    # -- ana adım
    def step(self):
        ev = []
        if self.paused:
            self._status(ev, "Duraklatıldı")
            return ev

        if self.request_research:
            self.request_research = False
            self.region = None
            self.manual = False
        if self.force_flip:
            self.force_flip = False
            self.white_bottom = not self.white_bottom
            if self.board is not None:
                self.suggested = None
                self._emit_position(ev)

        # 1) tahtayı bul
        if self.region is None:
            if time.time() - self.last_search < 1.5:
                return ev
            self.last_search = time.time()
            self._status(ev, "Ekranda satranç tahtası aranıyor…")
            img, off = grab_screen()
            if self.exclude_rect:
                x, y, w, h = self.exclude_rect
                x, y = x - off[0], y - off[1]
                img[max(0, y):max(0, y + h), max(0, x):max(0, x + w)] = 40
            reg = find_board(img, off)
            if reg is None:
                self.search_fails += 1
                if self.search_fails == 3:        # neden bulamadığını incelemek için küçük bir görüntü sakla
                    small = cv2.resize(img, None, fx=0.5, fy=0.5, interpolation=cv2.INTER_AREA)
                    cv2.imwrite(os.path.join(A.BASE, "tahta_bulunamadi.png"), small)
                if self.search_fails >= 3:
                    self._status(ev, "Tahtayı bulamadım — '✋ Elle seç' ile göster")
                return ev
            self.search_fails = 0
            self.region = A.refine_region(reg)
            ev.append(("region", self.region))
            self.no_king = 0

        sqs = A.squares(A.grab(self.region))
        occ = occupancy(sqs)

        # 2) başlangıç pozisyonu -> yön + kalibrasyon + yeni oyun
        if (occ == START_OCC).all():
            bottom_brighter = piece_brightness(sqs, (6, 7)) > piece_brightness(sqs, (0, 1))
            fresh = self.board is None or self.board.move_stack or not self.turn_known
            if fresh or self.calib is None:
                self.save(ev)
                self.white_bottom = bottom_brighter
                self.calib = A.calibrate(self.region, self.white_bottom)
                A.save_calib(self.calib)
                self.board = chess.Board()
                self.turn_known = True
                self.suggested = None
                self.stable, self.stable_count, self.fails = None, 0, 0
                ev.append(("turn_unknown", False))
                self._emit_position(ev)
                ev.append(("newgame", "Beyaz" if self.white_bottom else "Siyah"))

        if self.calib is None:
            self._status(ev, "Tahta bulundu. Yeni bir oyun başlat (başlangıç pozisyonu bekleniyor)…")
            return ev

        seen = A.read_board(self.region, self.calib, self.white_bottom)
        kings = sum(1 for p in seen.values() if p.piece_type == chess.KING)
        if kings != 2:
            self.no_king += 1
            if self.no_king > 12:              # tahta kaydı / kayboldu
                if self.manual:
                    self._status(ev, "Seçilen yerde tahta okunamıyor — pencere kaydıysa '✋ Elle seç'e bas")
                else:
                    self.region = None
                    ev.append(("region", None))
            return ev
        self.no_king = 0

        # 3) oyun ortasından başlama: sırayı bir hamle görünce anla
        if self.board is None:
            self.board = A.board_from_seen(seen, self.me)
            self.turn_known = False
            self.suggested = None
            self._emit_position(ev)
            ev.append(("turn_unknown", True))

        if self.request_my_turn and not self.turn_known:
            self.request_my_turn = False
            self.board.turn = self.me
            self.turn_known = True
            ev.append(("turn_unknown", False))

        # 4) öneri
        if self.turn_known and self.board.turn == self.me and self.suggested != self.board.fen() \
                and not self.board.is_game_over():
            self._status(ev, "Sıra sende — düşünüyorum…")
            ev.append(("suggestion", self._analyse()))
            self.suggested = self.board.fen()
            self._status(ev, "Sıra sende")
        elif self.turn_known and self.board.turn != self.me and not self.board.is_game_over():
            self._status(ev, "Rakibin hamlesi bekleniyor…")
        elif not self.turn_known:
            self._status(ev, "Sıra belirleniyor — bir hamle bekleniyor (ya da 'Sıra bende'ye bas)")
        if self.board.is_game_over():
            self._status(ev, f"Oyun bitti: {self.board.result()}")

        # 5) değişiklik takibi
        if seen == A.placement(self.board):
            self.stable_count, self.fails = 0, 0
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
                who = "Sen" if self.board.turn == self.me else "Rakip"
                san = self.board.san(mv)
                self.board.push(mv)
                ev.append(("move", who, san))
            self.fails = 0
            self._emit_position(ev, moves[-1].uci())
        else:
            self.fails += 1
            if self.fails >= 20:           # eşleşmiyor: pozisyonu ekrandan yeniden kur
                self.save(ev)
                self.board = A.board_from_seen(seen, self.me)
                self.turn_known = False
                self.suggested = None
                self.fails = 0
                self._emit_position(ev)
                ev.append(("turn_unknown", True))
        return ev

    def _analyse(self):
        if self.engine is None:
            self.engine = self.engine_factory()
        b = self.board
        infos = self.engine.analyse(b, chess.engine.Limit(time=self.think), multipv=3)
        best = infos[0]
        mv = best["pv"][0]
        why = A.explain(b, mv)
        for k, v in A.TR_PIECES.items():
            why = why.replace(k, v)
        return {
            "san": b.san(mv),
            "uci": mv.uci(),
            "piece": A.TR_PIECES[chess.piece_name(b.piece_at(mv.from_square).piece_type)],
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
