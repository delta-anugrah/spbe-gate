"use client";

import { useTranslations } from "next-intl";
import { useState } from "react";

import { NumberInput } from "@/components/inputs";
import { useModal } from "@/components/modal";
import { edge, type Reading, type Visit } from "@/lib/api";
import { NUM, timeOf } from "@/lib/format";
import { useReasonText } from "@/lib/reasons";

const LEVEL_MAX = 100;

type Phase = Reading["phase"];
type Values = [string, string, string]; // level %, pressure kg/cm², temperature °C

interface UnloadingProps {
  visit: Visit;
  onSaved: (v: Visit, what: string) => Promise<void>;
  onNotice: (text: string) => void;
}

function Readings({ visit }: { visit: Visit }) {
  const t = useTranslations("process");
  if (visit.unloading.length === 0) return null;
  return (
    <dl className="kv">
      {visit.unloading.map((r) => (
        <div key={r.phase} className="kv-row">
          <dt>{t(`phase.${r.phase}`)}</dt>
          <dd>
            {t("reading", {
              level: NUM.format(r.level_pct),
              pressure: NUM.format(r.pressure_kgcm2),
              temp: NUM.format(r.temp_c),
            })}{" "}
            <span className="muted">{timeOf(r.ts)}</span>
          </dd>
        </div>
      ))}
    </dl>
  );
}

function ReadingFields({
  values: [level, pressure, temp],
  set,
}: {
  values: Values;
  set: (k: number, value: string) => void;
}) {
  const t = useTranslations("process");
  return (
    <>
      <label className="field">
        <span className="label">{t("level")}</span>
        <NumberInput
          name="level_pct"
          min="0"
          max={LEVEL_MAX}
          required
          value={level}
          onValue={(x) => set(0, x)}
        />
      </label>
      <div className="row">
        <label className="field">
          <span className="label">{t("pressure")}</span>
          <NumberInput
            name="pressure_kgcm2"
            min="0"
            required
            value={pressure}
            onValue={(x) => set(1, x)}
          />
        </label>
        <label className="field">
          <span className="label">{t("temp")}</span>
          <NumberInput name="temp_c" required value={temp} onValue={(x) => set(1 + 1, x)} />
        </label>
      </div>
    </>
  );
}

/** Save one phase's readings after a confirmation (they cannot be changed afterwards). */
function useSaveReading({ visit, onSaved, onNotice }: UnloadingProps) {
  const t = useTranslations("process");
  const { errorText } = useReasonText();
  const { confirm, modal } = useModal();

  async function save(phase: Phase, [level_pct, pressure_kgcm2, temp_c]: [number, number, number]) {
    const shown = {
      level: NUM.format(level_pct),
      pressure: NUM.format(pressure_kgcm2),
      temp: NUM.format(temp_c),
    };
    const title = t("confirmReading", { phase: t(`phaseLower.${phase}`) });
    if (
      !(await confirm({
        title,
        message: t("readingSummary", shown),
        confirmLabel: t("saveConfirm"),
      }))
    )
      return;
    try {
      await onSaved(
        await edge.recordUnloading(visit.id, { phase, level_pct, pressure_kgcm2, temp_c }),
        t(`phase.${phase}`),
      );
    } catch (err) {
      onNotice(errorText(err));
    }
  }

  return { save, modal };
}

/** A skid tank's unloading: the START reading, then the END one, each saved once. */
export function Unloading(props: UnloadingProps) {
  const t = useTranslations("process");
  const { save, modal } = useSaveReading(props);
  const [values, setValues] = useState<Values>(["", "", ""]);
  const done = props.visit.unloading.length;
  const phase: Phase | null = done === 0 ? "START" : done === 1 ? "END" : null;
  const numbers = values.map(Number) as [number, number, number];
  const ready =
    values.every((x) => x.trim() !== "") &&
    numbers.every(Number.isFinite) &&
    numbers[0] >= 0 &&
    numbers[0] <= LEVEL_MAX;
  const set = (k: number, value: string) =>
    setValues((vs) => vs.map((x, i) => (i === k ? value : x)) as Values);
  return (
    <>
      <Readings visit={props.visit} />
      {phase ? (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            void save(phase, numbers);
          }}
        >
          <strong>{t(`phase.${phase}`)}</strong>
          <ReadingFields values={values} set={set} />
          <button type="submit" className="primary" disabled={!ready}>
            {t("saveReading", { phase: t(`phaseLower.${phase}`) })}
          </button>
        </form>
      ) : (
        <p className="tag ok">{t("unloadComplete")}</p>
      )}
      {modal}
    </>
  );
}
