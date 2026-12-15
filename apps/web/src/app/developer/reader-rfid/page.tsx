"use client";

import { useTranslations } from "next-intl";
import { useCallback, useEffect, useState } from "react";

import { Notice, type NoticeText, ok } from "@/components/notice";
import { ReaderPick, RfidReads, useRfidLive } from "@/components/rfid-reads";
import { Shell } from "@/components/shell";
import { type ReaderLive, type RfidReader, rfid, type RfidSetup } from "@/lib/rfid";
import { useReasonText } from "@/lib/reasons";

import { ReaderFormDialog } from "./_parts/reader-form";
import { ReaderList } from "./_parts/reader-list";
import { SimTag } from "./_parts/sim-tag";

interface LiveProps {
  readers: RfidReader[];
  live: { readers: ReaderLive[]; at: number } | null;
  onError: (e: unknown) => void;
}

/** What one reader reads now, to try it at the gate or the desk; a simulated one takes a typed tag. */
function LiveTags({ readers, live, onError }: LiveProps) {
  const t = useTranslations("rfidReaders");
  const [code, setCode] = useState<string | null>(null);
  const picked = readers.find((r) => r.code === code) ?? readers.at(0);
  if (!picked) return null;
  const now = live?.readers.find((r) => r.code === picked.code);
  return (
    <RfidReads
      title={t("liveTitle")}
      reads={now?.reads ?? []}
      now={live?.at ?? 0}
      tools={
        <>
          <ReaderPick readers={readers} code={picked.code} onCode={setCode} live={now} />
          {picked.driver === "sim" && picked.enabled && (
            <SimTag code={picked.code} onError={onError} />
          )}
        </>
      }
    />
  );
}

/** Reader RFID (Developer only): the readers at the gate and at the desk, used by the edge within seconds of a save. */
export default function RfidReadersPage() {
  const t = useTranslations("rfidReaders");
  const { errorText } = useReasonText();
  const [notice, setNotice] = useState<NoticeText>(null);
  const [setup, setSetup] = useState<RfidSetup>({ readers: [], lanes: [] });
  const [editing, setEditing] = useState<RfidReader | "new" | null>(null);
  const live = useRfidLive();
  const onError = useCallback((e: unknown) => setNotice(errorText(e)), [errorText]);
  const reload = useCallback(async () => setSetup(await rfid.setup()), []);

  useEffect(() => {
    rfid.setup().then(setSetup).catch(onError);
  }, [onError]);

  async function saved(reader: RfidReader) {
    setEditing(null);
    setNotice(ok(t("saved", { code: reader.code })));
    await reload();
  }

  return (
    <Shell view="devRfid" title={t("title")} subtitle={t("subtitle")}>
      <Notice text={notice} />
      <ReaderList
        readers={setup.readers}
        live={live?.readers ?? []}
        reload={reload}
        onNotice={setNotice}
        onAdd={() => setEditing("new")}
        onEdit={setEditing}
      />
      <LiveTags readers={setup.readers} live={live} onError={onError} />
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
    </Shell>
  );
}
