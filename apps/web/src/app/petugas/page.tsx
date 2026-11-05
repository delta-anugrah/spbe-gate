"use client";

import { useTranslations } from "next-intl";
import { useCallback, useEffect, useState } from "react";

import { Notice } from "@/components/notice";
import { Shell } from "@/components/shell";
import { edge, type Staff } from "@/lib/api";
import { useReasonText } from "@/lib/reasons";

import { AddStaff } from "./_parts/add-staff";
import { StaffList } from "./_parts/staff-list";

/** Petugas: who may sign in (gate keepers, supervisors), and their PINs. */
export default function StaffPage() {
  const t = useTranslations("staffPage");
  const { errorText } = useReasonText();
  const [notice, setNotice] = useState<string | null>(null);
  const [adding, setAdding] = useState(false);
  const [staff, setStaff] = useState<Staff[]>([]);

  const reload = useCallback(async () => setStaff(await edge.staff()), []);

  useEffect(() => {
    edge
      .staff()
      .then(setStaff)
      .catch((e: unknown) => setNotice(errorText(e)));
  }, [errorText]);

  async function saved(s: Staff) {
    setAdding(false);
    setNotice(t("saved", { name: s.name, code: s.code }));
    await reload();
  }

  return (
    <Shell view="staff" title={t("title")} subtitle={t("subtitle")}>
      <Notice text={notice} />
      <StaffList
        staff={staff}
        reload={reload}
        onNotice={setNotice}
        onAdd={() => {
          setNotice(null);
          setAdding(true);
        }}
      />
      {adding && (
        <AddStaff
          notice={notice}
          onSaved={saved}
          onError={(e) => setNotice(errorText(e))}
          onClose={() => setAdding(false)}
        />
      )}
    </Shell>
  );
}
