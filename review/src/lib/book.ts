/** Opening book: "FEN (first 3 fields) -> ECO + name" map built from lichess chess-openings data. */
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
 * Returns the opening name if the position is in the book (empty string for intermediate
 * positions); undefined if it is not in the book.
 */
export function lookupBook(fen: string): string | undefined {
  if (!book) return undefined
  const k = key(fen)
  if (!(k in book)) return undefined
  return book[k] ?? ''
}
