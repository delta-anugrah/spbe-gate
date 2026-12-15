"use client";

import { useTranslations } from "next-intl";
import { useCallback, useEffect, useState } from "react";

import { Notice, type NoticeText, info, ok } from "@/components/notice";
import { ReaderPick, RfidReads, useRfidLive } from "@/components/rfid-reads";
import { Shell } from "@/components/shell";
import { edge, type Vehicle } from "@/lib/api";
import { type RfidReader, rfid } from "@/lib/rfid";
import { useReasonText } from "@/lib/reasons";

import { TagAction } from "./_parts/tag-action";
import { TagLookup } from "./_parts/tag-lookup";

/** Tag RFID: a tag held up to a reader (its registration desk antenna), then given to a vehicle. */
export default function RfidTagsPage() {
  const t = useTranslations("rfidTags");
  const { errorText } = useReasonText();
  const [notice, setNotice] = useState<NoticeText>(null);
  const [readers, setReaders] = useState<RfidReader[] | null>(null);
  const [vehicles, setVehicles] = useState<Vehicle[]>([]);
  const [code, setCode] = useState<string | null>(null);
  const live = useRfidLive();
  const onError = useCallback((e: unknown) => setNotice(errorText(e)), [errorText]);

  useEffect(() => {
    Promise.all([rfid.setup(), edge.vehicles()])
      .then(([setup, list]) => {
        const on = setup.readers.filter((r) => r.enabled);
        setReaders(on);
        setCode((c) => c ?? on.at(0)?.code ?? null);
        setVehicles(list);
      })
      .catch(onError);
  }, [onError]);

  async function registered(vehicle: Vehicle, epc: string) {
    setNotice(ok(t("registered", { epc, plate: vehicle.plate })));
    setVehicles(await edge.vehicles());
  }

  const reader = live?.readers.find((r) => r.code === code);
  return (
    <Shell view="rfidTags" title={t("title")} subtitle={t("subtitle")}>
      <Notice text={notice} />
      {readers?.length === 0 && <Notice text={info(t("noReader"))} />}
      <TagLookup vehicles={vehicles} />
      {readers && readers.length > 0 && (
        <RfidReads
          title={t("readsTitle")}
          reads={reader?.reads ?? []}
          now={live?.at ?? 0}
          tools={<ReaderPick readers={readers} code={code} onCode={setCode} live={reader} />}
          action={(read) => (
            <TagAction
              read={read}
              vehicles={vehicles}
              onRegistered={registered}
              onError={onError}
            />
          )}
        />
      )}
    </Shell>
  );
}
