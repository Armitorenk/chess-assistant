import { useEffect, useRef } from 'react'
import { CLASS_META, type AnalyzedMove } from '../lib/types'

const SHOW_ICON = new Set(['brilliant', 'great', 'best', 'book', 'miss', 'inaccuracy', 'mistake', 'blunder'])

export function MoveList({ moves, ply, onSelect }: { moves: AnalyzedMove[]; ply: number; onSelect: (p: number) => void }) {
  const activeRef = useRef<HTMLButtonElement>(null)
  const boxRef = useRef<HTMLDivElement>(null)
  // Sadece listeyi kaydır (scrollIntoView tüm sayfayı da kaydırıyordu ve yeni tarayıcılarda
  // Promise döndürdüğü için React effect'ini çökertiyordu).
  useEffect(() => {
    const box = boxRef.current, el = activeRef.current
    if (!box || !el) return
    const top = el.offsetTop
    if (top < box.scrollTop) box.scrollTop = top
    else if (top + el.offsetHeight > box.scrollTop + box.clientHeight) box.scrollTop = top + el.offsetHeight - box.clientHeight
  }, [ply])

  const offset = moves[0]?.color === 'b' ? 1 : 0
  const rows: (AnalyzedMove | null)[][] = []
  const list = [...Array(offset).fill(null), ...moves]
  for (let i = 0; i < list.length; i += 2) rows.push([list[i], list[i + 1] ?? null])
  const firstNo = moves[0] ? Math.ceil(moves[0].ply / 2) : 1

  const cell = (m: AnalyzedMove | null) => {
    if (!m) return <div />
    const meta = CLASS_META[m.classification]
    const active = m.ply === ply
    return (
      <button
        ref={active ? activeRef : undefined}
        onClick={() => onSelect(m.ply)}
        className={`flex items-center gap-1.5 px-2 py-0.5 rounded text-left font-semibold ${
          active ? 'bg-white/20 text-white' : 'text-neutral-300 hover:bg-white/10'
        }`}
      >
        {SHOW_ICON.has(m.classification) && (
          <span
            className="inline-flex items-center justify-center w-4 h-4 rounded-full text-[8px] text-white font-black shrink-0"
            style={{ background: meta.color }}
          >
            {meta.symbol}
          </span>
        )}
        {m.san}
      </button>
    )
  }

  return (
    <div ref={boxRef} className="relative overflow-y-auto max-h-56 text-sm pr-1">
      {rows.map((r, i) => (
        <div key={i} className={`grid grid-cols-[2.2rem_1fr_1fr] items-center ${i % 2 ? 'bg-white/[0.03]' : ''}`}>
          <span className="text-neutral-500 text-xs pl-1">{firstNo + i}.</span>
          {cell(r[0])}
          {cell(r[1])}
        </div>
      ))}
    </div>
  )
}
