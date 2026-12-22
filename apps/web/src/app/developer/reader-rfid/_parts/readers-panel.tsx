"use client";

import { useTranslations } from "next-intl";
import { useCallback, useEffect, useState } from "react";

import { Notice, type NoticeText, ok } from "@/components/notice";
import { ReaderPick, RfidReads, useRfidLive } from "@/components/rfid-reads";
import { edge, type Vehicle } from "@/lib/api";
import { type ReaderLive, type RfidReader, rfid, type RfidSetup, tagPlate } from "@/lib/rfid";
import { useReasonText } from "@/lib/reasons";

import { ElectronActions } from "./electron-actions";
import { ReaderFormDialog } from "./reader-form";
import { ReaderList } from "./reader-list";
import { SimTag } from "./sim-tag";

interface LiveProps {
  readers: RfidReader[];
  live: { readers: ReaderLive[]; at: number } | null;
  vehicles: Vehicle[];
  onError: (e: unknown) => void;
  onNotice: (text: NoticeText) => void;
  onSaved: (reader: RfidReader) => Promise<void>;
}

/** A read tag's plate, "Belum terdaftar", or the plate marked blocked. */
function usePlateOf(vehicles: Vehicle[]) {
  const tr = useTranslations("rfidReads");
  return (epc: string) => {
    const p = tagPlate(vehicles, epc);
    if (!p) return tr("plateUnknown");
    return p.blocked ? tr("plateBlocked", { plate: p.plate }) : p.plate;
  };
}

/** What one reader reads now, to try it at the gate or the desk; a simulated one takes a typed tag, an Electron one has its tools. */
function LiveTags({ readers, live, vehicles, onError, onNotice, onSaved }: LiveProps) {
  const t = useTranslations("rfidReaders");
  const plateOf = usePlateOf(vehicles);
  const [code, setCode] = useState<string | null>(null);
  const picked = readers.find((r) => r.code === code) ?? readers.at(0);
  if (!picked) return null;
  const now = live?.readers.find((r) => r.code === picked.code);
  return (
    <>
      <RfidReads
        title={t("liveTitle")}
        reads={now?.reads ?? []}
        now={live?.at ?? 0}
        plateOf={plateOf}
        tools={
          <>
            <ReaderPick readers={readers} code={picked.code} onCode={setCode} live={now} />
            {picked.driver === "sim" && picked.enabled && (
              <SimTag code={picked.code} onError={onError} />
            )}
          </>
        }
      />
      <ElectronActions reader={picked} onNotice={onNotice} onSaved={onSaved} />
    </>
  );
}

/** Perangkat's tab Reader RFID (Developer only): the readers at the gate and at the desk, used by the edge within seconds of a save. */
export function ReadersPanel() {
  const t = useTranslations("rfidReaders");
  const { errorNotice } = useReasonText();
  const [notice, setNotice] = useState<NoticeText>(null);
  const [setup, setSetup] = useState<RfidSetup>({ readers: [], lanes: [] });
  const [editing, setEditing] = useState<RfidReader | "new" | null>(null);
  const [vehicles, setVehicles] = useState<Vehicle[]>([]);
  const live = useRfidLive();
  const onError = useCallback((e: unknown) => setNotice(errorNotice(e)), [errorNotice]);
  const reload = useCallback(async () => setSetup(await rfid.setup()), []);

  useEffect(() => {
    rfid.setup().then(setSetup).catch(onError);
    edge.vehicles().then(setVehicles).catch(onError); // once: a tag given meanwhile shows on reopen
  }, [onError]);

  async function saved(reader: RfidReader) {
    setEditing(null);
    setNotice(ok(t("saved", { code: reader.code })));
    await reload();
  }

  return (
    <>
      <Notice text={notice} />
      <p className="muted">{t("subtitle")}</p>
      <ReaderList
        readers={setup.readers}
        live={live?.readers ?? []}
        reload={reload}
        onNotice={setNotice}
        onAdd={() => setEditing("new")}
        onEdit={setEditing}
      />
      <LiveTags
        {...{ live, vehicles, onError, onSaved: saved }}
        readers={setup.readers}
        onNotice={setNotice}
      />
      {editing && (
        <ReaderFormDialog
          reader={editing === "new" ? null : editing}
          lanes={setup.lanes}
          notice={notice}
          onSaved={saved}
          onError={onError}
          onClose={() => setEditing(null)}
        />
      )}
    </>
  );
}
