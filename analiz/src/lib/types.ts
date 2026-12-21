// ---------------------------------------------------------------- veri modelleri

/** Motorun bir pozisyon için verdiği tek bir çizgi (MultiPV satırı). */
export interface EngineLine {
  /** Beyazın bakış açısından centipawn. Mat varsa null. */
  cp: number | null
  /** Beyazın bakış açısından mat mesafesi (+3 = beyaz 3'te mat eder). Yoksa null. */
  mate: number | null
  /** UCI formatında devam çizgisi (ilk eleman = en iyi hamle). */
  pv: string[]
  depth: number
  /** Oyun bitmiş pozisyon: kazanan renk ya da beraberlik. */
  terminal?: 'w' | 'b' | 'draw'
}

/** Bir pozisyonun analizi (pozisyon = hamle yapılmadan ÖNCEKİ durum). */
export interface PositionEval {
  fen: string
  lines: EngineLine[] // [0] en iyi, [1] ikinci en iyi ...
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
  /** Küçük sayı = daha yüksek öncelik (aynı hamle iki kategoriye uyarsa küçük olan gösterilir). */
  priority: number
}

export const CLASS_META: Record<MoveClass, ClassMeta> = {
  brilliant: { label: 'Parlak', symbol: '!!', color: '#1BACA6', priority: 1 },
  great: { label: 'Harika', symbol: '!', color: '#5C8BB0', priority: 2 },
  book: { label: 'Kitap', symbol: '📖', color: '#A88865', priority: 3 },
  best: { label: 'En İyi', symbol: '★', color: '#96BC4B', priority: 4 },
  excellent: { label: 'Mükemmel', symbol: '👍', color: '#96BC4B', priority: 5 },
  good: { label: 'İyi', symbol: '✓', color: '#97AF8B', priority: 6 },
  forced: { label: 'Zorunlu', symbol: '→', color: '#97AF8B', priority: 7 },
  miss: { label: 'Kaçırılan', symbol: '✕', color: '#FF7769', priority: 8 },
  inaccuracy: { label: 'Kusur', symbol: '?!', color: '#F7C631', priority: 9 },
  mistake: { label: 'Hata', symbol: '?', color: '#E58F2A', priority: 10 },
  blunder: { label: 'Büyük Hata', symbol: '??', color: '#CA3431', priority: 11 },
}

/** Özet tablosunda gösterilen sıra. */
export const SUMMARY_ORDER: MoveClass[] = [
  'brilliant', 'great', 'best', 'excellent', 'good', 'book', 'inaccuracy', 'mistake', 'miss', 'blunder',
]

/** "Sonraki önemli an" için atlanacak kategoriler. */
export const KEY_MOMENTS: MoveClass[] = ['brilliant', 'great', 'miss', 'mistake', 'blunder']

/** Oynanmış tek bir yarım hamlenin (ply) analiz sonucu. */
export interface AnalyzedMove {
  ply: number // 1'den başlar
  san: string
  uci: string
  color: 'w' | 'b'
  fenBefore: string
  fenAfter: string
  /** Hamle öncesi / sonrası beyaz perspektifinden değerlendirme. */
  evalBefore: EngineLine
  evalAfter: EngineLine
  /** Hamleyi yapanın perspektifinden kazanma ihtimali (0-100). */
  winBefore: number
  winAfter: number
  /** Hamleyi yapanın kaybettiği kazanma yüzdesi (>= 0). */
  winLoss: number
  accuracy: number
  bestUci: string
  bestSan: string
  /** Hamle öncesi pozisyondaki en iyi çizgi (SAN). */
  bestPvSan: string[]
  /** Oynanan hamleden sonra motorun beklediği devam (SAN). */
  playedPvSan: string[]
  /** Oynatılabilir çizgiler (UCI): en iyi devam ve oynanan hamleden sonraki devam. */
  bestPv: string[]
  playedPv: string[]
  /** "Tekrar dene" modunda doğru kabul edilen hamleler (en iyi + neredeyse eşit olanlar). */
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
  /** Her pozisyon için beyaz perspektifinden değerlendirme; [0] = başlangıç. */
  evals: EngineLine[]
  white: PlayerSummary
  black: PlayerSummary
  depth: number
  createdAt: number
}

export interface StoredGame {
  id: string
  pgn: string
  source: 'asistan' | 'import'
  file?: string
  addedAt: number
}
