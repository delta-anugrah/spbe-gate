"use client";

import { useTranslations } from "next-intl";

import { Shell } from "@/components/shell";
import { Tabs } from "@/components/tabs";

import { FaceCheck } from "./_parts/face-check";
import { RegisterPanel } from "./daftar/_parts/register-panel";

/** AMT, the home page: tab Daftarkan Wajah (register a crew member's face, and their list; /daftar redirects here) and tab Cek Wajah (test the face check). */
export default function FaceIdPage() {
  const t = useTranslations("faceIdPage");
  return (
    <Shell view="faceId" title={t("title")} subtitle={t("subtitle")}>
      <Tabs
        label={t("title")}
        tabs={[
          {
            id: "daftar",
            label: t("tabs.daftar"),
            icon: "plus",
            feature: "daftar-wajah",
            content: <RegisterPanel />,
          },
          {
            id: "uji",
            label: t("tabs.uji"),
            icon: "face",
            feature: "uji-wajah",
            content: <FaceCheck />,
          },
        ]}
      />
    </Shell>
  );
}
