"use client";

import { useTranslations } from "next-intl";
import { useCallback, useEffect, useState } from "react";

import { Notice, type NoticeText, ok } from "@/components/notice";
import { Shell } from "@/components/shell";
import { type Company, type Document, edge, type Vehicle } from "@/lib/api";
import { useReasonText } from "@/lib/reasons";

import { AddDocument } from "./_parts/add-document";
import { DocumentList } from "./_parts/document-list";

/** Dokumen: the SPA (skid tank, penerimaan) and LO (agen, penyaluran) the gate checks a vehicle against, plus DO/SPP/BPPK. */
export default function DocumentsPage() {
  const t = useTranslations("documents");
  const { errorText } = useReasonText();
  const [notice, setNotice] = useState<NoticeText>(null);
  const [adding, setAdding] = useState(false);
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
      .catch((e: unknown) => setNotice(errorText(e)));
  }, [errorText]);

  async function saved(d: Document) {
    setAdding(false);
    setNotice(ok(t("saved", { type: d.type, number: d.number })));
    await reload();
  }

  return (
    <Shell view="documents" title={t("title")} subtitle={t("subtitle")}>
      <Notice text={notice} />
      <DocumentList
        documents={documents}
        reload={reload}
        onNotice={setNotice}
        onAdd={() => {
          setNotice(null);
          setAdding(true);
        }}
      />
      {adding && (
        <AddDocument
          companies={companies}
          vehicles={vehicles}
          notice={notice}
          onSaved={saved}
          onError={(e) => setNotice(errorText(e))}
          onClose={() => setAdding(false)}
        />
      )}
    </Shell>
  );
}
