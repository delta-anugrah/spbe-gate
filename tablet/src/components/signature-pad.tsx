"use client";

import { type PointerEvent, useEffect, useRef } from "react";

/** A signature drawn with a finger or stylus; `onChange` gets it as a PNG data URL after each
    stroke, or null once cleared. */
export function SignaturePad({ onChange, label }: { onChange: (png: string | null) => void; label: string }) {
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
    g.lineWidth = 2.5;
    g.lineCap = g.lineJoin = "round";
    g.strokeStyle = "#0a1220";
  }, []);

  function at(e: PointerEvent<HTMLCanvasElement>): [number, number] {
    const box = e.currentTarget.getBoundingClientRect();
    return [e.clientX - box.left, e.clientY - box.top];
  }

  function down(e: PointerEvent<HTMLCanvasElement>) {
    const g = e.currentTarget.getContext("2d");
    if (!g) return;
    e.currentTarget.setPointerCapture(e.pointerId);
    drawing.current = true;
    g.beginPath();
    g.moveTo(...at(e));
  }

  function move(e: PointerEvent<HTMLCanvasElement>) {
    const g = e.currentTarget.getContext("2d");
    if (!drawing.current || !g) return;
    g.lineTo(...at(e));
    g.stroke();
  }

  function up(e: PointerEvent<HTMLCanvasElement>) {
    if (!drawing.current) return;
    drawing.current = false;
    onChange(e.currentTarget.toDataURL("image/png"));
  }

  function clear() {
    const c = canvas.current;
    c?.getContext("2d")?.clearRect(0, 0, c.width, c.height);
    onChange(null);
  }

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
        Hapus tanda tangan
      </button>
    </div>
  );
}
