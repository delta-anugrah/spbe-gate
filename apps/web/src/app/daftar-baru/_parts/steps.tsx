"use client";

import { useTranslations } from "next-intl";

import { ButtonIcon } from "@/components/button-icon";
import type { Company, Vehicle } from "@/lib/api";
import { activeTags, MAX_TAGS } from "@/lib/rfid";

import { activeTag, canGoOn, type Dialog, type Picks, STEPS, type Step, stepBy } from "./flow";
import { PickList } from "./pick-list";

const GATE = "/mulai"; // the gate this staff may open

type OpenDialog = (d: Dialog) => void;

export function Stepper({
  step,
  onStep,
  done,
}: {
  step: Step;
  onStep: (s: Step) => void;
  done: Set<Step>;
}) {
  const t = useTranslations("registerFlow");
  const tone = (s: Step) => (s === step ? "on" : done.has(s) ? "done" : undefined);
  return (
    <ol className="flow-steps">
      {STEPS.map((s, i) => (
        <li key={s} className={tone(s)}>
          <button
            type="button"
            aria-current={s === step ? "step" : undefined}
            onClick={() => onStep(s)}
            disabled={!done.has(s) && s !== step}
          >
            <b>
              {done.has(s) && s !== step ? (
                <svg viewBox="0 0 24 24" aria-hidden="true">
                  <path d="M6 12.5l4 4 8-9" />
                </svg>
              ) : (
                i + 1
              )}
            </b>
            <span>{t(`short.${s}`)}</span>
          </button>
        </li>
      ))}
    </ol>
  );
}

/** Step 1: the agent or transporter, searched or made. */
export function CompanyStep({
  companies,
  p,
  open,
}: {
  companies: Company[];
  p: Picks;
  open: OpenDialog;
}) {
  const t = useTranslations("registerFlow");
  return (
    <PickList
      items={companies.map((c) => ({ id: c.code, title: c.name, detail: c.code }))}
      picked={p.company?.code ?? null}
      onPick={(code) => {
        const c = companies.find((x) => x.code === code);
        if (c) p.setCompany(c);
      }}
      onAdd={() => open("company")}
      addLabel={t("addCompany")}
    />
  );
}

/** Registers the vehicle's first or second tag; the old one stays active, so a full vehicle is told how to replace one. */
function TagButton({ vehicle, onClick }: { vehicle: Vehicle; onClick: () => void }) {
  const t = useTranslations("registerFlow");
  const tags = activeTags(vehicle).length;
  if (tags >= MAX_TAGS) return <p className="hint">{t("tagFull")}</p>;
  return (
    <button type="button" className="primary wide" onClick={onClick}>
      <ButtonIcon name="tag" />
      {t(tags > 0 ? "tagSecond" : "tagTap")}
    </button>
  );
}

/** Step 2: the company's truck, searched or made, then its RFID tag held to the desk reader. */
export function VehicleStep({
  vehicles,
  p,
  open,
}: {
  vehicles: Vehicle[];
  p: Picks;
  open: OpenDialog;
}) {
  const t = useTranslations("registerFlow");
  const own = vehicles.filter((v) => v.company_code === p.company?.code);
  return (
    <>
      <PickList
        items={own.map((v) => ({
          id: v.id,
          title: v.plate,
          detail: activeTag(v) ? t("tagSet") : t("tagMissing"),
        }))}
        picked={p.vehicle?.id ?? null}
        onPick={(id) => p.setVehicle(own.find((v) => v.id === id) ?? null)}
        onAdd={() => open("vehicle")}
        addLabel={t("addVehicle")}
      />
      {p.vehicle && <TagButton vehicle={p.vehicle} onClick={() => open("tag")} />}
    </>
  );
}

/** Step 4: SPA/LO made here (optional; off without dokumen's buat_manual). */
export function DocumentStep({
  p,
  open,
  allowed,
}: {
  p: Picks;
  open: OpenDialog;
  allowed: boolean;
}) {
  const t = useTranslations("registerFlow");
  return (
    <>
      {p.docs.map((d) => (
        <p key={d.id}>{t("docMade", { type: d.type, number: d.number })}</p>
      ))}
      {p.vehicle?.type === "OWNER" ? (
        <p className="hint">{t("docNotNeeded")}</p>
      ) : allowed ? (
        <button type="button" className="primary wide" onClick={() => open("document")}>
          <ButtonIcon name="plus" />
          {t("addDocument")}
        </button>
      ) : (
        <p className="hint">{t("docOff")}</p>
      )}
    </>
  );
}

/** Step 5: what was registered. */
export function Summary({ p }: { p: Picks }) {
  const t = useTranslations("registerFlow");
  const tag = activeTag(p.vehicle) ? t("tagSet") : t("tagMissing");
  const docs = p.docs.map((d) => `${d.type} ${d.number}`).join(", ");
  return (
    <dl className="flow-summary">
      <dt>{t("steps.company")}</dt>
      <dd>{p.company ? `${p.company.name} (${p.company.code})` : "-"}</dd>
      <dt>{t("steps.vehicle")}</dt>
      <dd>{p.vehicle ? `${p.vehicle.plate} · ${tag}` : "-"}</dd>
      <dt>{t("steps.driver")}</dt>
      <dd>{p.crew ? `${p.crew.name} (${p.crew.code})` : "-"}</dd>
      <dt>{t("steps.document")}</dt>
      <dd>{docs || t("docSkipped")}</dd>
    </dl>
  );
}

/** Kembali and Lanjut (Lewati on an empty document step, Kembali ke Gate and Daftar lagi at the end). */
export function FlowNav({
  step,
  p,
  go,
  restart,
}: {
  step: Step;
  p: Picks;
  go: (s: Step) => void;
  restart: () => void;
}) {
  const t = useTranslations("registerFlow");
  if (step === "summary")
    return (
      <div className="flow-nav">
        <a className="button wide" href={GATE}>
          <ButtonIcon name="back" />
          {t("toGate")}
        </a>
        <button type="button" className="primary wide" onClick={restart}>
          <ButtonIcon name="refresh" />
          {t("again")}
        </button>
      </div>
    );
  const label = step === "document" && p.docs.length === 0 ? t("skip") : t("next");
  return (
    <div className="flow-nav">
      {step !== "company" && (
        <button type="button" className="wide" onClick={() => go(stepBy(step, -1))}>
          <ButtonIcon name="back" />
          {t("back")}
        </button>
      )}
      <button
        type="button"
        className="primary wide"
        disabled={!canGoOn(p, step)}
        onClick={() => go(stepBy(step, 1))}
      >
        {label}
        <ButtonIcon name="next" />
      </button>
    </div>
  );
}
