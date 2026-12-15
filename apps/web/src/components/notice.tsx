/** A page's one-line feedback: plain text is a failure (red), `ok()` a success (green), `info()` neutral guidance. */
export type NoticeText = string | { ok: string } | { info: string } | null;

export const ok = (text: string): NoticeText => ({ ok: text });
export const info = (text: string): NoticeText => ({ info: text });

/** Read out by screen readers: a failure at once (alert), the rest politely (status). */
export function Notice({ text }: { text: NoticeText }) {
  if (!text) return null;
  if (typeof text === "string")
    return (
      <p className="notice bad" role="alert">
        {text}
      </p>
    );
  return (
    <p className={`notice${"ok" in text ? " ok" : ""}`} role="status">
      {"ok" in text ? text.ok : text.info}
    </p>
  );
}
