"use client";

import { useTranslations } from "next-intl";
import { useState } from "react";

import { ButtonIcon } from "@/components/button-icon";
import { NumberInput, TextInput } from "@/components/inputs";
import { rfid } from "@/lib/rfid";
import { useSubmit } from "@/lib/use-submit";

const EPC = /^[0-9A-F]{8,64}$/; // the edge's rule too (api/rfid.py)

/** A tag held up to a simulated reader: to try a desk or a lane without the device. */
export function SimTag({ code, onError }: { code: string; onError: (e: unknown) => void }) {
  const t = useTranslations("rfidReaders");
  const [epc, setEpc] = useState("");
  const [antenna, setAntenna] = useState("1");
  const { saving, submit } = useSubmit(onError);
  const tag = epc.trim().toUpperCase();
  const send = () => submit(() => rfid.simTag(code, tag, Number(antenna)));
  return (
    <span className="row-tools" aria-label={t("simTitle")}>
      <TextInput aria-label={t("simEpc")} placeholder={t("simEpc")} value={epc} onValue={setEpc} />
      <NumberInput aria-label={t("antenna")} value={antenna} onValue={setAntenna} />
      <button disabled={saving || !EPC.test(tag)} onClick={() => void send()}>
        <ButtonIcon name="tag" />
        {t("simSend")}
      </button>
    </span>
  );
}
