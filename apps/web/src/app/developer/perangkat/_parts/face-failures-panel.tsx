"use client";

import { useTranslations } from "next-intl";
import { useEffect, useMemo, useState } from "react";

import { ButtonIcon } from "@/components/button-icon";
import { DataTable } from "@/components/data-table";
import { EvidencePhoto } from "@/components/evidence-photo";
import { Select } from "@/components/inputs";
import { Notice, type NoticeText } from "@/components/notice";
import { Loading } from "@/components/perta-pas-mark";
import {
  type FaceFailure,
  faceFailures,
  type FaceScan,
  failurePhotoUrl,
  SCANS,
  whyOf,
} from "@/lib/face-failures";
import { DAY, SECONDS } from "@/lib/format";
import { useReasonText } from "@/lib/reasons";
import { useTable } from "@/lib/use-table";

const COLUMNS = ["time", "scan", "why", "photo"] as const;
const VALUE: Record<(typeof COLUMNS)[number], (f: FaceFailure) => string | number> = {
  time: (f) => f.ts,
  scan: (f) => f.scan,
  why: (f) => whyOf(f).join(" "),
  photo: (f) => f.ts,
};

function useWhy() {
  const t = useTranslations("faceFailures");
  return (f: FaceFailure): string =>
    whyOf(f)
      .map((code) => t(`reason.${code}`))
      .join(", ");
}

function FailureRow({ f }: { f: FaceFailure }) {
  const t = useTranslations("faceFailures");
  const why = useWhy();
  const [photo, setPhoto] = useState(false); // on request: a face is shown only when asked for
  const at = new Date(f.ts);
  return (
    <tr>
      <td className="nowrap">{`${DAY.format(at)} ${SECONDS.format(at)}`}</td>
      <td className="nowrap">{t(`scan.${f.scan}`)}</td>
      <td>{why(f)}</td>
      <td>
        {photo ? (
          <EvidencePhoto src={failurePhotoUrl(f.id)} caption={why(f)} />
        ) : (
          <button type="button" className="small" onClick={() => setPhoto(true)}>
            <ButtonIcon name="photo" />
            {t("photo")}
          </button>
        )}
      </td>
    </tr>
  );
}

function ScanFilter({ value, onValue }: { value: string; onValue: (scan: string) => void }) {
  const t = useTranslations("faceFailures");
  return (
    <Select aria-label={t("col.scan")} value={value} onValue={onValue}>
      <option value="">{t("allScans")}</option>
      {SCANS.map((s) => (
        <option key={s} value={s}>
          {t(`scan.${s}`)}
        </option>
      ))}
    </Select>
  );
}

/** The failed scans kept on the PC, asked again on reload(). */
function useFailures() {
  const { errorNotice } = useReasonText();
  const [rows, setRows] = useState<FaceFailure[] | null>(null); // null: not answered yet
  const [notice, setNotice] = useState<NoticeText>(null);
  const [version, setVersion] = useState(0);
  useEffect(() => {
    let active = true;
    faceFailures()
      .then((found) => {
        if (!active) return;
        setRows(found);
        setNotice(null);
      })
      .catch((e: unknown) => active && setNotice(errorNotice(e)));
    return () => {
      active = false;
    };
  }, [version, errorNotice]);
  return { rows, notice, reload: () => setVersion((n) => n + 1) };
}

function FailureTable({ rows, reload }: { rows: readonly FaceFailure[]; reload: () => void }) {
  const t = useTranslations("faceFailures");
  const why = useWhy();
  const [scan, setScan] = useState<FaceScan | "">("");
  const shown = useMemo(() => rows.filter((f) => scan === "" || f.scan === scan), [rows, scan]);
  const table = useTable(shown, {
    columns: COLUMNS,
    label: (c) => t(`col.${c}`),
    value: VALUE,
    text: (f) => [t(`scan.${f.scan}`), why(f)].join(" "),
  });
  const pick = (value: string) => {
    setScan(value as FaceScan | "");
    table.goTo(1);
  };
  return (
    <DataTable
      title={t("listTitle")}
      count={t("count", { count: shown.length })}
      table={table}
      tools={
        <>
          <ScanFilter value={scan} onValue={pick} />
          <button type="button" onClick={reload}>
            {t("reload")}
          </button>
        </>
      }
      empty={shown.length === 0 ? t("empty") : null}
    >
      {table.rows.map((f) => (
        <FailureRow key={f.id} f={f} />
      ))}
    </DataTable>
  );
}

/** Perangkat's tab Wajah Gagal (Developer only): the picture and reason of each failed face scan. */
export function FaceFailuresPanel() {
  const t = useTranslations("faceFailures");
  const { rows, notice, reload } = useFailures();
  if (rows === null && notice === null) return <Loading text={t("loading")} />;
  return (
    <>
      <Notice text={notice} />
      <p className="muted">{t("subtitle")}</p>
      <FailureTable rows={rows ?? []} reload={reload} />
    </>
  );
}
