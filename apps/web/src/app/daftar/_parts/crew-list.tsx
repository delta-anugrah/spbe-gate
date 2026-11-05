"use client";

import { useTranslations } from "next-intl";

import { DataTable } from "@/components/data-table";
import { ExpiryTag } from "@/components/expiry-tag";
import type { Crew, CrewLicense } from "@/lib/api";

import { type CrewActions, useCrewActions } from "./crew-actions";

const COLUMNS = ["code", "name", "role", "company", "consent", "face", "license"] as const;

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

function CrewRow(props: ButtonsProps & { license: CrewLicense | undefined }) {
  const { crew, license } = props;
  const t = useTranslations("register");
  const role = useTranslations("role");
  return (
    <tr>
      <td>
        <span className="epc">{crew.code}</span>
      </td>
      <td>
        <strong>{crew.name}</strong>
      </td>
      <td>{role(crew.role)}</td>
      <td>{crew.company_name}</td>
      <td>
        <span className={`tag ${crew.consent ? "ok" : "warn"}`}>
          {crew.consent ? t("consentOk") : t("consentMissing")}
        </span>
      </td>
      <td>
        <span className={`tag ${crew.templates > 0 ? "ok" : "bad"}`}>
          {crew.templates > 0 ? t("templates", { count: crew.templates }) : t("noFace")}
        </span>
      </td>
      <td>
        <ExpiryTag
          until={license?.license_valid_until ?? null}
          missing={t("noLicense")}
          valid={(day) => t("licenseValid", { day })}
          expired={(day) => t("licenseExpired", { day })}
        />
      </td>
      <td>
        <CrewButtons {...props} />
      </td>
    </tr>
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
    <>
      <DataTable
        title={t("listTitle")}
        count={t("listSummary", summary)}
        columns={COLUMNS.map((c) => t(`col.${c}`))}
        empty={crews.length === 0 ? t("empty") : null}
      >
        {crews.map((crew) => (
          <CrewRow
            key={crew.id}
            crew={crew}
            lane={lane}
            actions={actions}
            onEditLicense={onEditLicense}
            license={byCrew.get(crew.id)}
          />
        ))}
      </DataTable>
      {actions.modal}
    </>
  );
}
