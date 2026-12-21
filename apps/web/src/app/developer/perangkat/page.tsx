"use client";

import { useTranslations } from "next-intl";

import { Shell } from "@/components/shell";
import { Tabs } from "@/components/tabs";
import { CamerasPanel } from "@/app/developer/kamera-anpr/_parts/cameras-panel";
import { ReadersPanel } from "@/app/developer/reader-rfid/_parts/readers-panel";

import { BarriersPanel } from "./_parts/barriers-panel";
import { LoopsPanel } from "./_parts/loops-panel";

/** Perangkat (Developer only): tab Reader RFID, tab Kamera ANPR, tab Palang and tab Loop; /developer/reader-rfid and /developer/kamera-anpr redirect here. */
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
        ]}
      />
    </Shell>
  );
}
