"use client";

import { useTranslations } from "next-intl";

import { DAY, INT, TIME } from "@/lib/format";
import type { PcStatus } from "@/lib/pc";

/** A UTC instant as "18 Nov 2026 14.02" WIB; `fallback` when there is none (or the agent sent something unreadable). */
function stamp(iso: string | null, fallback: string): string {
  const at = iso === null ? NaN : Date.parse(iso);
  return Number.isNaN(at) ? fallback : `${DAY.format(at)} ${TIME.format(at)}`;
}

/** This PC's agent: its server, and once activated its name, certificate, last report, queue and alarms. */
export function PcStatusPanel({ status }: { status: PcStatus }) {
  const t = useTranslations("pcPage");
  const active = status.aktif && status.nama !== null;
  return (
    <section className="panel">
      <div className="panel-head">
        <h2>{t("statusTitle")}</h2>
        <span className={`tag ${active ? "ok" : "warn"}`}>
          {active ? t("activeAs", { name: status.nama ?? "" }) : t("notActive")}
        </span>
      </div>
      <dl className="kv">
        <dt>{t("server")}</dt>
        <dd>{status.server}</dd>
        {active && (
          <>
            <dt>{t("kind")}</dt>
            <dd>{status.jenis}</dd>
            <dt>{t("certUntil")}</dt>
            <dd>{stamp(status.sertifikatSampai, "-")}</dd>
            <dt>{t("lastReport")}</dt>
            <dd>{stamp(status.laporTerakhir, t("neverReported"))}</dd>
            <dt>{t("queue")}</dt>
            <dd>{INT.format(status.antrian)}</dd>
            <dt>{t("alarms")}</dt>
            <dd>
              {status.alarm.length === 0
                ? t("noAlarms")
                : status.alarm.map((text) => <div key={text}>{text}</div>)}
            </dd>
          </>
        )}
      </dl>
    </section>
  );
}
