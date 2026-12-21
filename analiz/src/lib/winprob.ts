import type { EngineLine } from './types'

const MATE_CP = 10000

/** Değerlendirmeyi beyaz perspektifinden tek bir sayıya indirger (mat = ±10000'e yakın). */
export function toCp(e: Pick<EngineLine, 'cp' | 'mate' | 'terminal'>): number {
  if (e.terminal) return e.terminal === 'draw' ? 0 : e.terminal === 'w' ? MATE_CP : -MATE_CP
  if (e.mate !== null) {
    if (e.mate === 0) return 0
    return e.mate > 0 ? MATE_CP - e.mate : -MATE_CP - e.mate
  }
  return e.cp ?? 0
}

/** Centipawn -> beyazın kazanma ihtimali (0-100), Lichess sigmoid'i. */
export function winPercentFromCp(cp: number): number {
  const c = Math.max(-1000, Math.min(1000, cp))
  return 50 + 50 * (2 / (1 + Math.exp(-0.00368208 * c)) - 1)
}

/** Beyazın kazanma ihtimali; mat durumunda kesin 100 / 0. */
export function whiteWin(e: Pick<EngineLine, 'cp' | 'mate' | 'terminal'>): number {
  if (e.terminal) return e.terminal === 'draw' ? 50 : e.terminal === 'w' ? 100 : 0
  if (e.mate !== null) {
    if (e.mate === 0) return 50
    return e.mate > 0 ? 100 : 0
  }
  return winPercentFromCp(e.cp ?? 0)
}

export function winFor(e: Pick<EngineLine, 'cp' | 'mate' | 'terminal'>, color: 'w' | 'b'): number {
  const w = whiteWin(e)
  return color === 'w' ? w : 100 - w
}

/** Tek hamle doğruluğu (Lichess / CAPS benzeri): Win% kaybına üstel ceza. */
export function moveAccuracy(winBefore: number, winAfter: number): number {
  const loss = Math.max(0, winBefore - winAfter)
  const raw = 103.1668 * Math.exp(-0.04354 * loss) - 3.1669 + 1 // +1 belirsizlik payı
  return Math.max(0, Math.min(100, raw))
}

function stdDev(xs: number[]): number {
  const m = xs.reduce((a, b) => a + b, 0) / xs.length
  return Math.sqrt(xs.reduce((a, b) => a + (b - m) ** 2, 0) / xs.length)
}

/**
 * Oyun doğruluğu (Lichess yöntemi):
 * - Her hamleye, o andaki oyunun "oynaklığına" (kayan pencere std sapması) göre ağırlık verilir;
 *   kritik anlardaki hatalar sakin anlardakinden daha çok etkiler.
 * - Ağırlıklı ortalama ile harmonik ortalamanın ortalaması alınır (tek büyük hata cezalandırılır).
 *
 * @param whiteWins Her pozisyon için beyazın Win%'i ([0] = başlangıç).
 * @param accuracies Her hamlenin doğruluğu (hamle sırasına göre).
 */
export function gameAccuracy(
  whiteWins: number[],
  accuracies: number[],
  color: 'w' | 'b',
  firstColor: 'w' | 'b' = 'w',
): number {
  const n = accuracies.length
  if (n === 0) return 0
  const windowSize = Math.max(2, Math.min(8, Math.floor(n / 10)))
  const windows: number[][] = []
  const padded = whiteWins.slice(0, windowSize)
  for (let i = 0; i < Math.min(windowSize, whiteWins.length) - 2; i++) windows.push(padded)
  for (let i = 0; i + windowSize <= whiteWins.length; i++) windows.push(whiteWins.slice(i, i + windowSize))
  const weights = windows.map((w) => Math.max(0.5, Math.min(12, stdDev(w))))

  let wSum = 0, wTot = 0, hSum = 0, cnt = 0
  for (let i = 0; i < n; i++) {
    const mover = (i % 2 === 0) === (firstColor === 'w') ? 'w' : 'b'
    if (mover !== color) continue
    const acc = accuracies[i]
    const weight = weights[Math.min(i, weights.length - 1)] ?? 1
    wSum += acc * weight
    wTot += weight
    hSum += 1 / Math.max(acc, 1)
    cnt++
  }
  if (cnt === 0) return 0
  const weighted = wSum / wTot
  const harmonic = cnt / hSum
  return (weighted + harmonic) / 2
}

/**
 * Doğruluk yüzdesinden kaba bir performans puanı tahmini.
 * Resmi bir formül değildir; Chess.com benzeri bir "his" vermek için parça parça doğrusal eşleme.
 */
export function estimateElo(accuracy: number, moveCount: number): number {
  const pts: [number, number][] = [
    [0, 100], [40, 300], [50, 500], [60, 800], [70, 1100], [80, 1500], [85, 1800],
    [90, 2150], [93, 2400], [95, 2600], [97, 2800], [99, 3100], [100, 3200],
  ]
  let elo = pts[pts.length - 1][1]
  for (let i = 1; i < pts.length; i++) {
    if (accuracy <= pts[i][0]) {
      const [a0, e0] = pts[i - 1], [a1, e1] = pts[i]
      elo = e0 + ((accuracy - a0) / (a1 - a0)) * (e1 - e0)
      break
    }
  }
  // Çok kısa oyunlarda tahmin güvenilmez: ortalamaya (1500) doğru çek.
  const conf = Math.min(1, moveCount / 25)
  return Math.round((elo * conf + 1500 * (1 - conf)) / 50) * 50
}

/** Eval bar / grafik için gösterim metni. */
export function formatEval(e: Pick<EngineLine, 'cp' | 'mate' | 'terminal'>): string {
  if (e.terminal) return e.terminal === 'draw' ? '½-½' : e.terminal === 'w' ? '1-0' : '0-1'
  if (e.mate !== null) return e.mate === 0 ? '#' : `${e.mate > 0 ? '' : '-'}M${Math.abs(e.mate)}`
  const v = (e.cp ?? 0) / 100
  return `${v > 0 ? '+' : ''}${v.toFixed(Math.abs(v) >= 10 ? 0 : 1)}`
}
