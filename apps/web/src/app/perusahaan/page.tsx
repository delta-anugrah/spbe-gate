"use client";

import { useTranslations } from "next-intl";
import { useCallback, useEffect, useState } from "react";

import { Notice } from "@/components/notice";
import { Shell } from "@/components/shell";
import { type Company, edge } from "@/lib/api";
import { useReasonText } from "@/lib/reasons";

import { AddCompany } from "./_parts/add-company";
import { CompanyList } from "./_parts/company-list";

/** Perusahaan: the transporters and agents that vehicles, crews and documents belong to. */
export default function CompaniesPage() {
  const t = useTranslations("companies");
  const { errorText } = useReasonText();
  const [notice, setNotice] = useState<string | null>(null);
  const [companies, setCompanies] = useState<Company[]>([]);

  const reload = useCallback(async () => setCompanies(await edge.companies()), []);

  useEffect(() => {
    edge
      .companies()
      .then(setCompanies)
      .catch((e: unknown) => setNotice(errorText(e)));
  }, [errorText]);

  async function saved(c: Company) {
    setNotice(t("saved", { name: c.name, code: c.code }));
    await reload();
  }

  return (
    <Shell view="companies" title={t("title")} subtitle={t("subtitle")}>
      <Notice text={notice} />
      <div className="columns">
        <AddCompany onSaved={saved} onError={(e) => setNotice(errorText(e))} />
        <CompanyList companies={companies} reload={reload} onNotice={setNotice} />
      </div>
    </Shell>
  );
}
