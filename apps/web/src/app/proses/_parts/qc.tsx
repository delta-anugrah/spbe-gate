"use client";

import { useTranslations } from "next-intl";
import { useState } from "react";

import { ButtonIcon } from "@/components/button-icon";
import { NumberInput, TextInput } from "@/components/inputs";
import { useModal } from "@/components/modal";
import { SignaturePad } from "@/components/signature-pad";
import { edge, type QcSample, type Visit } from "@/lib/api";
import { NUM, timeOf } from "@/lib/format";
import { useReasonText } from "@/lib/reasons";
import type { NoticeText } from "@/components/notice";

const WEIGHT_MAX = 100;
const AGENT_MIN = 2;

type Row = { weight: string; leak_ok: boolean };

interface QcProps {
  visit: Visit;
  onSaved: (v: Visit, what: string) => Promise<void>;
  onNotice: (text: NoticeText) => void;
}

function QcSummary({ qc }: { qc: NonNullable<Visit["qc"]> }) {
  const t = useTranslations("process");
  return (
    <dl className="kv">
      <dt>{t("samples")}</dt>
      <dd className="tags">
        {qc.samples.map((x, k) => (
          <span key={k} className={`tag ${x.leak_ok ? "ok" : "bad"}`}>
            {t("sampleTag", {
              weight: NUM.format(x.weight_kg),
              leak: x.leak_ok ? t("leakOk") : t("leakBad"),
            })}
          </span>
        ))}
      </dd>
      <dt>{t("agent")}</dt>
      <dd>{qc.agent_rep_name}</dd>
      <dt>{t("recordedAt")}</dt>
      <dd>{t("recordedTime", { time: timeOf(qc.at) })}</dd>
    </dl>
  );
}

function SampleRows({ rows, setRows }: { rows: Row[]; setRows: (rows: Row[]) => void }) {
  const t = useTranslations("process");
  const set = (k: number, row: Partial<Row>) =>
    setRows(rows.map((r, i) => (i === k ? { ...r, ...row } : r)));
  return (
    <>
      {rows.map((r, k) => (
        <div key={k} className="sample">
          <NumberInput
            name={`weight_${k}`}
            min="0"
            max={WEIGHT_MAX}
            placeholder={t("weightPlaceholder")}
            aria-label={t("weightLabel", { n: k + 1 })}
            value={r.weight}
            onValue={(weight) => set(k, { weight })}
          />
          <label className="check">
            <input
              type="checkbox"
              name={`leak_ok_${k}`}
              checked={r.leak_ok}
              onChange={(e) => set(k, { leak_ok: e.target.checked })}
            />
            <span>{t("noLeak")}</span>
          </label>
          <button
            type="button"
            disabled={rows.length === 1}
            onClick={() => setRows(rows.filter((_, i) => i !== k))}
          >
            <ButtonIcon name="trash" />
            {t("removeSample")}
          </button>
        </div>
      ))}
      <button type="button" onClick={() => setRows([...rows, { weight: "", leak_ok: true }])}>
        <ButtonIcon name="plus" />
        {t("addSample")}
      </button>
    </>
  );
}

function AgentFields({
  agent,
  setAgent,
  setSignature,
}: {
  agent: string;
  setAgent: (v: string) => void;
  setSignature: (png: string | null) => void;
}) {
  const t = useTranslations("process");
  return (
    <>
      <label className="field">
        <span className="label">{t("agentName")}</span>
        <TextInput
          name="agent_rep_name"
          autoComplete="name"
          required
          minLength={AGENT_MIN}
          value={agent}
          onValue={setAgent}
        />
      </label>
      <span className="label">{t("signature")}</span>
      <SignaturePad label={t("signature")} onChange={setSignature} />
    </>
  );
}

/** Save the QC sampling after a confirmation (it cannot be changed afterwards). */
function useSaveQc({ visit, onSaved, onNotice }: QcProps) {
  const t = useTranslations("process");
  const { errorText } = useReasonText();
  const { confirm, modal } = useModal();

  async function save(samples: QcSample[], agent: string, png: string) {
    const leaks = samples.filter((x) => !x.leak_ok).length;
    const summary = {
      count: samples.length,
      leaks: leaks ? t("qcLeaks", { count: leaks }) : "",
      agent,
    };
    if (
      !(await confirm({
        title: t("confirmQc"),
        message: t("qcSummary", summary),
        confirmLabel: t("saveConfirm"),
      }))
    )
      return;
    try {
      await onSaved(
        await edge.recordQc(visit.id, { samples, agent_rep_name: agent, signature_png: png }),
        t("qcSaved"),
      );
    } catch (err) {
      onNotice(errorText(err));
    }
  }

  return { save, modal };
}

const sampleOk = (x: QcSample): boolean =>
  Number.isFinite(x.weight_kg) && x.weight_kg > 0 && x.weight_kg <= WEIGHT_MAX;

/** An agent truck's QC sampling: weighed cylinders, the leak test, the agent's name and signature. */
export function Qc(props: QcProps) {
  const t = useTranslations("process");
  const { save, modal } = useSaveQc(props);
  const [rows, setRows] = useState<Row[]>([{ weight: "", leak_ok: true }]);
  const [agent, setAgent] = useState("");
  const [signature, setSignature] = useState<string | null>(null);
  if (props.visit.qc) return <QcSummary qc={props.visit.qc} />;
  const samples: QcSample[] = rows.map((r) => ({
    weight_kg: Number(r.weight),
    leak_ok: r.leak_ok,
  }));
  const ready =
    rows.every((r) => r.weight.trim() !== "") &&
    samples.every(sampleOk) &&
    agent.trim().length >= AGENT_MIN &&
    signature !== null;
  return (
    <>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          if (signature) void save(samples, agent.trim(), signature);
        }}
      >
        <strong>{t("samplesTitle")}</strong>
        <SampleRows rows={rows} setRows={setRows} />
        <AgentFields agent={agent} setAgent={setAgent} setSignature={setSignature} />
        <button type="submit" className="primary" disabled={!ready}>
          <ButtonIcon name="check" />
          {t("saveQc")}
        </button>
      </form>
      {modal}
    </>
  );
}
