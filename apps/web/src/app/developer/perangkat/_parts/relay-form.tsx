"use client";

import { useTranslations } from "next-intl";
import { useState } from "react";

import { ButtonIcon } from "@/components/button-icon";
import { type NoticeText, ok } from "@/components/notice";
import { barrier, type BarrierPortal, relayDraft, relayInput } from "@/lib/barrier";
import { useSubmit } from "@/lib/use-submit";

interface RelayFormProps {
  r: BarrierPortal;
  name: string;
  onSaved: () => Promise<void>;
  onNotice: (n: NoticeText) => void;
  onError: (e: unknown) => void;
}

/** A portal's relay numbers, kept by the edge over config.yaml; one lower relay twice lowers both. */
function RelayForm({ r, name, onSaved, onNotice, onError }: RelayFormProps) {
  const t = useTranslations("barriers");
  const [draft, setDraft] = useState(() => relayDraft(r));
  const { saving, submit } = useSubmit(onError);
  const input = relayInput(draft);
  const field = (part: "up" | "down", i: number) => {
    const label = `${r.coils.length > 1 ? `${t(i === 0 ? "left" : "right")} ` : ""}${t(part)}`;
    return (
      <label key={`${part}${i}`}>
        {label}
        <input
          name={`${part}${i}`}
          inputMode="numeric"
          aria-label={label}
          value={draft[part][i]}
          onChange={(e) => {
            const next = [...draft[part]];
            next[i] = e.target.value;
            setDraft({ ...draft, [part]: next });
          }}
        />
      </label>
    );
  };
  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        if (!input) return;
        void submit(async () => {
          await barrier.setRelays(r.lane, input);
          onNotice(ok(t("relaySaved", { name })));
          await onSaved();
        });
      }}
    >
      <strong>{t("relayTitle", { name })}</strong>
      {r.coils.map((_, i) => [field("up", i), field("down", i)])}
      <button type="submit" className="primary" disabled={saving || !input}>
        <ButtonIcon name="check" />
        {saving ? t("relaySaving") : t("relaySave")}
      </button>
      {!input && <span className="muted">{t("relayInvalid")}</span>}
    </form>
  );
}

interface RelayFormsProps {
  rows: { r: BarrierPortal; name: string }[]; // the Palang table's rows and their names
  reload: () => Promise<void>;
  onNotice: (n: NoticeText) => void;
  onError: (e: unknown) => void;
}

/** One relay form per portal that drives a real relay board (none on a sim module). */
export function RelayForms({ rows, reload, onNotice, onError }: RelayFormsProps) {
  const t = useTranslations("barriers");
  const real = rows.filter(({ r }) => r.driver !== "sim");
  if (real.length === 0) return null;
  return (
    <section>
      <h3>{t("relaysTitle")}</h3>
      <p className="muted">{t("relaysHint")}</p>
      {real.map(({ r, name }) => (
        <RelayForm
          key={`${r.lane}|${r.coils.join(",")}|${r.close_coils.join(",")}`}
          r={r}
          name={name}
          onSaved={reload}
          onNotice={onNotice}
          onError={onError}
        />
      ))}
    </section>
  );
}
