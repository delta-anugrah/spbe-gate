"use client";

import { useTranslations } from "next-intl";

import { Shell } from "@/components/shell";
import { Tabs } from "@/components/tabs";
import { GrantsPanel } from "@/app/developer/hak-akses/_parts/grants-panel";
import { RolesPanel } from "@/app/developer/peran/_parts/roles-panel";

import { PagesPanel } from "./_parts/pages-panel";

/** Peran & Akses (Developer only): tab Peran, tab Hak Akses and tab Halaman; /developer/peran and /developer/hak-akses redirect here. */
export default function AccessPage() {
  const t = useTranslations("accessPage");
  return (
    <Shell view="devAccess" title={t("title")} subtitle={t("subtitle")}>
      <Tabs
        label={t("title")}
        tabs={[
          { id: "peran", label: t("tabs.peran"), content: <RolesPanel /> },
          { id: "hak-akses", label: t("tabs.hakAkses"), content: <GrantsPanel /> },
          { id: "halaman", label: t("tabs.halaman"), content: <PagesPanel /> },
        ]}
      />
    </Shell>
  );
}
