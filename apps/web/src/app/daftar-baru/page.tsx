"use client";

import { useTranslations } from "next-intl";
import { useCallback, useEffect, useState, useSyncExternalStore } from "react";

import { ButtonIcon } from "@/components/button-icon";
import { useModal } from "@/components/modal";
import { Notice, type NoticeText, ok } from "@/components/notice";
import { Shell } from "@/components/shell";
import { mayDo } from "@/components/may-open";
import { browserClock } from "@/lib/clock";
import { useReasonText } from "@/lib/reasons";
import { useMe } from "@/lib/use-switches";

import { FlowDialogs } from "./_parts/dialogs";
import { DriverStep } from "./_parts/driver-step";
import {
  type Dialog,
  doneSteps,
  type FlowNotice,
  openStep,
  type Picks,
  plateAsked,
  type Step,
  STEPS,
  useFlowData,
  usePicks,
} from "./_parts/flow";
import { loadFlow, NEW_FLOW, saveFlow, started } from "./_parts/saved-flow";
import { CompanyStep, DocumentStep, FlowNav, Stepper, Summary, VehicleStep } from "./_parts/steps";

interface StepBodyProps {
  step: Step;
  p: Picks;
  data: ReturnType<typeof useFlowData>;
  open: (d: Dialog) => void;
  setNotice: FlowNotice;
  onError: (e: unknown) => void;
}

/** The open step's own content. */
function StepBody({ step, p, data, open, setNotice, onError }: StepBodyProps) {
  const t = useTranslations("registerFlow");
  const me = useMe();
  if (step === "company") return <CompanyStep companies={data.companies} p={p} open={open} />;
  if (step === "vehicle") return <VehicleStep vehicles={data.vehicles} p={p} open={open} />;
  if (step === "summary") return <Summary p={p} />;
  if (step === "document") {
    const allowed = me !== null && mayDo(me, "dokumen", "buat_manual"); // off with doc_check, as on Dokumen
    return <DocumentStep p={p} open={open} allowed={allowed} />;
  }
  if (!p.company) return null;
  return (
    <DriverStep
      company={p.company}
      crews={data.crews}
      picked={p.crew}
      onPick={p.setCrew}
      driver={p.driver}
      setDriver={p.setDriver}
      onSaved={async (c) => {
        p.setCrew(c);
        setNotice(ok(t("driverSaved", { name: c.name })));
        await data.reload();
      }}
      onError={onError}
    />
  );
}

/** The flow as this tab last held it, and each change kept: another page may be opened halfway. */
function useKeptFlow() {
  const [saved] = useState(
    () => loadFlow(sessionStorage, plateAsked(), browserClock.now().getTime()) ?? NEW_FLOW,
  );
  const p = usePicks(saved);
  const [step, setStep] = useState<Step>(STEPS.find((s) => s === saved.step) ?? "company");
  const { company, vehicle, crew, docs, driver } = p;
  const plate = plateAsked() || saved.plate;
  useEffect(
    () => saveFlow(sessionStorage, { step, company, vehicle, crew, docs, driver, plate }),
    [step, company, vehicle, crew, docs, driver, plate],
  );
  return { p, step: openStep(p, step), setStep };
}

/** Mulai dari awal, once something is filled in: asks first, then empties the flow (what was saved stays). */
function StartOver({ p, onReset }: { p: Picks; onReset: () => void }) {
  const t = useTranslations("registerFlow");
  const { confirm, modal } = useModal();
  if (!started(p)) return null;
  const ask = async () => {
    const yes = await confirm({
      title: t("restartTitle"),
      message: t("restartHint"),
      confirmLabel: t("restart"),
      danger: true,
    });
    if (yes) onReset();
  };
  return (
    <>
      <button type="button" onClick={() => void ask()}>
        <ButtonIcon name="refresh" />
        {t("restart")}
      </button>
      {modal}
    </>
  );
}

/** Daftar Baru: agent or transporter, truck with its RFID tag, driver with Face ID, then SPA/LO (optional), in one flow; only while the cloud's Daftar dari tablet is on. */
function RegisterFlow() {
  const t = useTranslations("registerFlow");
  const { errorNotice } = useReasonText();
  const [notice, setNotice] = useState<NoticeText>(null);
  const onError = useCallback((e: unknown) => setNotice(errorNotice(e)), [errorNotice]);
  const { p, step, setStep } = useKeptFlow();
  const data = useFlowData(onError, p.refresh);
  const [dialog, setDialog] = useState<Dialog>(null);
  const go = (s: Step) => {
    setNotice(null);
    setStep(s);
  };
  const restart = () => {
    p.clear();
    go("company");
  };
  const shared = { p, setNotice, onError };
  return (
    <>
      <Stepper step={step} onStep={go} done={doneSteps(p, step)} />
      <Notice text={notice} />
      <section className="panel flow-body">
        <div className="panel-head">
          <h2>{t(`steps.${step}`)}</h2>
          {step !== "summary" && <StartOver p={p} onReset={restart} />}
        </div>
        <p className="muted">{t(`hints.${step}`)}</p>
        <StepBody {...shared} step={step} data={data} open={setDialog} />
      </section>
      <FlowNav step={step} p={p} go={go} restart={restart} />
      <FlowDialogs
        {...shared}
        dialog={dialog}
        setDialog={setDialog}
        notice={notice}
        reload={data.reload}
      />
    </>
  );
}

const noSubscribe = () => () => undefined;

/** The flow in the app's frame; only in the browser, which holds what was filled in. */
export default function RegisterFlowPage() {
  const t = useTranslations("registerFlow");
  const inBrowser = useSyncExternalStore(
    noSubscribe,
    () => true,
    () => false,
  );
  return (
    <Shell view="register" title={t("title")} subtitle={t("subtitle")}>
      {inBrowser && <RegisterFlow />}
    </Shell>
  );
}
