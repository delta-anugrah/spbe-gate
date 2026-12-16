"use client";

import { useTranslations } from "next-intl";
import { useCallback, useEffect, useId, useState } from "react";

import { Dialog } from "@/components/dialog";
import { Notice, type NoticeText, ok } from "@/components/notice";
import { Shell } from "@/components/shell";
import { edge, type Visit } from "@/lib/api";
import { useReasonText } from "@/lib/reasons";

import { Qc } from "./_parts/qc";
import { Unloading } from "./_parts/unloading";
import { VisitList } from "./_parts/visit-list";

interface VisitDialogProps {
  visit: Visit;
  notice: NoticeText;
  onSaved: (v: Visit, what: string) => Promise<void>;
  onNotice: (t: NoticeText) => void;
  onClose: () => void;
}

/** One vehicle's unloading readings or QC sampling, in a modal over the list. */
function VisitDialog({ visit, notice, onSaved, onNotice, onClose }: VisitDialogProps) {
  const t = useTranslations("process");
  const types = useTranslations("vehicleType");
  const modal = useTranslations("modal");
  const titleId = useId();
  return (
    <Dialog titleId={titleId} onClose={onClose} form>
      <div className="modal-body">
        <h2 id={titleId}>{`${types(visit.vehicle_type)} ${visit.plate}`}</h2>
        <p>{visit.document ?? t("noDocument")}</p>
        <Notice text={notice} />
        {visit.flow === "RECEIVING" ? (
          <Unloading visit={visit} onSaved={onSaved} onNotice={onNotice} />
        ) : (
          <Qc visit={visit} onSaved={onSaved} onNotice={onNotice} />
        )}
        <div className="modal-actions">
          <button type="button" onClick={onClose}>
            {modal("close")}
          </button>
        </div>
      </div>
    </Dialog>
  );
}

/** Proses: what happens to a vehicle inside, before lane OUT lets it go (SPEC-EDGE §4.2): the skid tank's unloading readings, the agent truck's QC sampling with the agent's signature. */
export default function ProcessPage() {
  const t = useTranslations("process");
  const { errorText } = useReasonText();
  const [notice, setNotice] = useState<NoticeText>(null);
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
    setChosen(null);
    setNotice(ok(t("saved", { what, plate: v.plate })));
    await reload();
  }

  const visit = visits.find((v) => v.id === chosen);
  return (
    <Shell view="process" title={t("title")} subtitle={t("subtitle")}>
      <Notice text={notice} />
      <VisitList
        visits={visits}
        onChoose={(id) => {
          setNotice(null); // from here the notice is the modal's own: why its save failed
          setChosen(id);
        }}
        onReload={() => void reload().catch((e: unknown) => setNotice(errorText(e)))}
      />
      {visit && (
        <VisitDialog
          visit={visit}
          notice={notice}
          onSaved={saved}
          onNotice={setNotice}
          onClose={() => setChosen(null)}
        />
      )}
    </Shell>
  );
}
