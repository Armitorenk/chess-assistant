import { Chess, type Square, type PieceSymbol, type Color } from 'chess.js'
import type { EngineLine, MoveClass } from './types'
import { winFor } from './winprob'

export const PIECE_VALUE: Record<PieceSymbol, number> = { p: 1, n: 3, b: 3, r: 5, q: 9, k: 0 }

/**
 * THRESHOLDS (mover's Win% loss = winBefore - winAfter):
 *   Best        : played move = engine's top move
 *   Excellent   : loss <  2
 *   Good        : loss <  5
 *   Inaccuracy  : loss < 10
 *   Mistake     : loss < 20
 *   Blunder     : loss >= 20
 * Special rules below (Brilliant, Great, Miss, Book, Forced).
 */
export const T = {
  excellent: 2,
  good: 5,
  inaccuracy: 10,
  mistake: 20,
  greatGap: 10, // Win% gap between the 1st and 2nd best move ("only move")
  greatSecondCap: 85, // not "Great" if the 2nd move also wins comfortably
  brilliantMaxLoss: 2,
  brilliantMinWinAfter: 50, // must not be losing after the sacrifice
  brilliantMaxWinBefore: 97, // a sacrifice when already crushing is not brilliant
  missMinWinAfter: 35, // if the move leaves you losing it is a "Blunder", not a "Miss"
  missOpportunity: 10, // the opponent's previous move must have handed over at least this much
  missedMateMinWinAfter: 20, // wider tolerance when a forced mate was missed
} as const

export interface ClassifyInput {
  fenBefore: string
  fenAfter: string
  uci: string
  color: Color
  /** Lines of the position before the move (White's view), [0] = best. */
  before: EngineLine[]
  /** Best line of the position after the move. */
  after: EngineLine
  inBook: boolean
  /** Win% the opponent's previous move handed to the mover (size of the opportunity). */
  opportunity: number
}

export interface ClassifyResult {
  classification: MoveClass
  winBefore: number
  winAfter: number
  winLoss: number
  sacrifice: { square: Square; piece: PieceSymbol } | null
}

/**
 * Pieces (not pawn/king) of `side` that are "hanging": attacked by a cheaper enemy piece,
 * or attacked and not defended at all.
 */
function hangingPieces(chess: Chess, side: Color): Map<Square, PieceSymbol> {
  const opp: Color = side === 'w' ? 'b' : 'w'
  const out = new Map<Square, PieceSymbol>()
  for (const row of chess.board()) {
    for (const p of row) {
      if (!p || p.color !== side || p.type === 'p' || p.type === 'k') continue
      const defended = chess.attackers(p.square, side).length > 0
      // A king cannot capture a defended piece.
      const attackers = chess.attackers(p.square, opp).filter((sq) => !(defended && chess.get(sq)!.type === 'k'))
      if (!attackers.length) continue
      const cheaper = attackers.some((sq) => PIECE_VALUE[chess.get(sq)!.type] < PIECE_VALUE[p.type])
      if (cheaper || !defended) out.set(p.square, p.type)
    }
  }
  return out
}

/**
 * Sacrifice detection: after the move, is one of the mover's pieces (not pawn/king) NEWLY "hanging"?
 *  - attacked by a cheaper enemy piece, or
 *  - attacked and not defended at all.
 * Pieces that were already hanging before the move do not count (except the moved piece itself).
 * If the move captured a piece of equal/greater value it is a trade, not a sacrifice.
 */
export function findSacrifice(fenBefore: string, uci: string): ClassifyResult['sacrifice'] {
  const chess = new Chess(fenBefore)
  const mover = chess.turn()
  const before = hangingPieces(chess, mover)
  let captured = 0
  const to = uci.slice(2, 4) as Square
  try {
    const mv = chess.move({ from: uci.slice(0, 2), to, promotion: uci[4] ?? 'q' })
    if (mv.captured) captured = PIECE_VALUE[mv.captured]
  } catch {
    return null
  }
  let best: ClassifyResult['sacrifice'] = null
  let bestVal = 0
  for (const [square, piece] of hangingPieces(chess, mover)) {
    const val = PIECE_VALUE[piece]
    if (square !== to && before.has(square)) continue
    if (val > captured && val > bestVal) {
      best = { square, piece }
      bestVal = val
    }
  }
  return best
}

export function classifyMove(i: ClassifyInput): ClassifyResult {
  const best = i.before[0]
  const second = i.before[1]
  const winBefore = winFor(best, i.color)
  const isBest = best?.pv[0] === i.uci
  // If the engine's top move was played the loss is 0 by definition; any gap is just a search
  // "horizon" inconsistency (e.g. M5 before, +9.0 after).
  const winAfter = isBest ? Math.max(winBefore, winFor(i.after, i.color)) : winFor(i.after, i.color)
  const winLoss = Math.max(0, winBefore - winAfter)
  const sacrifice = findSacrifice(i.fenBefore, i.uci)
  const r = (classification: MoveClass): ClassifyResult => ({ classification, winBefore, winAfter, winLoss, sacrifice })

  const legalCount = new Chess(i.fenBefore).moves().length
  if (legalCount === 1) return r('forced')
  if (i.inBook) return r('book')

  const secondWin = second ? winFor(second, i.color) : null
  const onlyMove = secondWin !== null && winBefore - secondWin >= T.greatGap
  const givesMate = new Chess(i.fenAfter).isCheckmate()

  // Brilliant: a sound sacrifice — best (or near-best) move, not losing.
  // When already crushing, a sacrifice only counts if it is the only winning path.
  if (
    sacrifice &&
    !givesMate &&
    winLoss <= T.brilliantMaxLoss &&
    winAfter >= T.brilliantMinWinAfter &&
    (winBefore <= T.brilliantMaxWinBefore || onlyMove)
  ) {
    return r('brilliant')
  }

  // Great: the only good move — alternatives are clearly worse. (A mating move is just "Best".)
  if (isBest && !givesMate && onlyMove && secondWin! < T.greatSecondCap && winAfter >= 30) {
    return r('great')
  }

  if (isBest) return r('best')
  if (winLoss < T.excellent) return r('excellent')
  if (winLoss < T.good) return r('good')

  // Miss: the opponent offered a chance (or there was mate) but it was not taken; still not losing.
  const hadMate = best.mate !== null && (i.color === 'w' ? best.mate > 0 : best.mate < 0)
  const stillMate = i.after.mate !== null && (i.color === 'w' ? i.after.mate > 0 : i.after.mate < 0)
  const missedMate = hadMate && !stillMate && winAfter >= T.missedMateMinWinAfter
  const missedChance = i.opportunity >= T.missOpportunity && winAfter >= T.missMinWinAfter
  if (missedMate || missedChance) {
    return r('miss')
  }

  if (winLoss < T.inaccuracy) return r('inaccuracy')
  if (winLoss < T.mistake) return r('mistake')
  return r('blunder')
}
