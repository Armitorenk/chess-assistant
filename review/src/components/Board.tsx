import { useMemo, useState } from 'react'
import { Chess, type Square } from 'chess.js'
import { AnimatePresence, motion } from 'framer-motion'
import { CLASS_META, type MoveClass } from '../lib/types'

export interface Arrow {
  from: string
  to: string
  color: string
}

interface Props {
  fen: string
  orientation: 'w' | 'b'
  lastMove?: { from: string; to: string }
  classification?: MoveClass
  arrows?: Arrow[]
  /** If given, the board becomes interactive (click-click moves). */
  onMove?: (uci: string) => void
  hintSquare?: string
  /** The badge animation replays whenever this value changes. */
  animKey?: string | number
  flash?: 'success' | 'fail' | null
}

const FILES = 'abcdefgh'
const LIGHT = '#EBECD0'
const DARK = '#779556'

function sqToXY(sq: string, orientation: 'w' | 'b') {
  const f = FILES.indexOf(sq[0])
  const r = Number(sq[1]) - 1
  return orientation === 'w' ? { x: f, y: 7 - r } : { x: 7 - f, y: r }
}

export function Board({ fen, orientation, lastMove, classification, arrows = [], onMove, hintSquare, animKey, flash }: Props) {
  const chess = useMemo(() => new Chess(fen), [fen])
  const [selected, setSelected] = useState<string | null>(null)
  const meta = classification ? CLASS_META[classification] : undefined

  const targets = useMemo(() => {
    if (!selected || !onMove) return new Set<string>()
    return new Set(chess.moves({ square: selected as Square, verbose: true }).map((m) => m.to))
  }, [selected, chess, onMove])

  const clickSquare = (sq: string) => {
    if (!onMove) return
    const p = chess.get(sq as Square)
    if (selected && targets.has(sq)) {
      const piece = chess.get(selected as Square)
      const promo = piece?.type === 'p' && (sq[1] === '8' || sq[1] === '1') ? 'q' : ''
      onMove(selected + sq + promo)
      setSelected(null)
    } else if (p && p.color === chess.turn()) setSelected(sq)
    else setSelected(null)
  }

  const shake = classification === 'blunder'
  const glow = classification === 'brilliant' || classification === 'great'

  const squares = []
  for (let y = 0; y < 8; y++) {
    for (let x = 0; x < 8; x++) {
      const file = orientation === 'w' ? x : 7 - x
      const rank = orientation === 'w' ? 7 - y : y
      const sq = FILES[file] + (rank + 1)
      const light = (file + rank) % 2 === 1
      const piece = chess.get(sq as Square)
      const isLast = lastMove && (lastMove.from === sq || lastMove.to === sq)
      squares.push(
        <div
          key={sq}
          onClick={() => clickSquare(sq)}
          className={`relative ${onMove ? 'cursor-pointer' : ''}`}
          style={{ background: light ? LIGHT : DARK }}
        >
          {isLast && (
            <div
              className="absolute inset-0"
              style={{ background: meta?.color ?? '#F6F669', opacity: meta ? 0.5 : 0.45 }}
            />
          )}
          {selected === sq && <div className="absolute inset-0 bg-yellow-300/60" />}
          {hintSquare === sq && (
            <motion.div
              className="absolute inset-0 border-4 border-sky-400"
              animate={{ opacity: [1, 0.3, 1] }}
              transition={{ repeat: Infinity, duration: 1 }}
            />
          )}
          {x === 0 && (
            <span className="absolute left-0.5 top-0.5 text-[10px] font-bold select-none" style={{ color: light ? DARK : LIGHT }}>
              {rank + 1}
            </span>
          )}
          {y === 7 && (
            <span className="absolute right-1 bottom-0 text-[10px] font-bold select-none" style={{ color: light ? DARK : LIGHT }}>
              {FILES[file]}
            </span>
          )}
          {piece && (
            <img
              src={`/piece/${piece.color}${piece.type.toUpperCase()}.svg`}
              alt=""
              draggable={false}
              className="absolute inset-0 w-full h-full select-none pointer-events-none"
            />
          )}
          {targets.has(sq) && (
            <div className="absolute inset-0 flex items-center justify-center pointer-events-none">
              <div className={piece ? 'w-full h-full rounded-full border-[6px] border-black/20' : 'w-1/3 h-1/3 rounded-full bg-black/20'} />
            </div>
          )}
        </div>,
      )
    }
  }

  const to = lastMove ? sqToXY(lastMove.to, orientation) : null

  return (
    <motion.div
      key={shake ? `shake-${animKey}` : 'board'}
      className="relative aspect-square w-full select-none rounded-sm overflow-visible shadow-2xl"
      animate={shake ? { x: [0, -5, 5, -3, 3, 0] } : { x: 0 }}
      transition={{ duration: 0.35, delay: 0.15 }}
    >
      <div className="grid grid-cols-8 grid-rows-8 w-full h-full rounded-sm overflow-hidden">{squares}</div>

      {/* Arrow layer */}
      <svg viewBox="0 0 8 8" className="absolute inset-0 w-full h-full pointer-events-none">
        <defs>
          {arrows.map((a, i) => (
            <marker key={i} id={`ah${i}`} markerWidth="3" markerHeight="3" refX="1.5" refY="1.5" orient="auto" markerUnits="strokeWidth">
              <path d="M0,0 L3,1.5 L0,3 z" fill={a.color} />
            </marker>
          ))}
        </defs>
        {arrows.map((a, i) => {
          const f = sqToXY(a.from, orientation)
          const t = sqToXY(a.to, orientation)
          const dx = t.x - f.x, dy = t.y - f.y
          const len = Math.hypot(dx, dy)
          const shorten = 0.45
          return (
            <motion.line
              key={`${a.from}${a.to}${i}`}
              initial={{ pathLength: 0, opacity: 0 }}
              animate={{ pathLength: 1, opacity: 1 }}
              transition={{ duration: 0.3 }}
              x1={f.x + 0.5}
              y1={f.y + 0.5}
              x2={t.x + 0.5 - (dx / len) * shorten}
              y2={t.y + 0.5 - (dy / len) * shorten}
              stroke={a.color}
              strokeWidth={0.18}
              strokeLinecap="round"
              markerEnd={`url(#ah${i})`}
            />
          )
        })}
      </svg>

      {/* Move badge */}
      <AnimatePresence>
        {meta && to && (
          <motion.div
            key={`badge-${animKey}`}
            className="absolute z-10 pointer-events-none"
            style={{ left: `${(to.x + 1) * 12.5}%`, top: `${to.y * 12.5}%`, width: '5.2%', aspectRatio: '1' }}
            initial={{ scale: 0, x: '-60%', y: '-40%' }}
            animate={{ scale: 1, x: '-60%', y: '-40%' }}
            exit={{ scale: 0, opacity: 0 }}
            transition={{ type: 'spring', stiffness: 500, damping: 18 }}
          >
            {glow && (
              <motion.div
                className="absolute inset-0 rounded-full"
                style={{ background: meta.color }}
                initial={{ scale: 1, opacity: 0.7 }}
                animate={{ scale: [1, 2.6], opacity: [0.7, 0] }}
                transition={{ duration: 1.2, repeat: 2, ease: 'easeOut' }}
              />
            )}
            <motion.div
              className="relative w-full h-full rounded-full flex items-center justify-center text-white font-black shadow-lg ring-2 ring-white/90"
              style={{ background: meta.color, fontSize: 'clamp(8px, 1.3vw, 15px)' }}
              animate={shake ? { rotate: [0, -18, 18, -10, 10, 0] } : {}}
              transition={{ duration: 0.45, delay: 0.1 }}
            >
              {meta.symbol}
            </motion.div>
          </motion.div>
        )}
      </AnimatePresence>

      {/* Right/wrong flash in retry mode */}
      <AnimatePresence>
        {flash && (
          <motion.div
            key={flash + String(animKey)}
            className="absolute inset-0 pointer-events-none rounded-sm"
            style={{ boxShadow: `inset 0 0 60px 12px ${flash === 'success' ? '#96BC4B' : '#CA3431'}` }}
            initial={{ opacity: 0 }}
            animate={{ opacity: [0, 1, 0] }}
            exit={{ opacity: 0 }}
            transition={{ duration: 0.9 }}
          />
        )}
      </AnimatePresence>
    </motion.div>
  )
}
