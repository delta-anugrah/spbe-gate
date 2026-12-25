"use client";

import { useTranslations } from "next-intl";
import { type PointerEvent, useEffect, useRef } from "react";

import { ButtonIcon } from "./button-icon";

const STROKE_PX = 2.5;
const INK = "#0a1220";

type Pointer = PointerEvent<HTMLCanvasElement>;

function at(e: Pointer): [number, number] {
  const box = e.currentTarget.getBoundingClientRect();
  return [e.clientX - box.left, e.clientY - box.top];
}

/** The canvas set up at the screen's resolution, and the stroke handlers that draw on it. */
function useInk(onChange: (png: string | null) => void) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const drawing = useRef(false);

  useEffect(() => {
    const c = canvas.current;
    if (!c) return;
    const box = c.getBoundingClientRect(); // draw at the screen's resolution, not the CSS box's
    c.width = Math.round(box.width * devicePixelRatio);
    c.height = Math.round(box.height * devicePixelRatio);
    const g = c.getContext("2d");
    if (!g) return;
    g.scale(devicePixelRatio, devicePixelRatio);
    g.lineWidth = STROKE_PX;
    g.lineCap = g.lineJoin = "round";
    g.strokeStyle = INK;
  }, []);

  const down = (e: Pointer): void => {
    const g = e.currentTarget.getContext("2d");
    if (!g) return;
    e.currentTarget.setPointerCapture(e.pointerId);
    drawing.current = true;
    g.beginPath();
    g.moveTo(...at(e));
  };
  const move = (e: Pointer): void => {
    const g = e.currentTarget.getContext("2d");
    if (!drawing.current || !g) return;
    g.lineTo(...at(e));
    g.stroke();
  };
  const up = (e: Pointer): void => {
    if (!drawing.current) return;
    drawing.current = false;
    onChange(e.currentTarget.toDataURL("image/png"));
  };
  const clear = (): void => {
    const c = canvas.current;
    c?.getContext("2d")?.clearRect(0, 0, c.width, c.height);
    onChange(null);
  };
  return { canvas, down, move, up, clear };
}

/** A signature drawn with a finger or stylus; `onChange` gets it as a PNG data URL after each stroke, or null once cleared. */
export function SignaturePad({
  onChange,
  label,
}: {
  onChange: (png: string | null) => void;
  label: string;
}) {
  const t = useTranslations("signature");
  const { canvas, down, move, up, clear } = useInk(onChange);
  return (
    <div className="signature">
      <canvas
        ref={canvas}
        role="img"
        aria-label={label}
        onPointerDown={down}
        onPointerMove={move}
        onPointerUp={up}
        onPointerCancel={up}
      />
      <button type="button" onClick={clear}>
        <ButtonIcon name="trash" />
        {t("clear")}
      </button>
    </div>
  );
}
