/** Açılış kitabı: lichess chess-openings verisinden üretilmiş "FEN (ilk 3 alan) -> ECO + ad" eşlemesi. */
let book: Record<string, string | null> | null = null
let loading: Promise<void> | null = null

export function loadBook(): Promise<void> {
  if (book) return Promise.resolve()
  loading ??= fetch('/book.json')
    .then((r) => r.json())
    .then((b) => void (book = b))
    .catch(() => void (book = {}))
  return loading
}

const key = (fen: string) => fen.split(' ').slice(0, 3).join(' ')

/**
 * Pozisyon kitaptaysa açılış adını (ara pozisyonlar için boş string) döndürür;
 * kitapta değilse undefined.
 */
export function lookupBook(fen: string): string | undefined {
  if (!book) return undefined
  const k = key(fen)
  if (!(k in book)) return undefined
  return book[k] ?? ''
}
