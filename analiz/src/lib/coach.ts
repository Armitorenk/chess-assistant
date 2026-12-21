import { Chess, type PieceSymbol, type Square } from 'chess.js'
import type { EngineLine, MoveClass } from './types'

const NAME: Record<PieceSymbol, string> = { p: 'piyon', n: 'at', b: 'fil', r: 'kale', q: 'vezir', k: 'şah' }
const ACC: Record<PieceSymbol, string> = { p: 'piyonu', n: 'atı', b: 'fili', r: 'kaleyi', q: 'veziri', k: 'şahı' }
const DAT: Record<PieceSymbol, string> = { p: 'piyonunu', n: 'atını', b: 'filini', r: 'kaleni', q: 'vezirini', k: 'şahını' }

const cap = (s: string) => s.charAt(0).toLocaleUpperCase('tr') + s.slice(1)
const pick = <T,>(arr: T[], seed: number) => arr[Math.abs(seed) % arr.length]

/** Bir çizginin ilk hamlesini oynayıp ne olduğunu anlatır (taş alma, şah, mat). */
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

export function coachComment(i: CoachInput): string {
  const opp = i.color === 'w' ? 'b' : 'w'
  const reply = describeFirst(i.fenAfter, i.after.pv[0]) // rakibin beklenen cevabı
  const bestDesc = describeFirst(i.fenBefore, i.bestUci)
  const myMateBefore = mateFor(i.before, i.color)
  const oppMateAfter = mateFor(i.after, opp)
  const myMateAfter = mateFor(i.after, i.color)

  const instead = `Bunun yerine **${i.bestSan}** oynamalıydın`
  const why = () => {
    if (oppMateAfter) return `Rakibin artık **${oppMateAfter} hamlede mat** imkânı var.`
    if (reply?.captured) return `Rakip **${reply.san}** ile ${ACC[reply.captured]} alabiliyor.`
    if (reply?.check) return `Rakip **${reply.san}** ile tehlikeli bir şah çekebiliyor.`
    return reply ? `Rakibin güçlü cevabı **${reply.san}**.` : ''
  }
  const bestWhy = () => {
    if (myMateBefore) return `; **${myMateBefore} hamlede mat** vardı.`
    if (bestDesc?.captured) return `; böylece ${ACC[bestDesc.captured]} kazanabilirdin.`
    if (bestDesc?.check) return `; şah çekerek inisiyatifi alabilirdin.`
    return '.'
  }

  switch (i.classification) {
    case 'book':
      return i.opening ? `Kitap hamlesi. **${i.opening}** teorisi içindesin.` : 'Bilinen açılış teorisi.'
    case 'forced':
      return 'Tek yasal hamle — zorunluydu.'
    case 'brilliant':
      if (myMateAfter) return `Parlak hamle!! ${cap(DAT[i.sacrifice!.piece])} feda ederek zorunlu bir mat ağı kurdun.`
      return pick(
        [
          `Parlak hamle!! ${cap(DAT[i.sacrifice!.piece])} feda ettin ama rakip onu alırsa pozisyonu çöküyor.`,
          `Parlak hamle!! ${cap(NAME[i.sacrifice!.piece])} fedası tamamen doğru — motor da aynı fikirde.`,
        ],
        i.ply,
      )
    case 'great':
      return pick(
        [
          `Harika hamle! Bu pozisyondaki tek güçlü devam buydu, alternatifler belirgin şekilde kötüydü.`,
          `Harika! Kritik anda doğru hamleyi buldun; başka hamleler avantajı kaybettirirdi.`,
        ],
        i.ply,
      )
    case 'best':
      if (myMateAfter) return `En iyi hamle. ${myMateAfter} hamlede mat geliyor.`
      return pick(['En iyi hamle — motorun da ilk tercihi.', 'Tam isabet: motorun 1 numaralı hamlesi.'], i.ply)
    case 'excellent':
      return `Mükemmel. En iyi hamle **${i.bestSan}** idi ama farkı çok küçük.`
    case 'good':
      return `İyi bir hamle. **${i.bestSan}** biraz daha güçlüydü.`
    case 'inaccuracy':
      return `Kusurlu hamle (?!). Üstünlüğünün bir kısmını kaybettin. ${instead}${bestWhy()}`
    case 'mistake':
      return `Hata (?). ${why()} ${instead}${bestWhy()}`
    case 'miss':
      if (myMateBefore) return `Kaçırılan fırsat! **${i.bestSan}** ile ${myMateBefore} hamlede mat vardı.`
      return `Kaçırılan fırsat. Rakibin hatasını cezalandırabilirdin. ${instead}${bestWhy()}`
    case 'blunder':
      return `Büyük hata (??). ${why()} ${instead}${bestWhy()}`
  }
}
