"use client";

import { useTranslations } from "next-intl";
import { useCallback, useEffect, useState } from "react";

import { ButtonIcon } from "@/components/button-icon";
import { Notice, type NoticeText, ok } from "@/components/notice";
import { barrier, type Esp32Traffic, type TrafficEntry } from "@/lib/barrier";
import { timeOf } from "@/lib/format";
import { useReasonText } from "@/lib/reasons";

const REFRESH_MS = 3000; // the log is in the edge's memory: cheap to ask often while the tab is open

/** Out: answered or not; in: whether its X-Key matched. */
function statusKey(e: TrafficEntry) {
  if (e.direction === "out") return e.ok ? "trafficOk" : "trafficFail";
  return e.ok ? "trafficKeyOk" : "trafficKeyBad";
}

function TrafficRow({ e }: { e: TrafficEntry }) {
  const t = useTranslations("barriers");
  return (
    <tr>
      <td>{timeOf(e.ts)}</td>
      <td>{t(e.direction === "out" ? "trafficOut" : "trafficIn")}</td>
      <td>
        <code>{e.text}</code>
        {e.source && <div className="muted">{t("trafficFrom", { source: e.source })}</div>}
      </td>
      <td>{e.answer !== null && <code>{e.answer}</code>}</td>
      <td>{t(statusKey(e))}</td>
    </tr>
  );
}

function InboxControl({ data, onChange }: { data: Esp32Traffic; onChange: (on: boolean) => void }) {
  const t = useTranslations("barriers");
  return (
    <>
      <p className="muted">
        {data.inbox_active && data.inbox_until
          ? t("inboxOn", { url: data.inbox_url, until: timeOf(data.inbox_until) })
          : t("inboxOff", { url: data.inbox_url })}
      </p>
      <div className="actions">
        <button className="primary" onClick={() => onChange(true)}>
          <ButtonIcon name="unlock" />
          {t(data.inbox_active ? "inboxRenew" : "inboxOpen")}
        </button>
        {data.inbox_active && (
          <button onClick={() => onChange(false)}>
            <ButtonIcon name="lock" />
            {t("inboxClose")}
          </button>
        )}
      </div>
    </>
  );
}

/** What the PC sent the ESP32 and what it answered, and what the ESP32 sent the PC while the inbox listens. */
export function Esp32TrafficPanel() {
  const t = useTranslations("barriers");
  const { errorNotice } = useReasonText();
  const [data, setData] = useState<Esp32Traffic | null>(null);
  const [notice, setNotice] = useState<NoticeText>(null);
  const onError = useCallback((e: unknown) => setNotice(errorNotice(e)), [errorNotice]);

  useEffect(() => {
    const load = () => void barrier.traffic().then(setData).catch(onError);
    load();
    const timer = setInterval(load, REFRESH_MS);
    return () => clearInterval(timer);
  }, [onError]);

  async function setInbox(on: boolean) {
    try {
      setData(await barrier.setInbox(on));
      setNotice(ok(t(on ? "inboxOpened" : "inboxClosed")));
    } catch (e) {
      onError(e);
    }
  }

  if (!data?.available) return null; // no ESP32 relay on this gate
  return (
    <section>
      <Notice text={notice} />
      <h3>{t("trafficTitle")}</h3>
      <p className="muted">{t("trafficHint")}</p>
      <InboxControl data={data} onChange={(on) => void setInbox(on)} />
      {data.entries.length === 0 ? (
        <p className="muted">{t("trafficEmpty")}</p>
      ) : (
        <table>
          <thead>
            <tr>
              {(["time", "direction", "message", "answer", "status"] as const).map((c) => (
                <th key={c}>{t(`trafficCol.${c}`)}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {data.entries.map((e, i) => (
              <TrafficRow key={`${e.ts}-${i}`} e={e} />
            ))}
          </tbody>
        </table>
      )}
    </section>
  );
}
