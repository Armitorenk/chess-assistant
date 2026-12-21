"""
Satranç Antrenman Asistanı — pencereli, tam otomatik sürüm (bota karşı antrenman için).
Çift tıkla açılır; komut penceresi yok, soru yok:
  • tahtayı ekranda kendisi bulur,
  • başlangıç pozisyonunda rengini anlar ve taşları tanımayı öğrenir,
  • iki tarafın hamlelerini de kendisi takip eder,
  • sıra sende olunca en iyi hamleyi gösterir,
  • oyunları oyunlar/ klasörüne kaydeder (Oyunlarım ile incelenir).
"""
import os
import sys
import queue
import threading
import time
import traceback
import subprocess
import tkinter as tk

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
os.chdir(BASE)

import chess  # noqa: E402
import otomatik_core as core  # noqa: E402
import asistan as A  # noqa: E402

LOG = os.path.join(BASE, "asistan.log")

BG = "#262421"
PANEL = "#312E2B"
FG = "#E5E5E5"
MUTED = "#9A9A9A"
GREEN = "#81B64C"
LIGHT = "#EBECD0"
DARK = "#779556"
GLYPH = {"K": "♔", "Q": "♕", "R": "♖", "B": "♗", "N": "♘", "P": "♙",
         "k": "♚", "q": "♛", "r": "♜", "b": "♝", "n": "♞", "p": "♟"}


def log(msg):
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(time.strftime("%H:%M:%S ") + msg + "\n")


class App:
    CELL = 30

    def __init__(self, root):
        self.root = root
        self.q = queue.Queue()
        self.tracker = core.Tracker(think=1.0)
        self.running = True
        self.fen = None
        self.white_bottom = True
        self.last_uci = None
        self.sugg = None
        self.moves = []

        root.title("Satranç Asistanı")
        root.configure(bg=BG)
        root.attributes("-topmost", True)
        root.resizable(False, False)
        root.protocol("WM_DELETE_WINDOW", self.on_close)

        self.status = tk.Label(root, text="Başlatılıyor…", bg=BG, fg=MUTED, font=("Segoe UI", 9), anchor="w")
        self.status.pack(fill="x", padx=10, pady=(8, 4))

        mid = tk.Frame(root, bg=BG)
        mid.pack(padx=10)
        self.canvas = tk.Canvas(mid, width=self.CELL * 8, height=self.CELL * 8, bg=BG, highlightthickness=0)
        self.canvas.pack(side="left")

        right = tk.Frame(mid, bg=PANEL, width=230, height=self.CELL * 8)
        right.pack(side="left", padx=(10, 0))
        right.pack_propagate(False)
        tk.Label(right, text="EN İYİ HAMLE", bg=PANEL, fg=MUTED, font=("Segoe UI", 8, "bold")).pack(anchor="w", padx=10, pady=(10, 0))
        self.best = tk.Label(right, text="—", bg=PANEL, fg=GREEN, font=("Segoe UI", 30, "bold"))
        self.best.pack(anchor="w", padx=10)
        self.best_sub = tk.Label(right, text="", bg=PANEL, fg=FG, font=("Segoe UI", 10))
        self.best_sub.pack(anchor="w", padx=10)
        self.bar = tk.Canvas(right, width=208, height=12, bg="#403D39", highlightthickness=0)
        self.bar.pack(anchor="w", padx=10, pady=(8, 2))
        self.eval = tk.Label(right, text="", bg=PANEL, fg=FG, font=("Segoe UI", 9, "bold"))
        self.eval.pack(anchor="w", padx=10)
        self.note = tk.Label(right, text="", bg=PANEL, fg="#F7C631", font=("Segoe UI", 9), wraplength=210, justify="left")
        self.note.pack(anchor="w", padx=10)
        self.line = tk.Label(right, text="", bg=PANEL, fg=MUTED, font=("Segoe UI", 8), wraplength=210, justify="left")
        self.line.pack(anchor="w", padx=10, pady=(4, 0))
        self.alts = tk.Label(right, text="", bg=PANEL, fg=MUTED, font=("Segoe UI", 8), justify="left")
        self.alts.pack(anchor="w", padx=10, pady=(2, 0))

        self.log = tk.Label(root, text="", bg=BG, fg=FG, font=("Consolas", 9), anchor="w", justify="left")
        self.log.pack(fill="x", padx=10, pady=(6, 0))

        btns = tk.Frame(root, bg=BG)
        btns.pack(fill="x", padx=10, pady=8)
        self.b_pause = self._btn(btns, "⏸ Duraklat", self.toggle_pause)
        self._btn(btns, "✋ Elle seç", self.manual_select)
        self._btn(btns, "⟳ Otomatik bul", self.research)
        self._btn(btns, "⇅ Çevir", self.flip)
        self._btn(btns, "📊 Oyunlarım", self.open_review)
        self.b_myturn = tk.Button(btns, text="Sıra bende", command=self.my_turn, bg=GREEN, fg="white",
                                  relief="flat", font=("Segoe UI", 9, "bold"), padx=8)

        opt = tk.Frame(root, bg=BG)
        opt.pack(fill="x", padx=10, pady=(0, 8))
        tk.Label(opt, text="Düşünme süresi (sn):", bg=BG, fg=MUTED, font=("Segoe UI", 8)).pack(side="left")
        self.think = tk.Scale(opt, from_=0.3, to=5.0, resolution=0.1, orient="horizontal", length=140,
                              bg=BG, fg=FG, troughcolor=PANEL, highlightthickness=0, bd=0,
                              command=lambda v: setattr(self.tracker, "think", float(v)))
        self.think.set(1.0)
        self.think.pack(side="left", padx=6)
        self.pin = tk.BooleanVar(value=True)
        tk.Checkbutton(opt, text="Üstte tut", variable=self.pin, bg=BG, fg=MUTED, selectcolor=PANEL,
                       activebackground=BG, font=("Segoe UI", 8),
                       command=lambda: root.attributes("-topmost", self.pin.get())).pack(side="right")

        self.draw_board()
        if not os.path.exists(A.ENGINE_PATH):
            self.status.config(text="Stockfish bulunamadı: engine/stockfish.exe", fg="#FF7769")
        self.thread = threading.Thread(target=self.worker, daemon=True)
        self.thread.start()
        self.root.after(100, self.poll)

    def _btn(self, parent, text, cmd):
        b = tk.Button(parent, text=text, command=cmd, bg=PANEL, fg=FG, activebackground="#45413C",
                      activeforeground=FG, relief="flat", font=("Segoe UI", 9), padx=8)
        b.pack(side="left", padx=(0, 6))
        return b

    # ------------------------------------------------ arka plan döngüsü
    def worker(self):
        while self.running:
            try:
                for e in self.tracker.step():
                    self.q.put(e)
            except Exception as ex:
                log(traceback.format_exc())
                self.q.put(("status", f"Hata: {ex} (ayrıntı: asistan.log)"))
                time.sleep(1.5)
            time.sleep(0.2)

    def poll(self):
        r = self.root
        self.tracker.exclude_rect = (r.winfo_rootx() - 10, r.winfo_rooty() - 40, r.winfo_width() + 20, r.winfo_height() + 50)
        try:
            while True:
                self.handle(self.q.get_nowait())
        except queue.Empty:
            pass
        if self.running:
            self.root.after(100, self.poll)

    def handle(self, e):
        kind = e[0]
        if kind == "status":
            self.status.config(text=e[1], fg=GREEN if e[1].startswith("Sıra sende") else MUTED)
        elif kind == "position":
            _, self.fen, self.white_bottom, self.last_uci = e
            if self.sugg and self.sugg.get("fen") != self.fen:
                self.clear_suggestion()
            self.draw_board()
        elif kind == "suggestion":
            self.sugg = dict(e[1], fen=self.fen)
            s = self.sugg
            self.best.config(text=s["san"])
            self.best_sub.config(text=f"{s['piece']}  {s['from']} → {s['to']}")
            self.eval.config(text=s["eval"])
            self.note.config(text=s["note"])
            self.line.config(text="Devam: " + s["line"])
            self.alts.config(text="\n".join(f"Alternatif: {a}  {v}" for a, v in s["alts"]))
            self.draw_bar(s["white_cp"])
            self.draw_board()
        elif kind == "move":
            self.moves.append(f"{e[1]}: {e[2]}")
            self.log.config(text="   ".join(self.moves[-4:]))
        elif kind == "newgame":
            self.moves = []
            self.clear_suggestion()
            self.log.config(text=f"Yeni oyun — sen {e[1]}sin.")
        elif kind == "saved":
            self.log.config(text=f"Oyun kaydedildi → Oyunlarım'dan inceleyebilirsin.")
        elif kind == "turn_unknown":
            if e[1]:
                self.b_myturn.pack(side="left", padx=(0, 6))
            else:
                self.b_myturn.pack_forget()
        elif kind == "region" and e[1] is None:
            self.clear_suggestion()

    def clear_suggestion(self):
        self.sugg = None
        self.best.config(text="—")
        for w in (self.best_sub, self.eval, self.note, self.line, self.alts):
            w.config(text="")
        self.bar.delete("all")

    # ------------------------------------------------ çizim
    def draw_bar(self, white_cp):
        import math
        w = 50 + 50 * (2 / (1 + math.exp(-0.00368208 * max(-1000, min(1000, white_cp)))) - 1)
        me_white = self.white_bottom
        frac = (w if me_white else 100 - w) / 100
        self.bar.delete("all")
        self.bar.create_rectangle(0, 0, 208 * frac, 12, fill="#F0F0F0" if me_white else "#1E1E1E", width=0)
        self.bar.create_rectangle(208 * frac, 0, 208, 12, fill="#1E1E1E" if me_white else "#F0F0F0", width=0)
        self.bar.create_line(104, 0, 104, 12, fill="#CA3431")

    def sq_xy(self, sq):
        f, r = chess.square_file(sq), chess.square_rank(sq)
        x, y = (f, 7 - r) if self.white_bottom else (7 - f, r)
        return x * self.CELL, y * self.CELL

    def draw_board(self):
        c, C = self.canvas, self.CELL
        c.delete("all")
        board = chess.Board(self.fen) if self.fen else None
        hl = set()
        if self.last_uci:
            m = chess.Move.from_uci(self.last_uci)
            hl = {m.from_square, m.to_square}
        for sq in chess.SQUARES:
            x, y = self.sq_xy(sq)
            light = (chess.square_file(sq) + chess.square_rank(sq)) % 2 == 1
            color = LIGHT if light else DARK
            if sq in hl:
                color = "#F5F682" if light else "#B9CA43"
            c.create_rectangle(x, y, x + C, y + C, fill=color, width=0)
            if board and board.piece_at(sq):
                c.create_text(x + C / 2, y + C / 2 + 1, text=GLYPH[board.piece_at(sq).symbol()],
                              font=("Segoe UI Symbol", int(C * 0.62)), fill="#111")
        if not board:
            c.create_text(4 * C, 4 * C, text="Tahta aranıyor…", fill="#333", font=("Segoe UI", 11, "bold"))
        if self.sugg and self.sugg.get("fen") == self.fen:
            m = chess.Move.from_uci(self.sugg["uci"])
            x1, y1 = self.sq_xy(m.from_square)
            x2, y2 = self.sq_xy(m.to_square)
            c.create_line(x1 + C / 2, y1 + C / 2, x2 + C / 2, y2 + C / 2, fill="#2E9E4F", width=5,
                          arrow="last", arrowshape=(12, 14, 6), capstyle="round")

    # ------------------------------------------------ düğmeler
    def toggle_pause(self):
        self.tracker.paused = not self.tracker.paused
        self.b_pause.config(text="▶ Devam" if self.tracker.paused else "⏸ Duraklat")

    def research(self):
        self.tracker.request_research = True
        self.fen = None
        self.clear_suggestion()
        self.draw_board()

    def manual_select(self):
        """Ekranı dondurur; kullanıcı fareyle tahtanın etrafına kare çizer."""
        self.tracker.paused = True
        self.root.withdraw()
        self.root.after(250, self._open_selector)

    def _open_selector(self):
        from PIL import Image, ImageTk, ImageEnhance
        import cv2
        img, off = core.grab_screen()
        h, w = img.shape[:2]
        pil = Image.fromarray(cv2.cvtColor(img, cv2.COLOR_BGR2RGB))
        dim = ImageEnhance.Brightness(pil).enhance(0.55)
        top = tk.Toplevel(self.root)
        top.overrideredirect(True)
        top.geometry(f"{w}x{h}+{off[0]}+{off[1]}")
        top.attributes("-topmost", True)
        cv = tk.Canvas(top, width=w, height=h, highlightthickness=0, cursor="crosshair")
        cv.pack()
        top._img = ImageTk.PhotoImage(dim)
        top._bright = pil
        cv.create_image(0, 0, image=top._img, anchor="nw")
        cv.create_text(w // 2, 40, text="Fareyle tahtanın KÖŞESİNDEN karşı köşesine sürükle  ·  Esc = iptal",
                       fill="white", font=("Segoe UI", 18, "bold"))
        st = {"x": 0, "y": 0, "rect": None, "crop": None}

        def press(e):
            st["x"], st["y"] = e.x, e.y

        def drag(e):
            side = max(abs(e.x - st["x"]), abs(e.y - st["y"]))
            x1 = st["x"] + (side if e.x >= st["x"] else -side)
            y1 = st["y"] + (side if e.y >= st["y"] else -side)
            x0, y0, x1, y1 = min(st["x"], x1), min(st["y"], y1), max(st["x"], x1), max(st["y"], y1)
            if st["rect"]:
                cv.delete(st["rect"])
            if st["crop"]:
                cv.delete(st["crop"])
            if side > 4:
                top._crop = ImageTk.PhotoImage(pil.crop((x0, y0, x1, y1)))
                st["crop"] = cv.create_image(x0, y0, image=top._crop, anchor="nw")
            st["rect"] = cv.create_rectangle(x0, y0, x1, y1, outline="#81B64C", width=3)
            st["box"] = (x0, y0, x1 - x0)

        def release(e):
            box = st.get("box")
            close()
            if box and box[2] >= 80:
                reg = self.tracker.set_manual_region([box[0] + off[0], box[1] + off[1], box[2], box[2]])
                self.log.config(text=f"Tahta seçildi ({reg[2]}x{reg[2]} px). Yeni oyun başlatırsan taşları öğrenirim.")

        def close(e=None):
            top.destroy()
            self.root.deiconify()
            self.tracker.paused = False

        cv.bind("<ButtonPress-1>", press)
        cv.bind("<B1-Motion>", drag)
        cv.bind("<ButtonRelease-1>", release)
        top.bind("<Escape>", close)
        top.focus_force()

    def flip(self):
        self.tracker.force_flip = True

    def my_turn(self):
        self.tracker.request_my_turn = True

    def open_review(self):
        bat = os.path.join(BASE, "analiz.bat")
        subprocess.Popen(["cmd", "/c", "start", "", bat], cwd=BASE, creationflags=subprocess.CREATE_NO_WINDOW)

    def on_close(self):
        self.running = False
        self.thread.join(timeout=6)      # motor düşünüyorsa bitmesini bekle
        try:
            self.tracker.close()
        except Exception:
            log(traceback.format_exc())
        self.root.destroy()


if __name__ == "__main__":
    try:
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(2)   # ekran koordinatları gerçek piksel olsun
    except Exception:
        pass
    root = tk.Tk()
    App(root)
    root.mainloop()
