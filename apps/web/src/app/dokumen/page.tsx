"use client";

import { useTranslations } from "next-intl";
import { useCallback, useEffect, useState } from "react";

import { info, Notice, type NoticeText, ok } from "@/components/notice";
import { Shell } from "@/components/shell";
import { mayDo } from "@/components/views";
import { type Company, type Document, edge, type Vehicle } from "@/lib/api";
import { useReasonText } from "@/lib/reasons";
import { useMe } from "@/lib/use-switches";

import { AddDocument } from "./_parts/add-document";
import { DocumentList } from "./_parts/document-list";
import { HistoryDialog } from "./_parts/document-history";
import { EditDocument } from "./_parts/edit-document";

const REFRESH_MS = 5_000; // the list's own refresh: local reads only, the cloud is not asked

type Open = { kind: "add" } | { kind: "edit" | "history"; d: Document } | null;

/** When the documents last came down from the cloud (BPT Auto issues SPA/LO), and "Tarik sekarang": agen-lokasi pulls now instead of at its next minute. */
function PullBar({
  at,
  onPulled,
  onNotice,
}: {
  at: string | null | undefined;
  onPulled: () => Promise<void>;
  onNotice: (text: NoticeText) => void;
}) {
  const t = useTranslations("documents");
  const { errorText } = useReasonText();
  const [pulling, setPulling] = useState(false);

  async function pull() {
    setPulling(true);
    onNotice(info(t("pulling")));
    try {
      const { done } = await edge.pullDocuments();
      await onPulled();
      onNotice(done ? ok(t("pulled")) : info(t("pullSlow")));
    } catch (e) {
      onNotice(errorText(e));
    } finally {
      setPulling(false);
    }
  }

  return (
    <div className="pulled-at">
      {at !== undefined && (
        <p className="muted">{at ? t("pulledAt", { time: at }) : t("neverPulled")}</p>
      )}
      <button type="button" disabled={pulling} onClick={() => void pull()}>
        {pulling ? t("pullingButton") : t("pullNow")}
      </button>
    </div>
  );
}

/** The documents and when they last came down; that time is undefined when it cannot be read. */
function loadDocuments() {
  return Promise.all([edge.documents(), edge.documentsPulledAt().catch(() => undefined)]);
}

/** The documents, and the companies and vehicles a form picks from; a failed load goes to the notice. */
function useDocuments(onError: (text: string) => void) {
  const { errorText } = useReasonText();
  const [documents, setDocuments] = useState<Document[]>([]);
  const [companies, setCompanies] = useState<Company[]>([]);
  const [vehicles, setVehicles] = useState<Vehicle[]>([]);
  const [pulledAt, setPulledAt] = useState<string | null | undefined>(undefined); // undefined: unknown, hidden
  const show = useCallback(([docs, pulled]: Awaited<ReturnType<typeof loadDocuments>>) => {
    setDocuments(docs);
    setPulledAt(pulled === undefined ? undefined : pulled.at);
  }, []);
  const reload = useCallback(async () => show(await loadDocuments()), [show]);
  useEffect(() => {
    Promise.all([loadDocuments(), edge.companies(), edge.vehicles()])
      .then(([docs, companyList, vehicleList]) => {
        show(docs);
        setCompanies(companyList);
        setVehicles(vehicleList);
      })
      .catch((e: unknown) => onError(errorText(e)));
  }, [errorText, onError, show]);
  useEffect(() => {
    // what agen-lokasi hands over shows up by itself; a failed refresh stays quiet, the next one tries again
    const id = setInterval(() => void reload().catch(() => undefined), REFRESH_MS);
    return () => clearInterval(id);
  }, [reload]);
  return { documents, companies, vehicles, pulledAt, reload };
}

/** Dokumen: the SPA (skid tank, penerimaan) and LO (agen, penyaluran) the gate checks a vehicle against, plus DO/SPP/BPPK. */
export default function DocumentsPage() {
  const t = useTranslations("documents");
  const { errorText } = useReasonText();
  const me = useMe();
  const [notice, setNotice] = useState<NoticeText>(null);
  const [open, setOpen] = useState<Open>(null);
  const { documents, companies, vehicles, pulledAt, reload } = useDocuments(setNotice);
  const may = (action: string) => me !== null && mayDo(me, "dokumen", action);
  const can = { buat: may("buat_manual"), ubah: may("ubah"), batal: may("batal") };

  // made (checked by the cloud or not) or changed: the dialog closes, the list reloads
  const done = (key: "edited" | "made") => async (d: Document) => {
    setOpen(null);
    const what = { type: d.type, number: d.number };
    if (key === "edited") setNotice(ok(t("edited", what)));
    else setNotice(d.cloud_checked ? ok(t("saved", what)) : info(t("savedOffline", what)));
    await reload();
  };

  const show = (o: Open) => {
    setNotice(null); // the dialog shows the notice: not the page's last one
    setOpen(o);
  };
  const dialogProps = {
    companies,
    vehicles,
    notice,
    onError: (e: unknown) => setNotice(errorText(e)),
    onClose: () => setOpen(null),
  };

  return (
    <Shell view="documents" title={t("title")} subtitle={t("subtitle")}>
      <PullBar at={pulledAt} onPulled={reload} onNotice={setNotice} />
      <Notice text={notice} />
      <DocumentList
        documents={documents}
        can={can}
        reload={reload}
        onNotice={setNotice}
        onAdd={() => show({ kind: "add" })}
        onEdit={(d) => show({ kind: "edit", d })}
        onHistory={(d) => setOpen({ kind: "history", d })}
      />
      {open?.kind === "add" && <AddDocument {...dialogProps} onSaved={done("made")} />}
      {open?.kind === "edit" && (
        <EditDocument {...dialogProps} d={open.d} onSaved={done("edited")} />
      )}
      {open?.kind === "history" && <HistoryDialog d={open.d} onClose={() => setOpen(null)} />}
    </Shell>
  );
}
