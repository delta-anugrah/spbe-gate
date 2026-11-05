"use client";

import { useTranslations } from "next-intl";

import { DataTable } from "@/components/data-table";
import { ExpiryTag } from "@/components/expiry-tag";
import { type MenuItem, RowMenu } from "@/components/row-menu";
import type { Crew, CrewLicense } from "@/lib/api";
import { useTable } from "@/lib/use-table";

import { type CrewActions, useCrewActions } from "./crew-actions";

const COLUMNS = ["code", "name", "role", "company", "consent", "face", "license"] as const;

const VALUE: Record<Exclude<(typeof COLUMNS)[number], "license">, (c: Crew) => string | number> = {
  code: (c) => c.code,
  name: (c) => c.name,
  role: (c) => c.role,
  company: (c) => c.company_name,
  consent: (c) => Number(c.consent),
  face: (c) => c.templates,
};

const TEXT = (c: Crew) => [c.code, c.name, c.role, c.company_name].join(" ");

interface ButtonsProps {
  crew: Crew;
  lane: string | null;
  actions: CrewActions;
  onEditLicense: (crew: Crew) => void;
}

function CrewButtons({ crew, lane, actions, onEditLicense }: ButtonsProps) {
  const t = useTranslations("register");
  const face = crew.templates > 0;
  const items: MenuItem[] = [
    {
      label: face ? t("reenroll") : t("enroll"),
      disabled: !crew.consent || !lane, // taking a face needs the consent and the camera on
      onSelect: () => lane && void actions.enroll(crew, lane),
    },
  ];
  if (face) {
    items.push({
      label: t("removeFace"),
      danger: true,
      onSelect: () => void actions.removeFace(crew),
    });
  }
  items.push(
    {
      label: crew.consent ? t("revoke") : t("grant"),
      onSelect: () => void actions.toggleConsent(crew),
    },
    { label: t("editLicense"), onSelect: () => onEditLicense(crew) },
    { label: t("removeCrew"), danger: true, onSelect: () => void actions.removeCrew(crew) },
  );
  return <RowMenu name={crew.name} items={items} disabled={actions.busy !== null} />;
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
      <td className="actions">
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
  const table = useTable(crews, {
    columns: COLUMNS,
    label: (c) => t(`col.${c}`),
    value: { ...VALUE, license: (c) => byCrew.get(c.id)?.license_valid_until ?? "" },
    text: TEXT,
  });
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
        table={table}
        empty={crews.length === 0 ? t("empty") : null}
      >
        {table.rows.map((crew) => (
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
