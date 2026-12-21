import { Chess, type PieceSymbol, type Square } from 'chess.js'
import type { EngineLine, MoveClass } from './types'

const NAME: Record<PieceSymbol, string> = { p: 'pawn', n: 'knight', b: 'bishop', r: 'rook', q: 'queen', k: 'king' }

const cap = (s: string) => s.charAt(0).toUpperCase() + s.slice(1)
const pick = <T,>(arr: T[], seed: number) => arr[Math.abs(seed) % arr.length]

/** Plays the first move of a line and describes what happens (capture, check, mate). */
function describeFirst(fen: string, uci?: string) {
  if (!uci) return null
  const c = new Chess(fen)
  try {
    const m = c.move({ from: uci.slice(0, 2), to: uci.slice(2, 4), promotion: uci[4] ?? 'q' })
    return { san: m.san, captured: m.captured, piece: m.piece, mate: c.isCheckmate(), check: c.inCheck() }
  } catch {
    return null
  }
}

function mateFor(e: EngineLine, color: 'w' | 'b'): number | null {
  if (e.mate === null) return null
  const m = color === 'w' ? e.mate : -e.mate
  return m > 0 ? m : null
}

const moves = (n: number) => `${n} move${n === 1 ? '' : 's'}`

export interface CoachInput {
  classification: MoveClass
  color: 'w' | 'b'
  san: string
  fenBefore: string
  fenAfter: string
  bestSan: string
  bestUci: string
  before: EngineLine
  after: EngineLine
  sacrifice: { square: Square; piece: PieceSymbol } | null
  opening?: string
  ply: number
}

/** Template-based coach comment. **bold** marks are rendered by the UI. */
export function coachComment(i: CoachInput): string {
  const opp = i.color === 'w' ? 'b' : 'w'
  const reply = describeFirst(i.fenAfter, i.after.pv[0]) // opponent's expected reply
  const bestDesc = describeFirst(i.fenBefore, i.bestUci)
  const myMateBefore = mateFor(i.before, i.color)
  const oppMateAfter = mateFor(i.after, opp)
  const myMateAfter = mateFor(i.after, i.color)

  const instead = `You should have played **${i.bestSan}**`
  const why = () => {
    if (oppMateAfter) return `Your opponent now has **mate in ${moves(oppMateAfter)}**.`
    if (reply?.captured) return `Your opponent can take your ${NAME[reply.captured]} with **${reply.san}**.`
    if (reply?.check) return `Your opponent gets a dangerous check with **${reply.san}**.`
    return reply ? `Your opponent's strong reply is **${reply.san}**.` : ''
  }
  const bestWhy = () => {
    if (myMateBefore) return ` — there was **mate in ${moves(myMateBefore)}**.`
    if (bestDesc?.captured) return `, winning the ${NAME[bestDesc.captured]}.`
    if (bestDesc?.check) return `, taking the initiative with check.`
    return '.'
  }

  switch (i.classification) {
    case 'book':
      return i.opening ? `Book move. You are in **${i.opening}** theory.` : 'Known opening theory.'
    case 'forced':
      return 'The only legal move — it was forced.'
    case 'brilliant': {
      const piece = NAME[i.sacrifice!.piece]
      if (myMateAfter) return `Brilliant!! Sacrificing your ${piece} sets up a forced mating net.`
      return pick(
        [
          `Brilliant!! You sacrificed your ${piece}, and taking it would wreck your opponent's position.`,
          `Brilliant!! ${cap(piece)} sacrifice — completely sound, and the engine agrees.`,
        ],
        i.ply,
      )
    }
    case 'great':
      return pick(
        [
          `Great move! This was the only strong continuation; the alternatives were clearly worse.`,
          `Great! You found the right move at a critical moment; anything else would have thrown away the advantage.`,
        ],
        i.ply,
      )
    case 'best':
      if (myMateAfter) return `Best move. Mate in ${moves(myMateAfter)} is coming.`
      return pick(['Best move — the engine\'s first choice too.', 'Spot on: the engine\'s number one move.'], i.ply)
    case 'excellent':
      return `Excellent. The best move was **${i.bestSan}**, but the difference is tiny.`
    case 'good':
      return `A good move. **${i.bestSan}** was slightly stronger.`
    case 'inaccuracy':
      return `Inaccuracy (?!). You gave away part of your advantage. ${instead}${bestWhy()}`
    case 'mistake':
      return `Mistake (?). ${why()} ${instead}${bestWhy()}`
    case 'miss':
      if (myMateBefore) return `Missed win! **${i.bestSan}** was mate in ${moves(myMateBefore)}.`
      return `Missed opportunity. You could have punished your opponent's mistake. ${instead}${bestWhy()}`
    case 'blunder':
      return `Blunder (??). ${why()} ${instead}${bestWhy()}`
  }
}
