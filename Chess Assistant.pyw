import math
import os
import sys
import queue
import threading
import time
import traceback
import subprocess
import tkinter as tk
from tkinter import filedialog, messagebox

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
os.chdir(BASE)

import chess
import chess.engine
import tracker as core
import vision as A

LOG = os.path.join(BASE, "assistant.log")

BG = "#262421"
PANEL = "#312E2B"
FG = "#E5E5E5"
MUTED = "#9A9A9A"
GREEN = "#81B64C"
LIGHT = "#EBECD0"
DARK = "#779556"
GLYPH = {"K": "♔", "Q": "♕", "R": "♖", "B": "♗", "N": "♘", "P": "♙",
         "k": "♚", "q": "♛", "r": "♜", "b": "♝", "n": "♞", "p": "♟"}
QUALITY = {
    "Great": ("!", "#749BBF"), "Best": ("★", "#81B64C"), "Excellent": ("✓", "#81B64C"),
    "Good": ("✓", "#95B776"), "Forced": ("→", "#96AF8B"), "Inaccuracy": ("?!", "#F7C631"),
    "Mistake": ("?", "#FFA459"), "Blunder": ("??", "#FA412D")}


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
        self.quality = None
        self.moves = []

        root.title("Chess Assistant")
        root.configure(bg=BG)
        root.attributes("-topmost", True)
        root.resizable(False, False)
        root.protocol("WM_DELETE_WINDOW", self.on_close)

        self.status = tk.Label(root, text="Starting…", bg=BG, fg=MUTED, font=("Segoe UI", 9), anchor="w",
                               justify="left", wraplength=self.CELL * 8 + 240)
        self.status.pack(fill="x", padx=10, pady=(8, 4))

        mid = tk.Frame(root, bg=BG)
        mid.pack(padx=10)
        self.canvas = tk.Canvas(mid, width=self.CELL * 8, height=self.CELL * 8, bg=BG, highlightthickness=0)
        self.canvas.pack(side="left")

        right = tk.Frame(mid, bg=PANEL, width=230, height=self.CELL * 8)
        right.pack(side="left", padx=(10, 0))
        right.pack_propagate(False)
        tk.Label(right, text="BEST MOVE", bg=PANEL, fg=MUTED, font=("Segoe UI", 8, "bold")).pack(anchor="w", padx=10, pady=(10, 0))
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

        self.q_title = tk.Label(root, text="Your moves will be rated here", bg=PANEL, fg=MUTED,
                                font=("Segoe UI", 13, "bold"), anchor="w", padx=10)
        self.q_title.pack(fill="x", padx=10, pady=(8, 0))
        self.q_sub = tk.Label(root, text="", bg=PANEL, fg=FG, font=("Segoe UI", 9), anchor="w", padx=10)
        self.q_sub.pack(fill="x", padx=10)

        self.log = tk.Label(root, text="", bg=BG, fg=FG, font=("Consolas", 9), anchor="w", justify="left")
        self.log.pack(fill="x", padx=10, pady=(6, 0))

        btns = tk.Frame(root, bg=BG)
        btns.pack(fill="x", padx=10, pady=8)
        self.b_pause = self._btn(btns, "⏸ Pause", self.toggle_pause)
        self._btn(btns, "✋ Pick board", self.manual_select)
        self._btn(btns, "⟳ Auto-find", self.research)
        self._btn(btns, "⇅ Flip", self.flip)
        self._btn(btns, "📊 My Games", self.open_review)
        self.b_myturn = tk.Button(btns, text="My turn", command=self.my_turn, bg=GREEN, fg="white",
                                  relief="flat", font=("Segoe UI", 9, "bold"), padx=8)

        self.b_engine = tk.Button(btns, text="Choose Stockfish", command=self.choose_engine, bg="#FA412D",
                                  fg="white", relief="flat", font=("Segoe UI", 9, "bold"), padx=8)

        tog = tk.Frame(root, bg=BG)
        tog.pack(fill="x", padx=10, pady=(0, 4))
        self.show_best = tk.BooleanVar(value=True)
        self.auto = tk.BooleanVar(value=False)
        self._check(tog, "Show best move", self.show_best, self.refresh_suggestion)
        self._check(tog, "Auto-play (bots only)", self.auto,
                    lambda: self.tracker.set_autoplay(self.auto.get()))

        opt = tk.Frame(root, bg=BG)
        opt.pack(fill="x", padx=10, pady=(0, 8))
        tk.Label(opt, text="Think time (s):", bg=BG, fg=MUTED, font=("Segoe UI", 8)).pack(side="left")
        self.think = tk.Scale(opt, from_=0.3, to=5.0, resolution=0.1, orient="horizontal", length=140,
                              bg=BG, fg=FG, troughcolor=PANEL, highlightthickness=0, bd=0,
                              command=lambda v: setattr(self.tracker, "think", float(v)))
        self.think.set(1.0)
        self.think.pack(side="left", padx=6)
        self.pin = tk.BooleanVar(value=True)
        tk.Checkbutton(opt, text="Always on top", variable=self.pin, bg=BG, fg=MUTED, selectcolor=PANEL,
                       activebackground=BG, font=("Segoe UI", 8),
                       command=lambda: root.attributes("-topmost", self.pin.get())).pack(side="right")

        self.draw_board()
        if not os.path.exists(A.ENGINE_PATH):
            self.b_engine.pack(side="left", padx=(0, 6))
        self.thread = threading.Thread(target=self.worker, daemon=True)
        self.thread.start()
        self.root.after(100, self.poll)

    def _btn(self, parent, text, cmd):
        b = tk.Button(parent, text=text, command=cmd, bg=PANEL, fg=FG, activebackground="#45413C",
                      activeforeground=FG, relief="flat", font=("Segoe UI", 9), padx=8)
        b.pack(side="left", padx=(0, 6))
        return b

    def _check(self, parent, text, var, cmd):
        tk.Checkbutton(parent, text=text, variable=var, command=cmd, bg=BG, fg=FG, selectcolor=PANEL,
                       activebackground=BG, activeforeground=FG,
                       font=("Segoe UI", 9, "bold")).pack(side="left", padx=(0, 12))

    def worker(self):
        while self.running:
            try:
                for e in self.tracker.step():
                    self.q.put(e)
            except Exception as ex:
                log(traceback.format_exc())
                self.tracker.last_status = None
                self.q.put(("status", f"Error: {ex} (details: assistant.log)"))
                time.sleep(1.5)
            time.sleep(0.2)

    def poll(self):
        r = self.root
        self.tracker.exclude_rect = (r.winfo_rootx() - 10, r.winfo_rooty() - 40, r.winfo_width() + 20, r.winfo_height() + 50)
        try:
            while True:
                event = self.q.get_nowait()
                try:
                    self.handle(event)
                except Exception:
                    log(traceback.format_exc())
        except queue.Empty:
            pass
        if self.running:
            self.root.after(100, self.poll)

    def handle(self, e):
        kind = e[0]
        if kind == "status":
            self.status.config(text=e[1], fg=GREEN if e[1].startswith("Your turn") else MUTED)
        elif kind == "position":
            _, self.fen, self.white_bottom, self.last_uci = e
            if self.sugg and self.sugg.get("fen") != self.fen:
                self.clear_suggestion()
            self.draw_board()
        elif kind == "suggestion":
            self.sugg = dict(e[1])
            if self.sugg["fen"] == self.fen:
                self.refresh_suggestion()
            else:
                self.clear_suggestion()
        elif kind == "quality":
            self.quality = q = e[1]
            sym, color = QUALITY[q["rating"]]
            self.q_title.config(text=f"{sym}  {q['san']} — {q['rating']}", fg=color)
            if q["is_best"]:
                self.q_sub.config(text="That was the best move.")
            else:
                self.q_sub.config(text=f"Best was {q['best_san']} ({q['best_from']} → {q['best_to']})"
                                       f"  ·  win chance −{q['loss']:.0f}%")
        elif kind == "move":
            self.moves.append(f"{e[1]}: {e[2]}")
            self.log.config(text="   ".join(self.moves[-4:]))
        elif kind == "newgame":
            self.moves = []
            self.quality = None
            self.q_title.config(text="Your moves will be rated here", fg=MUTED)
            self.q_sub.config(text="")
            self.clear_suggestion()
            self.draw_board()
            self.log.config(text=f"New game — you are {e[1]}.")
        elif kind == "saved":
            self.log.config(text="Game saved → review it in My Games.")
        elif kind == "notice":
            self.log.config(text=e[1])
        elif kind == "turn_unknown":
            if e[1]:
                self.b_myturn.pack(side="left", padx=(0, 6))
            else:
                self.b_myturn.pack_forget()
        elif kind == "region" and e[1] is None:
            self.clear_suggestion()

    def refresh_suggestion(self):
        s = self.sugg
        if s:
            show = self.show_best.get()
            self.best.config(text=s["san"] if show else "Hidden")
            self.best_sub.config(text=f"{s['piece']}  {s['from']} → {s['to']}" if show else "Find it yourself!")
            self.eval.config(text=s["eval"])
            self.note.config(text=s["note"] if show else "")
            self.line.config(text="Line: " + s["line"] if show else "")
            self.alts.config(text="\n".join(f"Alternative: {a}  {v}" for a, v in s["alts"]) if show else "")
            self.draw_bar(s["white_cp"])
        self.draw_board()

    def clear_suggestion(self):
        self.sugg = None
        self.best.config(text="—")
        for w in (self.best_sub, self.eval, self.note, self.line, self.alts):
            w.config(text="")
        self.bar.delete("all")

    def draw_bar(self, white_cp):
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
            c.create_text(4 * C, 4 * C, text="Looking for board…", fill="#333", font=("Segoe UI", 11, "bold"))
        if board and self.quality:
            self.draw_quality(board)
        if self.show_best.get() and self.sugg and self.sugg.get("fen") == self.fen:
            m = chess.Move.from_uci(self.sugg["uci"])
            x1, y1 = self.sq_xy(m.from_square)
            x2, y2 = self.sq_xy(m.to_square)
            c.create_line(x1 + C / 2, y1 + C / 2, x2 + C / 2, y2 + C / 2, fill="#2E9E4F", width=5,
                          arrow="last", arrowshape=(12, 14, 6), capstyle="round")

    def draw_quality(self, board):
        m = chess.Move.from_uci(self.quality["uci"])
        piece = board.piece_at(m.to_square)
        if not piece or piece.color != (chess.WHITE if self.white_bottom else chess.BLACK):
            return
        c, C = self.canvas, self.CELL
        sym, color = QUALITY[self.quality["rating"]]
        for sq in (m.from_square, m.to_square):
            x, y = self.sq_xy(sq)
            c.create_rectangle(x + 1, y + 1, x + C - 1, y + C - 1, outline=color, width=3)
        c.create_oval(x + C - 15, y, x + C, y + 15, fill=color, outline="white")
        c.create_text(x + C - 7, y + 7, text=sym, fill="white", font=("Segoe UI", 7, "bold"))

    def toggle_pause(self):
        self.tracker.paused = not self.tracker.paused
        self.b_pause.config(text="▶ Resume" if self.tracker.paused else "⏸ Pause")

    def research(self):
        self.tracker.request_research = True
        self.fen = None
        self.clear_suggestion()
        self.draw_board()

    def choose_engine(self):
        path = filedialog.askopenfilename(parent=self.root, title="Choose the Stockfish engine",
                                          filetypes=[("Program", "*.exe"), ("All files", "*.*")])
        if not path:
            return
        try:
            engine = chess.engine.SimpleEngine.popen_uci(path, creationflags=subprocess.CREATE_NO_WINDOW)
            engine.quit()
            A.set_engine_path(path)
        except Exception as ex:
            log(traceback.format_exc())
            messagebox.showerror("Chess Assistant", f"This file could not be used as a chess engine.\n{ex}",
                                 parent=self.root)
            return
        self.b_engine.pack_forget()

    def manual_select(self):
        self.was_paused = self.tracker.paused
        self.tracker.paused = True
        self.root.withdraw()
        self.root.after(250, self._try_open_selector)

    def _try_open_selector(self):
        try:
            self._open_selector()
        except Exception:
            log(traceback.format_exc())
            self.root.deiconify()
            self.tracker.paused = self.was_paused
            self.log.config(text="Couldn't open the board picker (details: assistant.log)")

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
        cv.create_text(w // 2, 40, text="Drag from one CORNER of the board to the opposite corner  ·  Esc = cancel",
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
                try:
                    reg = self.tracker.set_manual_region([box[0] + off[0], box[1] + off[1], box[2], box[2]], img, off)
                except Exception:
                    log(traceback.format_exc())
                    self.log.config(text="Couldn't use that area (details: assistant.log)")
                    return
                self.log.config(text=f"Board picked ({reg[2]}x{reg[2]} px). Start a new game and I'll learn the pieces.")

        def close(e=None):
            top.destroy()
            self.root.deiconify()
            self.tracker.paused = self.was_paused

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
        bat = os.path.join(BASE, "review.bat")
        subprocess.Popen(["cmd", "/c", "start", "", bat], cwd=BASE, creationflags=subprocess.CREATE_NO_WINDOW)

    def on_close(self):
        self.running = False
        self.thread.join(timeout=6)
        try:
            self.tracker.close()
        except Exception:
            log(traceback.format_exc())
        self.root.destroy()


if __name__ == "__main__":
    import ctypes
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except (AttributeError, OSError):
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except (AttributeError, OSError):
            pass
    root = tk.Tk()
    App(root)
    root.mainloop()
