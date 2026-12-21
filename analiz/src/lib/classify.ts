import { Chess, type Square, type PieceSymbol, type Color } from 'chess.js'
import type { EngineLine, MoveClass } from './types'
import { winFor } from './winprob'

export const PIECE_VALUE: Record<PieceSymbol, number> = { p: 1, n: 3, b: 3, r: 5, q: 9, k: 0 }

/**
 * EŞİK DEĞERLERİ (hamleyi yapanın Win% kaybı = winBefore - winAfter):
 *   Best        : oynanan hamle = motorun 1. hamlesi
 *   Excellent   : kayıp <  2
 *   Good        : kayıp <  5
 *   Inaccuracy  : kayıp < 10
 *   Mistake     : kayıp < 20
 *   Blunder     : kayıp >= 20
 * Özel kurallar aşağıda (Brilliant, Great, Miss, Book, Forced).
 */
export const T = {
  excellent: 2,
  good: 5,
  inaccuracy: 10,
  mistake: 20,
  greatGap: 10, // 1. ile 2. en iyi hamle arasındaki Win% farkı ("tek doğru hamle")
  greatSecondCap: 85, // 2. hamle de rahat kazandırıyorsa "Great" sayılmaz
  brilliantMaxLoss: 2,
  brilliantMinWinAfter: 50, // fedadan sonra hâlâ kaybetmiyor olmalı
  brilliantMaxWinBefore: 97, // zaten ezici üstünken yapılan feda parlak sayılmaz
  missMinWinAfter: 35, // hamleden sonra kaybeden duruma düştüyse "Miss" değil "Blunder"dır
  missOpportunity: 10, // rakibin önceki hamlesi en az bu kadar fırsat vermiş olmalı
  missedMateMinWinAfter: 20, // zorunlu mat kaçırıldıysa daha geniş tolerans
} as const

export interface ClassifyInput {
  fenBefore: string
  fenAfter: string
  uci: string
  color: Color
  /** Hamle öncesi pozisyonun çizgileri (beyaz perspektifi), [0] en iyi. */
  before: EngineLine[]
  /** Hamle sonrası pozisyonun en iyi çizgisi. */
  after: EngineLine
  inBook: boolean
  /** Rakibin bir önceki hamlesiyle hamleyi yapana kazandırdığı Win% (fırsat büyüklüğü). */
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
 * Feda tespiti: hamleden sonra hamleyi yapanın bir taşı (piyon/şah hariç) "askıda" mı?
 *  - Kendinden daha değersiz bir rakip taşı tarafından saldırı altındaysa, ya da
 *  - saldırı altında ve hiç korunmuyorsa.
 * Hamle zaten eşit/daha değerli bir taşı aldıysa bu bir değişimdir, feda sayılmaz.
 */
function hangingPieces(chess: Chess, side: Color): Map<Square, PieceSymbol> {
  const opp: Color = side === 'w' ? 'b' : 'w'
  const out = new Map<Square, PieceSymbol>()
  for (const row of chess.board()) {
    for (const p of row) {
      if (!p || p.color !== side || p.type === 'p' || p.type === 'k') continue
      const defended = chess.attackers(p.square, side).length > 0
      // Şah, korunan bir taşı alamaz.
      const attackers = chess.attackers(p.square, opp).filter((sq) => !(defended && chess.get(sq)!.type === 'k'))
      if (!attackers.length) continue
      const cheaper = attackers.some((sq) => PIECE_VALUE[chess.get(sq)!.type] < PIECE_VALUE[p.type])
      if (cheaper || !defended) out.set(p.square, p.type)
    }
  }
  return out
}

/**
 * Feda tespiti: hamleden sonra hamleyi yapanın bir taşı (piyon/şah hariç) YENİ olarak "askıda" mı?
 *  - Kendinden daha değersiz bir rakip taşı tarafından saldırı altındaysa, ya da
 *  - saldırı altında ve hiç korunmuyorsa.
 * Hamleden önce de askıda olan taşlar sayılmaz (oynanan taşın kendisi hariç).
 * Hamle zaten eşit/daha değerli bir taşı aldıysa bu bir değişimdir, feda sayılmaz.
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
  // Motorun 1. hamlesi oynandıysa kayıp tanım gereği 0'dır; aradaki fark sadece arama
  // derinliğinin "ufuk" tutarsızlığıdır (ör. öncesinde M5, sonrasında +9.0 görmek).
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

  // Brilliant: iyi bir feda — en iyi (veya neredeyse) hamle, kaybetmiyor.
  // Zaten ezici üstünken yapılan feda ancak tek kazandıran yolsa parlak sayılır.
  if (
    sacrifice &&
    !givesMate &&
    winLoss <= T.brilliantMaxLoss &&
    winAfter >= T.brilliantMinWinAfter &&
    (winBefore <= T.brilliantMaxWinBefore || onlyMove)
  ) {
    return r('brilliant')
  }

  // Great: tek doğru hamle — alternatif belirgin şekilde daha kötü. (Mat hamlesi sadece "Best".)
  if (isBest && !givesMate && onlyMove && secondWin! < T.greatSecondCap && winAfter >= 30) {
    return r('great')
  }

  if (isBest) return r('best')
  if (winLoss < T.excellent) return r('excellent')
  if (winLoss < T.good) return r('good')

  // Miss: rakip bir fırsat verdi (ya da mat vardı) ama değerlendirilmedi; yine de kaybeden duruma düşülmedi.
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
