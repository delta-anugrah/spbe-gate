"use client";

import { useTranslations } from "next-intl";
import { useCallback, useEffect, useState } from "react";

import { Notice, type NoticeText, ok } from "@/components/notice";
import { Shell } from "@/components/shell";
import { type AnprCamera, anprCameras, type AnprSetup } from "@/lib/anpr-cameras";
import { useReasonText } from "@/lib/reasons";
import { usePoll } from "@/lib/use-poll";

import { CameraFormDialog } from "./_parts/camera-form";
import { CameraList } from "./_parts/camera-list";
import { CameraPreview } from "./_parts/camera-preview";

const LIVE_MS = 3000;

/** Kamera ANPR (Developer only): each lane's plate CCTV, used by the edge within seconds of a save. */
export default function AnprCamerasPage() {
  const t = useTranslations("anprCameras");
  const { errorText } = useReasonText();
  const [notice, setNotice] = useState<NoticeText>(null);
  const [setup, setSetup] = useState<AnprSetup>({ cameras: [], lanes: [] });
  const [editing, setEditing] = useState<AnprCamera | "new" | null>(null);
  const [live] = usePoll(anprCameras.live, LIVE_MS);
  const onError = useCallback((e: unknown) => setNotice(errorText(e)), [errorText]);
  const reload = useCallback(async () => setSetup(await anprCameras.setup()), []);

  useEffect(() => {
    anprCameras.setup().then(setSetup).catch(onError);
  }, [onError]);

  async function saved(camera: AnprCamera) {
    setEditing(null);
    setNotice(ok(t("saved", { code: camera.code })));
    await reload();
  }

  return (
    <Shell view="devAnpr" title={t("title")} subtitle={t("subtitle")}>
      <Notice text={notice} />
      <CameraList
        cameras={setup.cameras}
        live={live ?? []}
        reload={reload}
        onNotice={setNotice}
        onAdd={() => setEditing("new")}
        onEdit={setEditing}
      />
      <CameraPreview cameras={setup.cameras} />
      {editing && (
        <CameraFormDialog
          camera={editing === "new" ? null : editing}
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
