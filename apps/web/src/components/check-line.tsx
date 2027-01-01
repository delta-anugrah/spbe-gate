import type { ReactNode } from "react";

/** A step that is done: a green check and its words in one line. */
export function CheckLine({ children }: { children: ReactNode }) {
  return (
    <div className="face-done" role="status">
      <svg viewBox="0 0 24 24" aria-hidden="true">
        <circle cx="12" cy="12" r="10" />
        <path d="M6 12.5l4 4 8-9" />
      </svg>
      <span>{children}</span>
    </div>
  );
}
