"use client";

import { useTranslations } from "next-intl";
import { useEffect, useState } from "react";

import { DialogEmpty, InfoDialog } from "@/components/dialog";
import type { NoticeText } from "@/components/notice";
import { type Company, type CompanyDetail as Detail, edge } from "@/lib/api";
import { useReasonText } from "@/lib/reasons";

interface DetailProps {
  company: Company;
  onNotice: (text: NoticeText) => void;
  onClose: () => void;
}

/** The company's vehicles and crews from the edge; a failure closes the detail and says why. */
function useDetail({ company, onNotice, onClose }: DetailProps): Detail | null {
  const { errorNotice } = useReasonText();
  const [detail, setDetail] = useState<Detail | null>(null);
  useEffect(() => {
    let active = true;
    edge
      .company(company.id)
      .then((d) => active && setDetail(d))
      .catch((e: unknown) => {
        if (!active) return;
        onNotice(errorNotice(e));
        onClose();
      });
    return () => {
      active = false;
    };
  }, [company.id, onNotice, onClose, errorNotice]);
  return detail;
}

function Vehicles({ list }: { list: Detail["vehicle_list"] }) {
  const t = useTranslations("companies");
  const types = useTranslations("vehicleType");
  return (
    <section>
      <h3>{t("detailVehicles", { count: list.length })}</h3>
      {list.length === 0 ? (
        <DialogEmpty text={t("detailNoVehicles")} />
      ) : (
        <ul className="detail-list">
          {list.map((v) => (
            <li key={v.plate}>
              <span className="plate small">{v.plate}</span>
              <span>
                {types.has(v.type) ? types(v.type) : v.type}
                {v.status !== "ACTIVE" && <span className="tag bad">{t("blocked")}</span>}
              </span>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

function Crews({ list }: { list: Detail["crew_list"] }) {
  const t = useTranslations("companies");
  const roles = useTranslations("role");
  return (
    <section>
      <h3>{t("detailCrews", { count: list.length })}</h3>
      {list.length === 0 ? (
        <DialogEmpty text={t("detailNoCrews")} />
      ) : (
        <ul className="detail-list">
          {list.map((c) => (
            <li key={c.code}>
              <strong>{c.name}</strong>
              <span className="muted">{roles.has(c.role) ? roles(c.role) : c.role}</span>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

/** One company opened from its row: its code and kind, its vehicles and its crews. */
export function CompanyDetail(props: DetailProps) {
  const { company, onClose } = props;
  const t = useTranslations("companies");
  const kinds = useTranslations("companyKind");
  const detail = useDetail(props);
  const sub = (
    <>
      <span className="epc">{company.code}</span> · {kinds(company.kind)} ·{" "}
      {t("detailDocuments", { count: company.documents })}
    </>
  );
  return (
    <InfoDialog title={company.name} sub={sub} onClose={onClose}>
      {detail && <Vehicles list={detail.vehicle_list} />}
      {detail && <Crews list={detail.crew_list} />}
    </InfoDialog>
  );
}
