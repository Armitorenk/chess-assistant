/** Renders coach text with **bold** marks. */
export function Rich({ text }: { text: string }) {
  return (
    <>
      {text.split('**').map((part, i) =>
        i % 2 ? <b key={i} className="text-white">{part}</b> : <span key={i}>{part}</span>,
      )}
    </>
  )
}
