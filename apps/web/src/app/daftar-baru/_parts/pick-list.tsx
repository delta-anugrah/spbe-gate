"use client";

import { useTranslations } from "next-intl";
import { useState } from "react";

import { ButtonIcon } from "@/components/button-icon";

import { fold } from "./same-name";

export interface PickItem {
  id: string;
  title: string;
  detail: string;
}

interface PickListProps {
  items: PickItem[];
  picked: string | null;
  onPick: (id: string) => void;
  onAdd: () => void;
  addLabel: string;
}

/** A step's search box over the rows already known, one big Pilih per row, and Tambah baru for one that is missing. */
export function PickList({ items, picked, onPick, onAdd, addLabel }: PickListProps) {
  const t = useTranslations("registerFlow");
  const [query, setQuery] = useState("");
  const q = fold(query);
  const shown = items.filter((i) => q === "" || fold(`${i.title} ${i.detail}`).includes(q));
  return (
    <div className="flow-pick">
      <div className="flow-pick-head">
        <label className="table-search">
          <ButtonIcon name="search" />
          <input
            type="search"
            name="cari"
            autoComplete="off"
            placeholder={t("search")}
            aria-label={t("search")}
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
        </label>
        <button type="button" className="primary" onClick={onAdd}>
          <ButtonIcon name="plus" />
          {addLabel}
        </button>
      </div>
      {shown.length === 0 ? (
        <p className="hint">{t(items.length === 0 ? "empty" : "notFound")}</p>
      ) : (
        <ul className="tag-picks">
          {shown.map((i) => {
            const on = i.id === picked;
            return (
              <li key={i.id} className={on ? "on" : undefined}>
                <span>
                  <span className="epc">{i.title}</span>
                  <small>{i.detail}</small>
                </span>
                <button type="button" aria-pressed={on} onClick={() => onPick(i.id)}>
                  <ButtonIcon name="check" />
                  {on ? t("picked") : t("pick")}
                </button>
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}
