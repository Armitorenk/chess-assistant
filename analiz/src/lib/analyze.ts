import { Chess, type Color } from 'chess.js'
import type { AnalyzedMove, EngineLine, GameAnalysis, MoveClass, PlayerSummary } from './types'
import { CLASS_META } from './types'
import { Engine } from './engine'
import { classifyMove } from './classify'
import { coachComment } from './coach'
import { estimateElo, gameAccuracy, moveAccuracy, whiteWin, winFor } from './winprob'
import { loadBook, lookupBook } from './book'

export interface ParsedGame {
  headers: Record<string, string>
  startFen: string
  moves: { san: string; uci: string; color: Color; fenBefore: string; fenAfter: string }[]
}

export function parsePgn(pgn: string): ParsedGame {
  const c = new Chess()
  c.loadPgn(pgn)
  const headers = c.getHeaders() as Record<string, string>
  const history = c.history({ verbose: true })
  const startFen = history[0]?.before ?? c.fen()
  return {
    headers,
    startFen,
    moves: history.map((m) => ({
      san: m.san,
      uci: m.from + m.to + (m.promotion ?? ''),
      color: m.color,
      fenBefore: m.before,
      fenAfter: m.after,
    })),
  }
}

/** Basit, kararlı bir kimlik: hamle dizisinin hash'i. */
export function gameId(pgn: string): string {
  const p = parsePgn(pgn)
  const s = p.startFen + '|' + p.moves.map((m) => m.uci).join(' ')
  let h = 5381
  for (let i = 0; i < s.length; i++) h = ((h << 5) + h + s.charCodeAt(i)) | 0
  return 'g' + (h >>> 0).toString(36) + p.moves.length
}

function uciLineToSan(fen: string, pv: string[], max = 6): string[] {
  const c = new Chess(fen)
  const out: string[] = []
  for (const u of pv.slice(0, max)) {
    try {
      out.push(c.move({ from: u.slice(0, 2), to: u.slice(2, 4), promotion: u[4] ?? 'q' }).san)
    } catch {
      break
    }
  }
  return out
}

function terminalLine(fen: string): EngineLine | null {
  const c = new Chess(fen)
  if (c.isCheckmate()) return { cp: null, mate: null, pv: [], depth: 0, terminal: c.turn() === 'w' ? 'b' : 'w' }
  if (c.isDraw() || c.isStalemate()) return { cp: 0, mate: null, pv: [], depth: 0, terminal: 'draw' }
  return null
}

export async function analyzeGame(
  pgn: string,
  depth: number,
  onProgress: (done: number, total: number) => void,
  signal?: AbortSignal,
): Promise<GameAnalysis> {
  const g = parsePgn(pgn)
  await loadBook()
  const fens = [g.startFen, ...g.moves.map((m) => m.fenAfter)]
  const engine = new Engine()
  const lines: EngineLine[][] = []
  try {
    for (let i = 0; i < fens.length; i++) {
      if (signal?.aborted) throw new DOMException('İptal edildi', 'AbortError')
      const t = terminalLine(fens[i])
      const res = t ? [t] : await engine.analyse(fens[i], depth, 2)
      lines.push(res.length ? res : [{ cp: 0, mate: null, pv: [], depth: 0 }])
      onProgress(i + 1, fens.length)
    }
  } finally {
    engine.terminate()
  }

  const evals = lines.map((l) => l[0])
  const moves: AnalyzedMove[] = []
  let opening: string | undefined
  let stillBook = true

  for (let k = 0; k < g.moves.length; k++) {
    const m = g.moves[k]
    const before = lines[k]
    const after = evals[k + 1]
    const bookName = stillBook ? lookupBook(m.fenAfter) : undefined
    const inBook = bookName !== undefined
    if (!inBook) stillBook = false
    if (bookName) opening = bookName

    const opportunity =
      k >= 1 ? winFor(evals[k], m.color) - winFor(evals[k - 1], m.color) : 0

    const res = classifyMove({
      fenBefore: m.fenBefore,
      fenAfter: m.fenAfter,
      uci: m.uci,
      color: m.color,
      before,
      after,
      inBook,
      opportunity,
    })
    const bestUci = before[0].pv[0] ?? m.uci
    const bestSan = uciLineToSan(m.fenBefore, [bestUci], 1)[0] ?? m.san
    const move: AnalyzedMove = {
      ply: k + 1,
      san: m.san,
      uci: m.uci,
      color: m.color,
      fenBefore: m.fenBefore,
      fenAfter: m.fenAfter,
      evalBefore: before[0],
      evalAfter: after,
      winBefore: res.winBefore,
      winAfter: res.winAfter,
      winLoss: res.winLoss,
      accuracy: moveAccuracy(res.winBefore, res.winAfter),
      bestUci,
      bestSan,
      bestPvSan: uciLineToSan(m.fenBefore, before[0].pv, 6),
      playedPvSan: uciLineToSan(m.fenAfter, after.pv, 5),
      bestPv: before[0].pv.slice(0, 8),
      playedPv: [m.uci, ...after.pv.slice(0, 6)],
      acceptable: before
        .filter((l) => l.pv[0] && winFor(l, m.color) >= res.winBefore - 2)
        .map((l) => l.pv[0]),
      classification: res.classification,
      opening: inBook ? opening : undefined,
      comment: '',
    }
    move.comment = coachComment({
      classification: res.classification,
      color: m.color,
      san: m.san,
      fenBefore: m.fenBefore,
      fenAfter: m.fenAfter,
      bestSan,
      bestUci,
      before: before[0],
      after,
      sacrifice: res.sacrifice,
      opening,
      ply: k + 1,
    })
    moves.push(move)
  }

  const whiteWins = evals.map(whiteWin)
  const accs = moves.map((m) => m.accuracy)
  const first = g.moves[0]?.color ?? 'w'
  const summary = (color: Color): PlayerSummary => {
    const counts = Object.fromEntries(Object.keys(CLASS_META).map((k) => [k, 0])) as Record<MoveClass, number>
    moves.filter((m) => m.color === color).forEach((m) => counts[m.classification]++)
    const acc = gameAccuracy(whiteWins, accs, color, first)
    const n = moves.filter((m) => m.color === color).length
    return {
      name: g.headers[color === 'w' ? 'White' : 'Black'] || (color === 'w' ? 'Beyaz' : 'Siyah'),
      accuracy: Math.round(acc * 10) / 10,
      estElo: estimateElo(acc, n),
      counts,
    }
  }

  return {
    id: gameId(pgn),
    headers: g.headers,
    startFen: g.startFen,
    moves,
    evals,
    white: summary('w'),
    black: summary('b'),
    depth,
    createdAt: Date.now(),
  }
}
