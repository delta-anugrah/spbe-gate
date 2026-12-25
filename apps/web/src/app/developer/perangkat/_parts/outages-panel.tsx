"use client";

import { useTranslations } from "next-intl";
import { type ReactNode, useEffect, useMemo, useState } from "react";

import { DataTable } from "@/components/data-table";
import { DateInput, Select } from "@/components/inputs";
import { Notice, type NoticeText } from "@/components/notice";
import { Loading } from "@/components/perta-pas-mark";
import { addDays } from "@/lib/calendar";
import { todayWib } from "@/lib/clock";
import {
  type DeviceKind,
  KIND_LABEL,
  KINDS,
  lengthOf,
  type Outage,
  outages,
  type OutageState,
  stateOf,
} from "@/lib/device-outages";
import { DAY, SECONDS } from "@/lib/format";
import { useReasonText } from "@/lib/reasons";
import { useTable } from "@/lib/use-table";

const WEEK = 6; // days before today: a week with today
const CLASS: Record<OutageState, string> = { ongoing: "tag bad", back: "tag ok", removed: "tag" };

const COLUMNS = ["kind", "code", "down", "up", "length", "state"] as const;
const VALUE: Record<(typeof COLUMNS)[number], (o: Outage) => string | number> = {
  kind: (o) => o.kind,
  code: (o) => o.code,
  down: (o) => o.down,
  up: (o) => o.up ?? "",
  length: (o) => o.seconds,
  state: (o) => stateOf(o),
};

const when = (iso: string): string =>
  `${DAY.format(new Date(iso))} ${SECONDS.format(new Date(iso))}`;

function OutageRow({ o }: { o: Outage }) {
  const t = useTranslations("outages");
  const shell = useTranslations("shell");
  const { unit, count, rest } = lengthOf(o.seconds);
  return (
    <tr>
      <td className="nowrap">{shell(KIND_LABEL[o.kind])}</td>
      <td className="nowrap">{o.code}</td>
      <td className="nowrap">{when(o.down)}</td>
      <td className="nowrap">{o.up ? when(o.up) : "–"}</td>
      <td className="nowrap">{t(`length.${unit}`, { count, rest })}</td>
      <td>
        <span className={CLASS[stateOf(o)]}>{t(`state.${stateOf(o)}`)}</span>
      </td>
    </tr>
  );
}

/** The outages of the days `from`..`to`, asked again on reload(). */
function useOutages(from: string, to: string) {
  const { errorNotice } = useReasonText();
  const [rows, setRows] = useState<Outage[] | null>(null); // null: not answered yet
  const [notice, setNotice] = useState<NoticeText>(null);
  const [version, setVersion] = useState(0);
  useEffect(() => {
    let active = true;
    outages(from, to)
      .then((found) => {
        if (!active) return;
        setRows(found);
        setNotice(null);
      })
      .catch((e: unknown) => active && setNotice(errorNotice(e)));
    return () => {
      active = false;
    };
  }, [from, to, version, errorNotice]);
  return { rows, notice, reload: () => setVersion((n) => n + 1) };
}

interface FiltersProps {
  kind: string;
  from: string;
  to: string;
  onKind: (kind: string) => void;
  onFrom: (day: string) => void;
  onTo: (day: string) => void;
  children: ReactNode;
}

function Filters({ kind, from, to, onKind, onFrom, onTo, children }: FiltersProps) {
  const t = useTranslations("outages");
  const shell = useTranslations("shell");
  return (
    <>
      <Select aria-label={t("kind")} value={kind} onValue={onKind}>
        <option value="">{t("allKinds")}</option>
        {KINDS.map((k) => (
          <option key={k} value={k}>
            {shell(KIND_LABEL[k])}
          </option>
        ))}
      </Select>
      <DateInput aria-label={t("from")} value={from} max={to} onValue={onFrom} required />
      <DateInput aria-label={t("to")} value={to} min={from} onValue={onTo} required />
      {children}
    </>
  );
}

/** Perangkat's tab Riwayat Putus (Developer only): each time a device went down, from when to when. */
export function OutagesPanel() {
  const t = useTranslations("outages");
  const shell = useTranslations("shell");
  const [to, setTo] = useState(() => todayWib());
  const [from, setFrom] = useState(() => addDays(todayWib(), -WEEK));
  const [kind, setKind] = useState<DeviceKind | "">("");
  const { rows, notice, reload } = useOutages(from, to);
  const shown = useMemo(
    () => (rows ?? []).filter((o) => kind === "" || o.kind === kind),
    [rows, kind],
  );
  const table = useTable(shown, {
    columns: COLUMNS,
    label: (c) => t(`col.${c}`),
    value: VALUE,
    text: (o) => [shell(KIND_LABEL[o.kind]), o.code, t(`state.${stateOf(o)}`)].join(" "),
  });
  const pick = (k: string) => {
    setKind(k as DeviceKind | "");
    table.goTo(1);
  };
  if (rows === null && notice === null) return <Loading text={t("loading")} />;
  return (
    <>
      <Notice text={notice} />
      <p className="muted">{t("subtitle")}</p>
      <DataTable
        title={t("listTitle")}
        count={t("count", { count: shown.length })}
        table={table}
        buttons={false}
        tools={
          <Filters {...{ kind, from, to }} onKind={pick} onFrom={setFrom} onTo={setTo}>
            <button type="button" onClick={reload}>
              {t("reload")}
            </button>
          </Filters>
        }
        empty={shown.length === 0 ? t("empty") : null}
      >
        {table.rows.map((o) => (
          <OutageRow key={o.id} o={o} />
        ))}
      </DataTable>
    </>
  );
}
