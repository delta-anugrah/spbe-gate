"use client";

import { useTranslations } from "next-intl";
import { type ReactNode, useCallback, useEffect, useState } from "react";

import { Notice, type NoticeText, info, ok } from "@/components/notice";
import { ReaderPick, RfidReads, useRfidLive } from "@/components/rfid-reads";
import { edge, type Vehicle } from "@/lib/api";
import { type RfidReader, rfid, type SeenTag } from "@/lib/rfid";
import { useReasonText } from "@/lib/reasons";

import { TagAction } from "./tag-action";
import { TagLookup } from "./tag-lookup";
import { TagUploadPanel } from "./tag-upload";

/** The enabled readers, the one picked and what it read lately; `onError` must be stable (it runs the load). */
export function useDeskReader(onError: (e: unknown) => void) {
  const [readers, setReaders] = useState<RfidReader[] | null>(null);
  const [code, setCode] = useState<string | null>(null);
  const live = useRfidLive();

  useEffect(() => {
    rfid
      .setup()
      .then((setup) => {
        const on = setup.readers.filter((r) => r.enabled);
        setReaders(on);
        setCode((c) => c ?? on.at(0)?.code ?? null);
      })
      .catch(onError);
  }, [onError]);

  const reader = live?.readers.find((r) => r.code === code);
  return { readers, code, setCode, reader, now: live?.at ?? 0 };
}

interface DeskReadsProps {
  desk: ReturnType<typeof useDeskReader>;
  title: string;
  action: (read: SeenTag) => ReactNode;
}

/** The tags in front of the picked reader, each with an action; a note when no reader is on. */
export function DeskReads({ desk, title, action }: DeskReadsProps) {
  const t = useTranslations("rfidTags");
  const { readers } = desk;
  if (readers === null) return null;
  if (readers.length === 0) return <Notice text={info(t("noReader"))} />;
  return (
    <RfidReads
      title={title}
      reads={desk.reader?.reads ?? []}
      now={desk.now}
      tools={
        <ReaderPick readers={readers} code={desk.code} onCode={desk.setCode} live={desk.reader} />
      }
      action={action}
    />
  );
}

/** Kendaraan's tab Tag RFID: check a tag, or hold one up to a reader (its registration desk antenna) and give it to a vehicle. */
export function TagPanel() {
  const t = useTranslations("rfidTags");
  const { errorNotice } = useReasonText();
  const [notice, setNotice] = useState<NoticeText>(null);
  const [vehicles, setVehicles] = useState<Vehicle[]>([]);
  const onError = useCallback((e: unknown) => setNotice(errorNotice(e)), [errorNotice]);
  const desk = useDeskReader(onError);

  useEffect(() => {
    edge.vehicles().then(setVehicles).catch(onError);
  }, [onError]);

  async function registered(vehicle: Vehicle, epc: string) {
    setNotice(ok(t("registered", { epc, plate: vehicle.plate })));
    setVehicles(await edge.vehicles());
  }

  return (
    <>
      <Notice text={notice} />
      <TagLookup vehicles={vehicles} />
      <DeskReads
        desk={desk}
        title={t("readsTitle")}
        action={(read) => (
          <TagAction read={read} vehicles={vehicles} onRegistered={registered} onError={onError} />
        )}
      />
      <TagUploadPanel onError={onError} />
    </>
  );
}
