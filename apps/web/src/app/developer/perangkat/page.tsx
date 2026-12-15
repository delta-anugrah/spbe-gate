"use client";

import { useTranslations } from "next-intl";

import { Shell } from "@/components/shell";
import { Tabs } from "@/components/tabs";
import { CamerasPanel } from "@/app/developer/kamera-anpr/_parts/cameras-panel";
import { ReadersPanel } from "@/app/developer/reader-rfid/_parts/readers-panel";

/** Perangkat (Developer only): tab Reader RFID and tab Kamera ANPR; /developer/reader-rfid and /developer/kamera-anpr redirect here. */
export default function DevicesPage() {
  const t = useTranslations("devicesPage");
  return (
    <Shell view="devDevices" title={t("title")} subtitle={t("subtitle")}>
      <Tabs
        label={t("title")}
        tabs={[
          { id: "rfid", label: t("tabs.rfid"), content: <ReadersPanel /> },
          { id: "anpr", label: t("tabs.anpr"), content: <CamerasPanel /> },
        ]}
      />
    </Shell>
  );
}
