"use client";

import { useTranslations } from "next-intl";

import type { Company } from "@/lib/api";

import { type CompanyActions, useCompanyActions } from "./company-actions";

function CompanyCard({ c, actions }: { c: Company; actions: CompanyActions }) {
  const t = useTranslations("companies");
  const kinds = useTranslations("companyKind");
  const idle = actions.busy === null;
  return (
    <div className="vehicle">
      <span className="epc">{c.code}</span>
      <div className="who">
        <strong>{c.name}</strong>
        <span>{kinds(c.kind)}</span>
        <div className="tags">
          <span className="tag">
            {t("usage", { vehicles: c.vehicles, crews: c.crews, documents: c.documents })}
          </span>
        </div>
      </div>
      <div className="acts">
        <button disabled={!idle} onClick={() => void actions.rename(c)}>
          {t("rename")}
        </button>
        <button className="danger" disabled={!idle} onClick={() => void actions.remove(c)}>
          {t("remove")}
        </button>
      </div>
    </div>
  );
}

interface CompanyListProps {
  companies: Company[];
  reload: () => Promise<void>;
  onNotice: (text: string | null) => void;
}

/** The registered transporters and agents, with what still belongs to each. */
export function CompanyList({ companies, reload, onNotice }: CompanyListProps) {
  const t = useTranslations("companies");
  const actions = useCompanyActions(reload, onNotice);
  return (
    <section className="panel">
      <div className="panel-head">
        <h2>{t("listTitle")}</h2>
        <span className="muted">{t("count", { count: companies.length })}</span>
      </div>
      {companies.length === 0 && <p className="muted">{t("empty")}</p>}
      <div className="crews">
        {companies.map((c) => (
          <CompanyCard key={c.id} c={c} actions={actions} />
        ))}
      </div>
      {actions.modal}
    </section>
  );
}
