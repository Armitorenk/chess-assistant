# ♞ Chess Assistant

A two-part training tool for playing against chess bots:

1. **Chess Assistant (desktop window)**: Finds the board on your screen, tracks both sides' moves, and shows Stockfish's best move with a short explanation when it's your turn. It rates every move you play (Best … Blunder) and tells you what was better. Every game is saved as PGN in `games/`.
2. **Game Review (web)**: Analyses your saved games, Chess.com "Game Review" style. It classifies each move (Brilliant, Great, Best … Blunder) and shows accuracy %, an eval bar and graph, coach comments, "Retry" puzzles and line playback.

> Built for training against bots or on an analysis board. Using it in live games against real people is cheating and will get your account banned.

## Setup

**Requirements:** Python 3.11+, Node.js 22+

```bash
pip install mss opencv-python numpy chess pillow
cd review && npm install
```

**Stockfish:** Download the Windows build from [stockfishchess.org](https://stockfishchess.org/download/) and save the exe as `engine/stockfish.exe`. It isn't in the repo because it is larger than GitHub's 100 MB file limit.

## Usage

| File | What it does |
|---|---|
| `start.bat` | Opens the assistant window. It finds the board by itself; if it can't, use **✋ Pick board**. Start a new game and it works out your colour and learns the pieces. |
| `review.bat` | Opens Game Review in your browser (http://localhost:5173). |

**Assistant options:**

- **Show best move**: untick to hide the suggestion and find the move yourself. Your move is still rated afterwards.
- **Auto-play (bots only)**: plays the best move with the mouse. Off at every start. It only clicks if the window title says it is a computer, bot or analysis page.

**Review shortcuts:** `←` `→` step through moves, `N` next key moment, `Space` autoplay, `F` flip board, `Esc` leave a mode.

## Layout

```
Chess Assistant.pyw    tkinter window
tracker.py             board detection, calibration, move tracking (testable core)
autoplay.py            makes moves with the mouse, on bot pages only
vision.py              piece recognition, move matching, engine output, PGN saving
review/                Vite + React + TypeScript + Tailwind + framer-motion
  src/lib/engine.ts    Stockfish 19 WASM in a Web Worker
  src/lib/classify.ts  move-classification thresholds
  src/lib/winprob.ts   Win% and accuracy (Lichess formula)
  src/lib/coach.ts     coach comments
games/                 saved games (your own games are git-ignored)
```

## Licences

- Stockfish and stockfish.js: GPLv3
- Piece images: lichess "cburnett" set, CC BY-SA 3.0
- Opening data: [lichess-org/chess-openings](https://github.com/lichess-org/chess-openings), CC0

---

Made with AI assistance.
