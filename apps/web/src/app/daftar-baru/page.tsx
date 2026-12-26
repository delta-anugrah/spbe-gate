"use client";

import { useTranslations } from "next-intl";
import { useCallback, useState } from "react";

import { Notice, type NoticeText, ok } from "@/components/notice";
import { Shell } from "@/components/shell";
import { mayDo } from "@/components/may-open";
import { useReasonText } from "@/lib/reasons";
import { useMe } from "@/lib/use-switches";

import { FlowDialogs } from "./_parts/dialogs";
import { DriverStep } from "./_parts/driver-step";
import {
  type Dialog,
  doneSteps,
  type FlowNotice,
  type Picks,
  type Step,
  useFlowData,
  usePicks,
} from "./_parts/flow";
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
      onSaved={async (c) => {
        p.setCrew(c);
        setNotice(ok(t("driverSaved", { name: c.name })));
        await data.reload();
      }}
      onError={onError}
    />
  );
}

/** Daftar Baru: agent or transporter, truck with its RFID tag, driver with Face ID, then SPA/LO (optional), in one flow; only while the cloud's Daftar dari tablet is on. */
export default function RegisterFlowPage() {
  const t = useTranslations("registerFlow");
  const { errorNotice } = useReasonText();
  const [notice, setNotice] = useState<NoticeText>(null);
  const onError = useCallback((e: unknown) => setNotice(errorNotice(e)), [errorNotice]);
  const data = useFlowData(onError);
  const p = usePicks();
  const [step, setStep] = useState<Step>("company");
  const [dialog, setDialog] = useState<Dialog>(null);
  const go = (s: Step) => {
    setNotice(null);
    setStep(s);
  };
  const shared = { p, setNotice, onError };
  return (
    <Shell view="register" title={t("title")} subtitle={t("subtitle")}>
      <Stepper step={step} onStep={go} done={doneSteps(p, step)} />
      <Notice text={notice} />
      <section className="panel flow-body">
        <div className="panel-head">
          <h2>{t(`steps.${step}`)}</h2>
        </div>
        <p className="muted">{t(`hints.${step}`)}</p>
        <StepBody {...shared} step={step} data={data} open={setDialog} />
      </section>
      <FlowNav
        step={step}
        p={p}
        go={go}
        restart={() => {
          p.clear();
          go("company");
        }}
      />
      <FlowDialogs
        {...shared}
        dialog={dialog}
        setDialog={setDialog}
        notice={notice}
        reload={data.reload}
      />
    </Shell>
  );
}
