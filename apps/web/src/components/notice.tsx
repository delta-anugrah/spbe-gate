/** A page's one-line feedback (what was saved, what went wrong), read out by screen readers. */
export function Notice({ text }: { text: string | null }) {
  return text ? (
    <p className="notice" role="status">
      {text}
    </p>
  ) : null;
}
