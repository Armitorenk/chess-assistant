// ---------------------------------------------------------------- data models

/** A single engine line for a position (one MultiPV row). */
export interface EngineLine {
  /** Centipawns from White's view. null if there is a mate. */
  cp: number | null
  /** Mate distance from White's view (+3 = White mates in 3). null if none. */
  mate: number | null
  /** Principal variation in UCI (first element = best move). */
  pv: string[]
  depth: number
  /** Game-over position: winning colour or draw. */
  terminal?: 'w' | 'b' | 'draw'
}

/** Analysis of a position (position = state BEFORE the move). */
export interface PositionEval {
  fen: string
  lines: EngineLine[] // [0] best, [1] second best ...
}

export const MoveClass = {
  Brilliant: 'brilliant',
  Great: 'great',
  Best: 'best',
  Excellent: 'excellent',
  Good: 'good',
  Book: 'book',
  Inaccuracy: 'inaccuracy',
  Mistake: 'mistake',
  Miss: 'miss',
  Blunder: 'blunder',
  Forced: 'forced',
} as const
export type MoveClass = (typeof MoveClass)[keyof typeof MoveClass]

export interface ClassMeta {
  label: string
  symbol: string
  color: string
  /** Lower = higher priority (if a move fits two categories, the lower one is shown). */
  priority: number
}

export const CLASS_META: Record<MoveClass, ClassMeta> = {
  brilliant: { label: 'Brilliant', symbol: '!!', color: '#1BACA6', priority: 1 },
  great: { label: 'Great', symbol: '!', color: '#5C8BB0', priority: 2 },
  book: { label: 'Book', symbol: '📖', color: '#A88865', priority: 3 },
  best: { label: 'Best', symbol: '★', color: '#96BC4B', priority: 4 },
  excellent: { label: 'Excellent', symbol: '👍', color: '#96BC4B', priority: 5 },
  good: { label: 'Good', symbol: '✓', color: '#97AF8B', priority: 6 },
  forced: { label: 'Forced', symbol: '→', color: '#97AF8B', priority: 7 },
  miss: { label: 'Miss', symbol: '✕', color: '#FF7769', priority: 8 },
  inaccuracy: { label: 'Inaccuracy', symbol: '?!', color: '#F7C631', priority: 9 },
  mistake: { label: 'Mistake', symbol: '?', color: '#E58F2A', priority: 10 },
  blunder: { label: 'Blunder', symbol: '??', color: '#CA3431', priority: 11 },
}

/** Order shown in the summary table. */
export const SUMMARY_ORDER: MoveClass[] = [
  'brilliant', 'great', 'best', 'excellent', 'good', 'book', 'inaccuracy', 'mistake', 'miss', 'blunder',
]

/** Categories that "Next key moment" jumps to. */
export const KEY_MOMENTS: MoveClass[] = ['brilliant', 'great', 'miss', 'mistake', 'blunder']

/** Analysis result of a single played half-move (ply). */
export interface AnalyzedMove {
  ply: number // starts at 1
  san: string
  uci: string
  color: 'w' | 'b'
  fenBefore: string
  fenAfter: string
  /** Evaluation before / after the move, from White's view. */
  evalBefore: EngineLine
  evalAfter: EngineLine
  /** Winning chance from the mover's view (0-100). */
  winBefore: number
  winAfter: number
  /** Win% lost by the mover (>= 0). */
  winLoss: number
  accuracy: number
  bestUci: string
  bestSan: string
  /** Best line in the position before the move (SAN). */
  bestPvSan: string[]
  /** Continuation the engine expects after the played move (SAN). */
  playedPvSan: string[]
  /** Playable lines (UCI): the best continuation and the one after the played move. */
  bestPv: string[]
  playedPv: string[]
  /** Moves accepted as correct in "Retry" mode (best + near-equal ones). */
  acceptable: string[]
  classification: MoveClass
  opening?: string
  comment: string
}

export interface PlayerSummary {
  name: string
  accuracy: number
  estElo: number
  counts: Record<MoveClass, number>
}

export interface GameAnalysis {
  id: string
  headers: Record<string, string>
  startFen: string
  moves: AnalyzedMove[]
  /** Evaluation of every position from White's view; [0] = start. */
  evals: EngineLine[]
  white: PlayerSummary
  black: PlayerSummary
  depth: number
  createdAt: number
}

export interface StoredGame {
  id: string
  pgn: string
  source: 'assistant' | 'import'
  file?: string
  addedAt: number
}
