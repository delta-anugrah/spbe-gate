import { useTranslations } from "next-intl";

const TIPS = ["steady", "straight", "alone", "light"] as const;

/** How to hold the tablet and stand, read before a scan: what makes a face photo fail (Abel 2026-12-30). */
export function FaceTips() {
  const t = useTranslations("faceTips");
  return (
    <div className="face-tips">
      <strong>{t("title")}</strong>
      <ul>
        {TIPS.map((tip) => (
          <li key={tip}>{t(tip)}</li>
        ))}
      </ul>
    </div>
  );
}
