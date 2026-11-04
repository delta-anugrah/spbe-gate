"use client";

import { useTranslations } from "next-intl";

import { ExpiryTag } from "@/components/expiry-tag";
import type { Crew, CrewLicense } from "@/lib/api";

import { type CrewActions, useCrewActions } from "./crew-actions";

const INITIALS = 2;

function initials(name: string): string {
  return name
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, INITIALS)
    .map((w) => w.charAt(0).toUpperCase())
    .join("");
}

interface ButtonsProps {
  crew: Crew;
  lane: string | null;
  actions: CrewActions;
  onEditLicense: (crew: Crew) => void;
}

function CrewButtons({ crew, lane, actions, onEditLicense }: ButtonsProps) {
  const t = useTranslations("register");
  const idle = actions.busy === null;
  const enrollLabel = crew.templates > 0 ? t("reenroll") : t("enroll");
  return (
    <div className="acts">
      <button
        className="primary"
        disabled={!crew.consent || !lane || !idle}
        onClick={() => lane && void actions.enroll(crew, lane)}
      >
        {actions.busy === crew.id ? t("processing") : enrollLabel}
      </button>
      {crew.templates > 0 && (
        <button className="danger" disabled={!idle} onClick={() => void actions.removeFace(crew)}>
          {t("removeFace")}
        </button>
      )}
      <button disabled={!idle} onClick={() => void actions.toggleConsent(crew)}>
        {crew.consent ? t("revoke") : t("grant")}
      </button>
      <button disabled={!idle} onClick={() => onEditLicense(crew)}>
        {t("editLicense")}
      </button>
      <button className="danger" disabled={!idle} onClick={() => void actions.removeCrew(crew)}>
        {t("removeCrew")}
      </button>
    </div>
  );
}

function CrewCard(props: ButtonsProps & { license: CrewLicense | undefined }) {
  const { crew, license } = props;
  const t = useTranslations("register");
  const role = useTranslations("role");
  return (
    <div className="crew">
      <span className="avatar">{initials(crew.name)}</span>
      <div className="who">
        <strong>{crew.name}</strong>
        <span>
          {t("crewLine", { code: crew.code, role: role(crew.role), company: crew.company_name })}
        </span>
        <div className="tags">
          <span className={`tag ${crew.consent ? "ok" : "warn"}`}>
            {crew.consent ? t("consentOk") : t("consentMissing")}
          </span>
          <span className={`tag ${crew.templates > 0 ? "ok" : "bad"}`}>
            {crew.templates > 0 ? t("templates", { count: crew.templates }) : t("noFace")}
          </span>
          <ExpiryTag
            until={license?.license_valid_until ?? null}
            missing={t("noLicense")}
            valid={(day) => t("licenseValid", { day })}
            expired={(day) => t("licenseExpired", { day })}
          />
        </div>
      </div>
      <CrewButtons {...props} />
    </div>
  );
}

interface CrewListProps {
  crews: Crew[];
  licenses: CrewLicense[];
  lane: string | null;
  reload: () => Promise<void>;
  onNotice: (text: string | null) => void;
  onEditLicense: (crew: Crew) => void;
}

/** The registered crews: register the face again, delete it, give or revoke consent, the SIM, delete the crew. */
export function CrewList({
  crews,
  licenses,
  lane,
  reload,
  onNotice,
  onEditLicense,
}: CrewListProps) {
  const t = useTranslations("register");
  const actions = useCrewActions(reload, onNotice);
  const byCrew = new Map(licenses.map((l) => [l.id, l]));
  const summary = {
    crews: crews.length,
    faces: crews.filter((c) => c.templates > 0).length,
    consents: crews.filter((c) => c.consent).length,
  };
  return (
    <section className="panel">
      <div className="panel-head">
        <h2>{t("listTitle")}</h2>
        <span className="muted">{t("listSummary", summary)}</span>
      </div>
      {crews.length === 0 && <p className="muted">{t("empty")}</p>}
      <div className="crews wide">
        {crews.map((crew) => (
          <CrewCard
            key={crew.id}
            crew={crew}
            lane={lane}
            actions={actions}
            onEditLicense={onEditLicense}
            license={byCrew.get(crew.id)}
          />
        ))}
      </div>
      {actions.modal}
    </section>
  );
}
