"use client";

import { useTranslations } from "next-intl";
import { useCallback, useEffect, useState } from "react";

import { Notice, type NoticeText, ok } from "@/components/notice";
import { Shell } from "@/components/shell";
import { type Company, edge } from "@/lib/api";
import { useReasonText } from "@/lib/reasons";

import { AddCompany } from "./_parts/add-company";
import { CompanyList } from "./_parts/company-list";

/** Perusahaan: the transporters and agents that vehicles, crews and documents belong to. */
export default function CompaniesPage() {
  const t = useTranslations("companies");
  const { errorNotice } = useReasonText();
  const [notice, setNotice] = useState<NoticeText>(null);
  const [adding, setAdding] = useState(false);
  const [companies, setCompanies] = useState<Company[]>([]);

  const reload = useCallback(async () => setCompanies(await edge.companies()), []);

  useEffect(() => {
    edge
      .companies()
      .then(setCompanies)
      .catch((e: unknown) => setNotice(errorNotice(e)));
  }, [errorNotice]);

  async function saved(c: Company) {
    setAdding(false);
    setNotice(ok(t("saved", { name: c.name, code: c.code })));
    await reload();
  }

  return (
    <Shell view="companies" title={t("title")} subtitle={t("subtitle")}>
      <Notice text={notice} />
      <CompanyList
        companies={companies}
        reload={reload}
        onNotice={setNotice}
        onAdd={() => {
          setNotice(null);
          setAdding(true);
        }}
      />
      {adding && (
        <AddCompany
          notice={notice}
          onSaved={saved}
          onError={(e) => setNotice(errorNotice(e))}
          onClose={() => setAdding(false)}
        />
      )}
    </Shell>
  );
}
