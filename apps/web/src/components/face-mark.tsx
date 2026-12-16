const PATHS = { ok: "M5 12.5l4.5 4.5L19 7.5", bad: "M7 7l10 10M17 7L7 17" };

/** A face step's outcome over the camera: a green check or a red cross with a glow, big enough to catch from the corner of the eye. flash: gone after a second; otherwise it stays. */
export function FaceMark({ result, flash = false }: { result: "ok" | "bad"; flash?: boolean }) {
  return (
    <span className={`face-mark ${result}${flash ? " flash" : ""}`} aria-hidden="true">
      <svg viewBox="0 0 24 24">
        <path d={PATHS[result]} />
      </svg>
    </span>
  );
}
