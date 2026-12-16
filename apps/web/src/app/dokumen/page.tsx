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

type Open = { kind: "add" } | { kind: "edit" | "history"; d: Document } | null;

/** When the documents last came down from the cloud (BPT Auto issues SPA/LO). */
function PulledAt() {
  const t = useTranslations("documents");
  const [at, setAt] = useState<string | null | undefined>(undefined);
  useEffect(() => {
    edge
      .documentsPulledAt()
      .then((r) => setAt(r.at))
      .catch(() => setAt(undefined));
  }, []);
  if (at === undefined) return null;
  return <p className="muted pulled-at">{at ? t("pulledAt", { time: at }) : t("neverPulled")}</p>;
}

/** The documents, and the companies and vehicles a form picks from; a failed load goes to the notice. */
function useDocuments(onError: (text: string) => void) {
  const { errorText } = useReasonText();
  const [documents, setDocuments] = useState<Document[]>([]);
  const [companies, setCompanies] = useState<Company[]>([]);
  const [vehicles, setVehicles] = useState<Vehicle[]>([]);
  const reload = useCallback(async () => setDocuments(await edge.documents()), []);
  useEffect(() => {
    Promise.all([edge.documents(), edge.companies(), edge.vehicles()])
      .then(([docs, companyList, vehicleList]) => {
        setDocuments(docs);
        setCompanies(companyList);
        setVehicles(vehicleList);
      })
      .catch((e: unknown) => onError(errorText(e)));
  }, [errorText, onError]);
  return { documents, companies, vehicles, reload };
}

/** Dokumen: the SPA (skid tank, penerimaan) and LO (agen, penyaluran) the gate checks a vehicle against, plus DO/SPP/BPPK. */
export default function DocumentsPage() {
  const t = useTranslations("documents");
  const { errorText } = useReasonText();
  const me = useMe();
  const [notice, setNotice] = useState<NoticeText>(null);
  const [open, setOpen] = useState<Open>(null);
  const { documents, companies, vehicles, reload } = useDocuments(setNotice);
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
      <PulledAt />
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
