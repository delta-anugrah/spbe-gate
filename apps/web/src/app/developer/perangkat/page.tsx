"use client";

import { useTranslations } from "next-intl";

import { Shell } from "@/components/shell";
import { Tabs } from "@/components/tabs";
import { CamerasPanel } from "@/app/developer/kamera-anpr/_parts/cameras-panel";
import { ReadersPanel } from "@/app/developer/reader-rfid/_parts/readers-panel";

import { BarriersPanel } from "./_parts/barriers-panel";
import { LoopsPanel } from "./_parts/loops-panel";
import { PlateChecksPanel } from "./_parts/plate-checks-panel";
import { RecordingPanel } from "./_parts/recording-panel";

/** Perangkat (Developer only): tab Reader RFID, tab Kamera ANPR, tab Palang, tab Loop, tab Rekaman (the plate cameras' recording) and tab Cek Kamera Plat (their reads beside the tags); /developer/reader-rfid and /developer/kamera-anpr redirect here. */
export default function DevicesPage() {
  const t = useTranslations("devicesPage");
  return (
    <Shell view="devDevices" title={t("title")} subtitle={t("subtitle")}>
      <Tabs
        label={t("title")}
        tabs={[
          { id: "rfid", label: t("tabs.rfid"), content: <ReadersPanel /> },
          { id: "anpr", label: t("tabs.anpr"), content: <CamerasPanel /> },
          { id: "palang", label: t("tabs.barrier"), content: <BarriersPanel /> },
          { id: "loop", label: t("tabs.loop"), content: <LoopsPanel /> },
          { id: "rekaman", label: t("tabs.recording"), content: <RecordingPanel /> },
          { id: "cek-plat", label: t("tabs.plateChecks"), content: <PlateChecksPanel /> },
        ]}
      />
    </Shell>
  );
}
