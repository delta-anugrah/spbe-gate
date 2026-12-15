"use client";

import { useTranslations } from "next-intl";
import { useState } from "react";

import { TextInput } from "@/components/inputs";
import type { Vehicle } from "@/lib/api";
import { ownerOf } from "@/lib/rfid";

import { TagOwner } from "./tag-action";

/** A tag's code, typed or sent by a desk reader in keyboard mode, and the vehicle it is on. */
export function TagLookup({ vehicles }: { vehicles: Vehicle[] }) {
  const t = useTranslations("rfidTags");
  const [code, setCode] = useState("");
  const epc = code.trim().toUpperCase();
  const owner = epc ? ownerOf(vehicles, epc) : undefined;
  return (
    <section className="panel">
      <div className="panel-head">
        <h2>{t("lookupTitle")}</h2>
      </div>
      <p className="hint">{t("lookupHint")}</p>
      <label className="field">
        <span className="label">{t("lookupLabel")}</span>
        <TextInput name="epc" className="epc" value={code} onValue={setCode} spellCheck={false} />
      </label>
      {epc && (
        <p className="lookup-result" role="status">
          {owner ? (
            <TagOwner vehicle={owner} />
          ) : (
            <span className="muted">{t("notRegistered")}</span>
          )}
        </p>
      )}
    </section>
  );
}
