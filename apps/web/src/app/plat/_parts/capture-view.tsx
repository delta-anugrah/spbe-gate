"use client";

import { useTranslations } from "next-intl";

import { Viewer } from "@/components/viewer";
import { type PlateCapture, plateCaptureUrl } from "@/lib/api";
import { SECONDS } from "@/lib/format";

export const CONF_DIGITS = 2;

/** Whether the plate read is a registered vehicle, and which. */
export function VehicleMatch({ capture }: { capture: PlateCapture }) {
  const t = useTranslations("plate");
  const type = useTranslations("vehicleType");
  const v = capture.vehicle;
  return v ? (
    <>
      <span className="tag ok">{t("registered")}</span>{" "}
      {t("vehicleLine", { type: type(v.type), company: v.company })}
    </>
  ) : (
    <span className="tag warn">{t("unregistered")}</span>
  );
}

/** The frame the plate was read in, the plate as normalised, and whether it is a registered vehicle. */
export function CaptureView({ source, capture }: { source: string; capture: PlateCapture }) {
  const t = useTranslations("plate");
  return (
    <div className="capture" role="status">
      <Viewer
        src={plateCaptureUrl(source, capture.at)}
        label={t("caught", { time: SECONDS.format(new Date(capture.at)) })}
        empty=""
        live={false}
      />
      <div className="plate">{capture.plate}</div>
      <p className="muted">
        {t("conf", { conf: capture.conf.toFixed(CONF_DIGITS), raw: capture.raw_text })}
      </p>
      <p>
        <VehicleMatch capture={capture} />
      </p>
    </div>
  );
}
