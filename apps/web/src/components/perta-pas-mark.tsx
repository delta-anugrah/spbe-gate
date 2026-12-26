import { useTranslations } from "next-intl";

/** The PERTA PAS mark (the red and blue P), as in bpt's perta-pas-mark.svg. */
export function PertaPasMark() {
  return (
    <svg viewBox="0 -63 470 470" aria-hidden="true">
      <path
        fill="#e5262b"
        d="M133 10H378L458 150 375 292H245L222 333H127L183 238H312L358 153 312 66H100Z"
      />
      <path fill="#0455b5" d="M130 125H322L337 150 322 175H193L102 332H10Z" />
    </svg>
  );
}

/** A loading state: the PERTA PAS mark breathing in a turning ring, over "Memuat…" or what is loading. */
export function Loading({ text }: { text?: string }) {
  const t = useTranslations("loading");
  return (
    <div className="memuat" role="status">
      <span className="memuat-ring">
        <PertaPasMark />
      </span>
      <span>{text ?? t("text")}</span>
    </div>
  );
}
