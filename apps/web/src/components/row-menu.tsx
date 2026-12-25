"use client";

import { useTranslations } from "next-intl";
import { useId } from "react";

import { ButtonIcon, type IconName } from "./button-icon";

export interface MenuItem {
  label: string;
  icon: IconName;
  onSelect: () => void;
  danger?: boolean; // it deletes or revokes something: red
  disabled?: boolean;
}

/** A table row's actions behind one ⋯ button: the platform's popover, closed by a choice, Esc or a click elsewhere. */
export function RowMenu({
  name,
  items,
  disabled = false,
}: {
  name: string; // what the row is, for screen readers: "Aksi untuk B 9123 KXA"
  items: MenuItem[];
  disabled?: boolean;
}) {
  const t = useTranslations("table");
  const id = useId();
  return (
    <>
      <button
        type="button"
        className="row-menu-button"
        popoverTarget={id}
        aria-label={t("actions", { name })}
        title={t("actions", { name })}
        disabled={disabled}
      >
        <svg className="icon" viewBox="0 0 24 24" aria-hidden="true">
          <path d="M5 12h.01M12 12h.01M19 12h.01" />
        </svg>
      </button>
      <div id={id} popover="auto" className="row-menu">
        {items.map((item) => (
          <button
            key={item.label}
            type="button"
            className={item.danger ? "danger" : undefined}
            disabled={item.disabled}
            popoverTarget={id}
            popoverTargetAction="hide"
            onClick={item.onSelect}
          >
            <ButtonIcon name={item.icon} />
            {item.label}
          </button>
        ))}
      </div>
    </>
  );
}
