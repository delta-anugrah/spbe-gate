"use client";

import { useTranslations } from "next-intl";
import { useEffect, useState } from "react";

import { type ActorRole, type Holder, matching, sop } from "@/lib/sop";

interface ActorPickerProps {
  role: ActorRole;
  code: string;
  onPick: (code: string) => void;
}

/** Who may act as `role`, from the server; null while loading or when it fails. */
function useHolders(role: ActorRole): Holder[] | null {
  const [all, setAll] = useState<Holder[] | null>(null);
  useEffect(() => {
    let live = true;
    // no list (offline, refused): the code is typed by hand as before
    void sop.holders(role).then(
      (list) => live && setAll(list),
      () => undefined,
    );
    return () => {
      live = false;
    };
  }, [role]);
  return all;
}

/** A pill per staff who may act as the step's role, and a search over them; a pill fills the code, so only the PIN is left to type. */
export function ActorPicker({ role, code, onPick }: ActorPickerProps) {
  const t = useTranslations("sop");
  const all = useHolders(role);
  const roles = useTranslations("staffPage.extraRole");
  const [query, setQuery] = useState("");
  if (all === null) return null;
  // nobody holds the role yet: say so, else the step looks like it has no picker
  if (all.length === 0)
    return <p className="field muted">{t("pickEmpty", { role: roles(role) })}</p>;
  const shown = matching(all, query);
  const picked = code.trim().toUpperCase();
  return (
    <div className="field actor-picker">
      <span className="label">{t("pickTitle")}</span>
      <label className="table-search">
        <svg className="icon" viewBox="0 0 24 24" aria-hidden="true">
          <circle cx="11" cy="11" r="7" />
          <path d="M20 20l-4-4" />
        </svg>
        <input
          type="search"
          name="who"
          autoComplete="off"
          placeholder={t("pickSearch")}
          aria-label={t("pickSearch")}
          value={query}
          onChange={(e) => setQuery(e.target.value)}
        />
      </label>
      <div className="choices" role="group" aria-label={t("pickTitle")}>
        {shown.map((h) => (
          <button
            key={h.code}
            type="button"
            aria-pressed={h.code === picked}
            onClick={() => onPick(h.code)}
          >
            {h.name} · {h.code}
          </button>
        ))}
      </div>
      {shown.length === 0 && <p className="muted">{t("pickNone")}</p>}
    </div>
  );
}
