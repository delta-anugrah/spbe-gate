import { useTranslations } from "next-intl";

import { ButtonIcon } from "./button-icon";

const LISTS = [
  {
    kind: "do",
    icon: "check",
    tips: ["self", "open", "straight", "light", "steady"],
    short: "shortDo",
  },
  {
    kind: "dont",
    icon: "close",
    tips: ["shake", "turn", "others", "backlight", "photo"],
    short: "shortDont",
  },
] as const;

/** What to do and what not to do while a face is taken or scanned, else it fails or is mistaken for another (Abel 2026-12-31); `short` is the Gate page's, one line each beside the camera. */
export function FaceTips({ short = false }: { short?: boolean }) {
  const t = useTranslations("faceTips");
  return (
    <div className={`face-tips${short ? " short" : ""}`}>
      {!short && <strong>{t("title")}</strong>}
      <div className="face-tips-lists">
        {LISTS.map((list) => (
          <section key={list.kind} className={list.kind}>
            {!short && <b>{t(list.kind)}</b>}
            <ul>
              {(short ? [list.short] : list.tips).map((tip) => (
                <li key={tip}>
                  <ButtonIcon name={list.icon} />
                  <span>{t(tip)}</span>
                </li>
              ))}
            </ul>
          </section>
        ))}
      </div>
    </div>
  );
}
