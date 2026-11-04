"use client";

import { useTranslations } from "next-intl";
import { useCallback, useEffect, useState } from "react";

import { Notice } from "@/components/notice";
import { Shell } from "@/components/shell";
import { edge, type Visit } from "@/lib/api";
import { useReasonText } from "@/lib/reasons";

import { Qc } from "./_parts/qc";
import { Unloading } from "./_parts/unloading";
import { VisitList } from "./_parts/visit-list";

function VisitPanel({
  visit,
  onSaved,
  onNotice,
}: {
  visit: Visit | null;
  onSaved: (v: Visit, what: string) => Promise<void>;
  onNotice: (t: string) => void;
}) {
  const t = useTranslations("process");
  const types = useTranslations("vehicleType");
  if (!visit)
    return (
      <section className="panel">
        <p className="muted">{t("pick")}</p>
      </section>
    );
  return (
    <section className="panel">
      <div className="panel-head">
        <h2>{`${types(visit.vehicle_type)} ${visit.plate}`}</h2>
        <span className="muted">{visit.document}</span>
      </div>
      {visit.flow === "RECEIVING" ? (
        <Unloading
          key={visit.id + String(visit.unloading.length)}
          visit={visit}
          onSaved={onSaved}
          onNotice={onNotice}
        />
      ) : (
        <Qc key={visit.id} visit={visit} onSaved={onSaved} onNotice={onNotice} />
      )}
    </section>
  );
}

/** Proses: what happens to a vehicle inside, before lane OUT lets it go (SPEC-EDGE §4.2): the skid tank's unloading readings, the agent truck's QC sampling with the agent's signature. */
export default function ProcessPage() {
  const t = useTranslations("process");
  const { errorText } = useReasonText();
  const [notice, setNotice] = useState<string | null>(null);
  const [visits, setVisits] = useState<Visit[]>([]);
  const [chosen, setChosen] = useState<string | null>(null);

  const reload = useCallback(async () => setVisits(await edge.visits()), []);

  useEffect(() => {
    edge
      .visits()
      .then(setVisits)
      .catch((e: unknown) => setNotice(errorText(e)));
  }, [errorText]);

  async function saved(v: Visit, what: string) {
    setNotice(t("saved", { what, plate: v.plate }));
    await reload();
  }

  return (
    <Shell view="process" title={t("title")} subtitle={t("subtitle")}>
      <Notice text={notice} />
      <div className="columns">
        <VisitList
          visits={visits}
          chosen={chosen}
          onChoose={setChosen}
          onReload={() => void reload().catch((e: unknown) => setNotice(errorText(e)))}
        />
        <VisitPanel
          visit={visits.find((v) => v.id === chosen) ?? null}
          onSaved={saved}
          onNotice={setNotice}
        />
      </div>
    </Shell>
  );
}
