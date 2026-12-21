import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { Chess } from 'chess.js'
import { KEY_MOMENTS, type GameAnalysis } from '../lib/types'
import { Board, type Arrow } from './Board'
import { EvalBar } from './EvalBar'
import { EvalGraph } from './EvalGraph'
import { MoveList } from './MoveList'
import { SummaryCard } from './SummaryCard'
import { CoachPanel, Kbd, RETRYABLE, type Mode } from './CoachPanel'
import { playFail, playMoveSound, playSuccess, sfx } from '../lib/sound'

/** Player names the assistant writes for you (old Turkish saves use 'Sen'). */
const ME = ['You', 'Sen']
const GREEN = 'rgba(150, 188, 75, 0.85)'
const BLUE = 'rgba(80, 160, 230, 0.85)'

function lineFens(fen: string, line: string[]) {
  const c = new Chess(fen)
  const fens = [fen]
  const sans: string[] = []
  for (const u of line) {
    try {
      sans.push(c.move({ from: u.slice(0, 2), to: u.slice(2, 4), promotion: u[4] ?? 'q' }).san)
      fens.push(c.fen())
    } catch {
      break
    }
  }
  return { fens, sans }
}

export function Review({ analysis, onBack }: { analysis: GameAnalysis; onBack: () => void }) {
  const { moves, evals, startFen, headers } = analysis
  const [ply, setPly] = useState(0)
  const [showSummary, setShowSummary] = useState(true)
  const [orientation, setOrientation] = useState<'w' | 'b'>(
    ME.includes(headers.Black) && !ME.includes(headers.White) ? 'b' : 'w',
  )
  const [mode, setMode] = useState<Mode>({ kind: 'review' })
  const [autoplay, setAutoplay] = useState(false)
  const [sound, setSound] = useState(sfx.enabled)
  const [flash, setFlash] = useState<'success' | 'fail' | null>(null)
  const [retryFen, setRetryFen] = useState<string | null>(null)
  const [hint, setHint] = useState<string | undefined>()
  const prevPly = useRef(0)

  const move = ply > 0 ? moves[ply - 1] : undefined

  const go = useCallback(
    (p: number) => {
      setMode({ kind: 'review' })
      setRetryFen(null)
      setHint(undefined)
      setPly(Math.max(0, Math.min(moves.length, p)))
    },
    [moves.length],
  )

  // Move sound (only when stepping one move forward)
  useEffect(() => {
    if (ply === prevPly.current + 1 && move) {
      playMoveSound({ capture: move.san.includes('x'), check: /[+#]/.test(move.san), cls: move.classification })
    }
    prevPly.current = ply
  }, [ply, move])

  // Autoplay
  useEffect(() => {
    if (!autoplay) return
    if (ply >= moves.length) {
      setAutoplay(false)
      return
    }
    const t = setTimeout(() => setPly((p) => p + 1), 1300)
    return () => clearTimeout(t)
  }, [autoplay, ply, moves.length])

  const nextKeyMoment = useCallback(() => {
    const m = moves.find((x) => x.ply > ply && KEY_MOMENTS.includes(x.classification))
    if (m) go(m.ply)
  }, [moves, ply, go])

  // ---- Retry
  const startRetry = () => {
    if (!move) return
    setRetryFen(move.fenBefore)
    setHint(undefined)
    setMode({
      kind: 'retry',
      attempts: 0,
      solved: false,
      message: `Find a better move for ${move.color === 'w' ? 'White' : 'Black'}. Click a piece, then its target square.`,
    })
  }

  const onRetryMove = (uci: string) => {
    if (!move || mode.kind !== 'retry' || mode.solved) return
    const c = new Chess(move.fenBefore)
    const san = c.move({ from: uci.slice(0, 2), to: uci.slice(2, 4), promotion: uci[4] ?? 'q' }).san
    if (move.acceptable.includes(uci) || uci === move.bestUci) {
      setRetryFen(c.fen())
      setFlash('success')
      playSuccess()
      setHint(undefined)
      setMode({ ...mode, solved: true, message: `**${san}** — that's it! You found the engine's move.` })
    } else {
      const attempts = mode.attempts + 1
      setRetryFen(c.fen())
      setFlash('fail')
      playFail()
      setTimeout(() => setRetryFen(move.fenBefore), 700)
      const msg =
        attempts === 1
          ? `Not **${san}**. Hint: move the highlighted piece.`
          : `Not **${san}** either. The arrow shows the right move — try it!`
      if (attempts >= 1) setHint(move.bestUci.slice(0, 2))
      setMode({ ...mode, attempts, message: msg })
    }
    setTimeout(() => setFlash(null), 900)
  }

  // ---- Line playback
  const pvData = useMemo(() => {
    if (mode.kind !== 'pv' || !move) return null
    const base = move.fenBefore
    return lineFens(base, mode.line === 'best' ? move.bestPv : move.playedPv)
  }, [mode, move])

  const showLine = (line: 'best' | 'played') => {
    if (!move) return
    const { sans } = lineFens(move.fenBefore, line === 'best' ? move.bestPv : move.playedPv)
    setRetryFen(null)
    setHint(undefined)
    setMode({ kind: 'pv', line, idx: 0, total: sans.length, sans })
  }
  const pvStep = (d: number) => {
    if (mode.kind !== 'pv') return
    const idx = Math.max(0, Math.min(mode.total, mode.idx + d))
    if (d > 0 && idx !== mode.idx && pvData) {
      const san = pvData.sans[idx - 1]
      playMoveSound({ capture: san.includes('x'), check: /[+#]/.test(san) })
    }
    setMode({ ...mode, idx })
  }

  // ---- Keyboard
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (showSummary) return
      if (mode.kind === 'pv') {
        if (e.key === 'ArrowRight') pvStep(1)
        else if (e.key === 'ArrowLeft') pvStep(-1)
        else if (e.key === 'Escape') go(ply)
        else return
      } else if (e.key === 'ArrowRight') go(ply + 1)
      else if (e.key === 'ArrowLeft') go(ply - 1)
      else if (e.key === 'Home') go(0)
      else if (e.key === 'End') go(moves.length)
      else if (e.key === ' ') setAutoplay((a) => !a)
      else if (e.key === 'n') nextKeyMoment()
      else if (e.key === 'f') setOrientation((o) => (o === 'w' ? 'b' : 'w'))
      else if (e.key === 'Escape') go(ply)
      else return
      e.preventDefault()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  })

  // ---- Values for the board
  let fen = move ? move.fenAfter : startFen
  let lastMove = move ? { from: move.uci.slice(0, 2), to: move.uci.slice(2, 4) } : undefined
  let classification = move?.classification
  let arrows: Arrow[] = []
  let evaluation = evals[ply]
  let animKey: string | number = ply

  if (mode.kind === 'review' && move && RETRYABLE.has(move.classification) && move.bestUci !== move.uci) {
    arrows = [{ from: move.bestUci.slice(0, 2), to: move.bestUci.slice(2, 4), color: GREEN }]
  }
  if (mode.kind === 'retry' && move) {
    fen = retryFen ?? move.fenBefore
    lastMove = undefined
    classification = undefined
    evaluation = evals[ply - 1]
    if (mode.attempts >= 2 && !mode.solved) {
      arrows = [{ from: move.bestUci.slice(0, 2), to: move.bestUci.slice(2, 4), color: GREEN }]
    }
  }
  if (mode.kind === 'pv' && pvData && move) {
    const line = mode.line === 'best' ? move.bestPv : move.playedPv
    fen = pvData.fens[mode.idx]
    lastMove = mode.idx > 0 ? { from: line[mode.idx - 1].slice(0, 2), to: line[mode.idx - 1].slice(2, 4) } : undefined
    classification = mode.line === 'played' && mode.idx === 1 ? move.classification : undefined
    animKey = `pv${mode.idx}`
    const next = line[mode.idx]
    arrows = next && mode.idx < mode.total ? [{ from: next.slice(0, 2), to: next.slice(2, 4), color: BLUE }] : []
  }

  const top = orientation === 'w' ? analysis.black : analysis.white
  const bottom = orientation === 'w' ? analysis.white : analysis.black

  return (
    <div className="min-h-screen flex flex-col lg:flex-row gap-5 p-4 lg:p-6 items-center lg:items-start justify-center">
      {/* Left: eval bar + board */}
      <div className="flex flex-col gap-2 w-full max-w-[min(92vw,calc(100vh-8rem))] lg:max-w-[min(62vw,calc(100vh-7rem))]">
        <PlayerStrip name={top.name} color={orientation === 'w' ? 'b' : 'w'} accuracy={top.accuracy} />
        <div className="flex gap-2 items-stretch">
          <EvalBar evaluation={evaluation} orientation={orientation} />
          <div className="flex-1">
            <Board
              fen={fen}
              orientation={orientation}
              lastMove={lastMove}
              classification={classification}
              arrows={arrows}
              animKey={animKey}
              onMove={mode.kind === 'retry' && !mode.solved ? onRetryMove : undefined}
              hintSquare={mode.kind === 'retry' ? hint : undefined}
              flash={flash}
            />
          </div>
        </div>
        <PlayerStrip name={bottom.name} color={orientation} accuracy={bottom.accuracy} />
      </div>

      {/* Right: analysis panel */}
      <div className="w-full lg:w-[400px] shrink-0 flex flex-col gap-3 rounded-xl bg-[#262421] p-4 shadow-2xl">
        <div className="flex items-center gap-2">
          <button onClick={onBack} className="text-neutral-400 hover:text-white text-sm">← Games</button>
          <span className="flex-1 text-center font-bold text-white">Game Review</span>
          <button
            title="Sound effects"
            onClick={() => { sfx.enabled = !sound; setSound(!sound) }}
            className="text-lg opacity-80 hover:opacity-100"
          >
            {sound ? '🔊' : '🔇'}
          </button>
          <button title="Flip board (F)" onClick={() => setOrientation((o) => (o === 'w' ? 'b' : 'w'))} className="text-lg opacity-80 hover:opacity-100">
            ⇅
          </button>
        </div>

        {showSummary ? (
          <SummaryCard analysis={analysis} onStart={() => { setShowSummary(false); go(1) }} />
        ) : (
          <>
            <CoachPanel
              move={move}
              mode={mode}
              onRetry={startRetry}
              onShowLine={showLine}
              onPvStep={pvStep}
              onExit={() => go(ply)}
            />
            <EvalGraph evals={evals} moves={moves} ply={ply} onSelect={go} />
            <MoveList moves={moves} ply={ply} onSelect={go} />

            <div className="grid grid-cols-5 gap-1.5">
              <NavBtn onClick={() => go(0)} title="Start (Home)">⏮</NavBtn>
              <NavBtn onClick={() => go(ply - 1)} title="Back (←)">◀</NavBtn>
              <NavBtn onClick={() => setAutoplay((a) => !a)} title="Autoplay (Space)" active={autoplay}>
                {autoplay ? '⏸' : '⏵'}
              </NavBtn>
              <NavBtn onClick={() => go(ply + 1)} title="Forward (→)">▶</NavBtn>
              <NavBtn onClick={() => go(moves.length)} title="End (End)">⏭</NavBtn>
            </div>
            <button
              onClick={nextKeyMoment}
              className="w-full py-2 rounded-lg bg-[#81B64C] hover:bg-[#95c95f] text-white font-bold transition"
            >
              Next Key Moment <Kbd>N</Kbd>
            </button>
            <button onClick={() => setShowSummary(true)} className="text-xs text-neutral-500 hover:text-neutral-300">
              Back to summary
            </button>
          </>
        )}
      </div>
    </div>
  )
}

function PlayerStrip({ name, color, accuracy }: { name: string; color: 'w' | 'b'; accuracy: number }) {
  return (
    <div className="flex items-center gap-2 pl-9 text-sm">
      <img src={`/piece/${color}K.svg`} className={`w-6 h-6 rounded ${color === 'w' ? 'bg-neutral-200' : 'bg-neutral-700'}`} alt="" />
      <span className="font-semibold text-neutral-100">{name}</span>
      <span className="text-neutral-400">· {accuracy.toFixed(1)}% accuracy</span>
    </div>
  )
}

function NavBtn({ children, onClick, title, active }: { children: React.ReactNode; onClick: () => void; title: string; active?: boolean }) {
  return (
    <button
      onClick={onClick}
      title={title}
      className={`py-2 rounded-md text-lg transition ${active ? 'bg-[#81B64C] text-white' : 'bg-white/10 hover:bg-white/20 text-neutral-200'}`}
    >
      {children}
    </button>
  )
}
