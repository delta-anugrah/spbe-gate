"use client";

import { useTranslations } from "next-intl";

import { Shell } from "@/components/shell";
import { Tabs } from "@/components/tabs";

import { FaceCheck } from "./_parts/face-check";
import { RegisterPanel } from "./daftar/_parts/register-panel";

/** Face ID, the home page: tab Uji (test the face check) and tab Daftar (register a driver's face; /daftar redirects here). */
export default function FaceIdPage() {
  const t = useTranslations("faceIdPage");
  return (
    <Shell view="faceId" title={t("title")} subtitle={t("subtitle")}>
      <Tabs
        label={t("title")}
        tabs={[
          { id: "uji", label: t("tabs.uji"), feature: "uji-wajah", content: <FaceCheck /> },
          {
            id: "daftar",
            label: t("tabs.daftar"),
            feature: "daftar-wajah",
            content: <RegisterPanel />,
          },
        ]}
      />
    </Shell>
  );
}
