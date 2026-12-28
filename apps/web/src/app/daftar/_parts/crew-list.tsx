"use client";

import { useTranslations } from "next-intl";

import { DataTable } from "@/components/data-table";
import { type MenuItem, RowMenu } from "@/components/row-menu";
import type { Crew } from "@/lib/api";
import { dayTimeOf } from "@/lib/format";
import { useTable } from "@/lib/use-table";

import { type CrewActions, useCrewActions } from "./crew-actions";
import type { NoticeText } from "@/components/notice";

const COLUMNS = ["code", "name", "role", "company", "consent", "face", "created"] as const;

const VALUE: Record<(typeof COLUMNS)[number], (c: Crew) => string | number> = {
  code: (c) => c.code,
  name: (c) => c.name,
  role: (c) => c.role,
  company: (c) => c.company_name,
  consent: (c) => Number(c.consent),
  face: (c) => c.templates,
  created: (c) => c.created_at,
};

const TEXT = (c: Crew) => [c.code, c.name, c.role, c.company_name].join(" ");

interface ButtonsProps {
  crew: Crew;
  lane: string | null;
  actions: CrewActions;
}

function CrewButtons({ crew, lane, actions }: ButtonsProps) {
  const t = useTranslations("register");
  const face = crew.templates > 0;
  const items: MenuItem[] = [
    {
      label: face ? t("reenroll") : t("enroll"),
      icon: "face",
      disabled: !crew.consent || !lane, // taking a face needs the consent and the camera on
      onSelect: () => lane && void actions.enroll(crew, lane),
    },
  ];
  if (face) {
    items.push({
      label: t("removeFace"),
      icon: "trash",
      danger: true,
      onSelect: () => void actions.removeFace(crew),
    });
  }
  items.push(
    {
      label: crew.consent ? t("revoke") : t("grant"),
      icon: crew.consent ? "ban" : "check",
      onSelect: () => void actions.toggleConsent(crew),
    },
    {
      label: t("removeCrew"),
      icon: "trash",
      danger: true,
      onSelect: () => void actions.removeCrew(crew),
    },
  );
  return (
    <RowMenu
      name={`${crew.name} (${crew.company_name})`}
      items={items}
      disabled={actions.busy !== null}
    />
  );
}

function CrewRow(props: ButtonsProps) {
  const { crew } = props;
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
      <td>{dayTimeOf(crew.created_at)}</td>
      <td className="actions">
        <CrewButtons {...props} />
      </td>
    </tr>
  );
}

interface CrewListProps {
  crews: Crew[];
  lane: string | null;
  reload: () => Promise<void>;
  onNotice: (text: NoticeText) => void;
}

/** The registered crews: register the face again, delete it, give or revoke consent, delete the crew. */
export function CrewList({ crews, lane, reload, onNotice }: CrewListProps) {
  const t = useTranslations("register");
  const actions = useCrewActions(reload, onNotice);
  const table = useTable(crews, {
    columns: COLUMNS,
    label: (c) => t(`col.${c}`),
    value: VALUE,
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
          <CrewRow key={crew.id} crew={crew} lane={lane} actions={actions} />
        ))}
      </DataTable>
      {actions.modal}
    </>
  );
}
