"use client";

import { useTranslations } from "next-intl";
import { useCallback, useEffect, useRef, useState } from "react";

import { ButtonIcon } from "@/components/button-icon";
import { DAY, TIME } from "@/lib/format";
import { type PcUpdate, pcUpdate, pollMs, reasonKey, running, stepKey } from "@/lib/pc-update";
import { useReasonText } from "@/lib/reasons";

function stamp(iso: string | null | undefined, fallback: string): string {
  const at = iso ? Date.parse(iso) : NaN;
  return Number.isNaN(at) ? fallback : `${DAY.format(at)} ${TIME.format(at)}`;
}

/** The updater's status, polled every 3 s while an update is on its way and every 30 s otherwise. */
function usePcUpdate() {
  const { errorText } = useReasonText();
  const [status, setStatus] = useState<PcUpdate | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const latest = useRef(0);
  const refresh = useCallback(async (): Promise<void> => {
    const mine = ++latest.current;
    try {
      const fresh = await pcUpdate.status();
      if (mine !== latest.current) return;
      setProblem(null);
      setStatus(fresh);
    } catch (e) {
      if (mine === latest.current) setProblem(errorText(e));
    }
  }, [errorText]);
  const wait = pollMs(status);
  useEffect(() => {
    const first = setTimeout(() => void refresh(), 0);
    const id = setInterval(() => void refresh(), wait);
    return () => {
      clearTimeout(first);
      clearInterval(id);
    };
  }, [refresh, wait]);
  return { status, problem, refresh };
}

/** The installed and target versions, the step or result (the updater's own words first), its reason and the pending request. */
function UpdateFacts({ status }: { status: PcUpdate }) {
  const t = useTranslations("pcPage.update");
  const key = stepKey(status);
  const reason = reasonKey(status);
  return (
    <dl className="kv">
      <dt>{t("installed")}</dt>
      <dd>{status.terpasang ?? status.versi_app ?? "-"}</dd>
      <dt>{t("target")}</dt>
      <dd>{status.tujuan ?? "-"}</dd>
      <dt>{t("state")}</dt>
      <dd>{status.tersedia ? status.pesan || (key ? t(key) : "-") : t("notInstalled")}</dd>
      {reason && (
        <>
          <dt>{t("reason")}</dt>
          <dd>{t(reason)}</dd>
        </>
      )}
      <dt>{t("checked")}</dt>
      <dd>{stamp(status.diperiksa, t("never"))}</dd>
      {status.diminta && (
        <>
          <dt>{t("request")}</dt>
          <dd>{t("pending", { at: stamp(status.diminta, "-") })}</dd>
        </>
      )}
    </dl>
  );
}

/** "Pembaruan aplikasi" (Developer only): the version installed and the cloud's target, how the update goes, and "Cek pembaruan". */
export function UpdateCard() {
  const t = useTranslations("pcPage.update");
  const { errorText } = useReasonText();
  const { status, problem, refresh } = usePcUpdate();
  const [busy, setBusy] = useState(false);
  const [said, setSaid] = useState<string | null>(null);

  const check = async (): Promise<void> => {
    setBusy(true);
    try {
      const asked = await pcUpdate.check();
      setSaid(t(asked.diminta ? "asked" : "already"));
      await refresh();
    } catch (e) {
      setSaid(errorText(e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <section className="panel" aria-labelledby="update-title">
      <div className="panel-head">
        <h2 id="update-title">{t("title")}</h2>
        {status && running(status) && <span className="tag warn">{t("running")}</span>}
      </div>
      {problem && <p className="notice">{problem}</p>}
      {status && <UpdateFacts status={status} />}
      <p className="hint">{t("hint")}</p>
      {said && (
        <p className="notice" role="status">
          {said}
        </p>
      )}
      <div className="acts">
        <button type="button" className="primary" onClick={() => void check()} disabled={busy}>
          <ButtonIcon name="refresh" />
          {busy ? t("checking") : t("check")}
        </button>
      </div>
    </section>
  );
}
