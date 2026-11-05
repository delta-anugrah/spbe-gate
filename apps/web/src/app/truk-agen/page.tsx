"use client";

import { useTranslations } from "next-intl";
import { useState } from "react";

import { AgentTruck } from "@/components/load/agent-truck";
import { Amount, LoadPanel } from "@/components/load/panel";
import { Shell } from "@/components/shell";
import { INT } from "@/lib/format";
import { amountOf, BED_SIZE, layersOf } from "@/lib/load";

// Where the picture starts: the bed half loaded.
const START = "280";

/** Truk agen: the agent truck loaded with the cylinders set. */
export default function TruckPage() {
  const t = useTranslations("load.truck");
  const [cylinders, setCylinders] = useState<string>(START);
  const count = Math.min(Math.floor(amountOf(cylinders)), BED_SIZE);
  const shown = { count: INT.format(count), max: INT.format(BED_SIZE), layers: layersOf(count) };
  return (
    <Shell view="truck" title={t("title")} subtitle={t("subtitle")}>
      <LoadPanel
        title={t("panel")}
        summary={t("summary", shown)}
        picture={
          <AgentTruck
            count={count}
            label={t("label", shown)}
            title={t("picture", shown)}
            sign={t("sign")}
          />
        }
      >
        <Amount
          label={t("count")}
          value={cylinders}
          onValue={setCylinders}
          max={BED_SIZE}
          step={1}
        />
        {amountOf(cylinders) > BED_SIZE && <p className="load-full">{t("full", shown)}</p>}
      </LoadPanel>
    </Shell>
  );
}
