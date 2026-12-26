"use client";

import { useTranslations } from "next-intl";
import { type MouseEvent, useLayoutEffect, useRef, useState } from "react";

import { ButtonIcon } from "./button-icon";
import { InfoDialog } from "./dialog";

const MAX = 5; // times the fitted size: past it a gate photo is only blur
const PRESS = 3; // a press on the photo goes straight here, and back

const HALF = 0.5;

/** The zoom of a scrolling box, keeping the same part of the photo in its middle. */
function useZoom() {
  const [zoom, setZoom] = useState(1);
  const box = useRef<HTMLDivElement>(null);
  const spot = useRef({ x: HALF, y: HALF }); // the part of the photo in the middle, 0 to 1

  useLayoutEffect(() => {
    const b = box.current;
    if (!b) return;
    b.scrollLeft = spot.current.x * b.scrollWidth - b.clientWidth * HALF;
    b.scrollTop = spot.current.y * b.scrollHeight - b.clientHeight * HALF;
  }, [zoom]);

  function step(by: number) {
    const b = box.current;
    if (!b) return;
    spot.current = {
      x: (b.scrollLeft + b.clientWidth * HALF) / b.scrollWidth,
      y: (b.scrollTop + b.clientHeight * HALF) / b.scrollHeight,
    };
    setZoom(zoom + by);
  }

  function press(e: MouseEvent<HTMLImageElement>) {
    const r = e.currentTarget.getBoundingClientRect();
    spot.current = { x: (e.clientX - r.left) / r.width, y: (e.clientY - r.top) / r.height };
    setZoom(zoom === 1 ? PRESS : 1);
  }

  return { zoom, box, step, press };
}

/** A photo in a dialog: fitted at first, larger with the buttons or a press on the spot to see; moved by scrolling. */
export function PhotoZoom(props: { src: string; caption: string; onClose: () => void }) {
  const t = useTranslations("photoZoom");
  const { zoom, box, step, press } = useZoom();
  const size = `calc(100% * ${zoom})`;

  return (
    <InfoDialog title={props.caption} onClose={props.onClose} wide>
      <div ref={box} className="photo-zoom" data-no-swipe>
        {/* the buttons below do the same from a keyboard */}
        <img
          src={props.src}
          alt={props.caption}
          className={zoom === 1 ? undefined : "in"}
          style={{ width: size, height: size }}
          onClick={press}
        />
      </div>
      <div className="photo-zoom-bar">
        <button type="button" disabled={zoom === 1} onClick={() => step(-1)}>
          <ButtonIcon name="minus" />
          {t("out")}
        </button>
        <output>{t("times", { zoom })}</output>
        <button type="button" disabled={zoom === MAX} onClick={() => step(1)}>
          <ButtonIcon name="plus" />
          {t("in")}
        </button>
      </div>
    </InfoDialog>
  );
}
