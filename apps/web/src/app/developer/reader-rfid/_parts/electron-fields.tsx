"use client";

import { useFormatter, useTranslations } from "next-intl";
import type { ReactNode } from "react";

import { EnabledCheck } from "@/components/device-form";
import { NumberInput, Select } from "@/components/inputs";
import { channelMhz, ELECTRON_LIMITS, type ReaderForm } from "@/lib/rfid";

const CHANNELS = Array.from({ length: ELECTRON_LIMITS.channelMax + 1 }, (_, ch) => ch);
const POWERS = Array.from({ length: ELECTRON_LIMITS.powerMax + 1 }, (_, p) => p).reverse();

type Set = (patch: Partial<ReaderForm>) => void;

function Field({ label, children }: { label: string; children: ReactNode }) {
  return (
    <label className="field">
      <span className="label">{label}</span>
      {children}
    </label>
  );
}

/** A frequency channel pick, each shown in MHz (920,125 .. 922,875). */
function ChannelPick(props: { label: string; value: string; onValue: (v: string) => void }) {
  const t = useTranslations("rfidReaders.electron");
  const format = useFormatter();
  return (
    <Field label={props.label}>
      <Select value={props.value} onValue={props.onValue}>
        {CHANNELS.map((ch) => (
          <option key={ch} value={String(ch)}>
            {t("mhz", { mhz: format.number(channelMhz(ch), { minimumFractionDigits: 3 }) })}
          </option>
        ))}
      </Select>
    </Field>
  );
}

/** Fixed or hopping, or why the pair will not save. */
function FreqNote({ form }: { form: ReaderForm }) {
  const t = useTranslations("rfidReaders.electron");
  const [min, max] = [Number(form.freq_min_ch), Number(form.freq_max_ch)];
  if (min > max) return <p role="alert">{t("freqReversed")}</p>;
  return <p className="hint">{min === max ? t("fixed") : t("hopping")}</p>;
}

/** What only an Electron reader applies, sent to it on every connect: power, beep, frequencies, scan time, and the seconds the strength % looks back. */
export function ElectronFields({ form, set }: { form: ReaderForm; set: Set }) {
  const t = useTranslations("rfidReaders.electron");
  return (
    <fieldset className="antennas">
      <legend>{t("title")}</legend>
      <Field label={t("power")}>
        <Select value={form.power_dbm} onValue={(power_dbm) => set({ power_dbm })}>
          {POWERS.map((p) => (
            <option key={p} value={String(p)}>
              {p}
            </option>
          ))}
        </Select>
      </Field>
      <EnabledCheck label={t("beep")} checked={form.beep} onChange={(beep) => set({ beep })} />
      <ChannelPick
        label={t("freqMin")}
        value={form.freq_min_ch}
        onValue={(freq_min_ch) => set({ freq_min_ch })}
      />
      <ChannelPick
        label={t("freqMax")}
        value={form.freq_max_ch}
        onValue={(freq_max_ch) => set({ freq_max_ch })}
      />
      <FreqNote form={form} />
      <Field label={t("scan")}>
        <NumberInput value={form.scan_s} onValue={(scan_s) => set({ scan_s })} />
      </Field>
      <Field label={t("window")}>
        <NumberInput
          value={form.strength_window_s}
          onValue={(strength_window_s) => set({ strength_window_s })}
        />
      </Field>
      <p className="hint">{t("hint")}</p>
    </fieldset>
  );
}
