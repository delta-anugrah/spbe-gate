"use client";

import { useTranslations } from "next-intl";
import {
  type CSSProperties,
  type PointerEvent,
  type RefObject,
  useEffect,
  useRef,
  useState,
} from "react";

import { ButtonIcon } from "@/components/button-icon";
import { NumberInput } from "@/components/inputs";
import type { NoticeText } from "@/components/notice";
import {
  type AnprCamera,
  anprCameras,
  dragArea,
  type ReadArea,
  validArea,
} from "@/lib/anpr-cameras";
import { useBusy } from "@/lib/use-busy";

const PERCENT = 100;
const FIELDS = ["x", "y", "w", "h"] as const;
const WIDESCREEN = { width: 16, height: 9 }; // the picture's shape until its first frame comes
const DEFAULT_RATIO = WIDESCREEN.width / WIDESCREEN.height;
const pct = (v: number) => `${v * PERCENT}%`;

/** The live picture's width over height, read off the viewer's <img> as its frames come (the box sits on the picture, not its letterbox). */
function usePictureRatio(): [RefObject<HTMLDivElement | null>, number | null] {
  const ref = useRef<HTMLDivElement>(null);
  const [ratio, setRatio] = useState<number | null>(null);
  useEffect(() => {
    const img = ref.current?.closest(".viewer")?.querySelector("img");
    if (!img) return;
    const read = () => {
      if (img.naturalWidth > 0) setRatio(img.naturalWidth / img.naturalHeight);
    };
    read();
    img.addEventListener("load", read);
    return () => img.removeEventListener("load", read);
  }, []);
  return [ref, ratio];
}

/** Over the live view: the read area, and while editing the box a finger or a mouse drags out. */
export function ReadAreaMarks({
  area,
  editing,
  onDraw,
}: {
  area: ReadArea | null;
  editing: boolean;
  onDraw: (area: ReadArea | null) => void;
}) {
  const t = useTranslations("anprCameras");
  const [ref, ratio] = usePictureRatio();
  const start = useRef<{ x: number; y: number } | null>(null);

  function at(e: PointerEvent<HTMLDivElement>) {
    const r = e.currentTarget.getBoundingClientRect();
    return { x: (e.clientX - r.left) / r.width, y: (e.clientY - r.top) / r.height };
  }
  const handlers = editing
    ? {
        onPointerDown: (e: PointerEvent<HTMLDivElement>) => {
          e.currentTarget.setPointerCapture(e.pointerId);
          start.current = at(e);
        },
        onPointerMove: (e: PointerEvent<HTMLDivElement>) => {
          if (start.current) onDraw(dragArea(start.current, at(e)));
        },
        onPointerUp: () => {
          start.current = null;
        },
      }
    : {};
  return (
    <div
      ref={ref}
      className={editing ? "read-area-frame editing" : "read-area-frame"}
      style={{ "--ratio": ratio ?? DEFAULT_RATIO } as CSSProperties}
      {...handlers}
    >
      {area && (
        <div
          className="read-area"
          style={{ left: pct(area.x), top: pct(area.y), width: pct(area.w), height: pct(area.h) }}
        >
          <span className="glass">{t("readArea")}</span>
        </div>
      )}
    </div>
  );
}

type AreaText = Record<(typeof FIELDS)[number], string>;

const ONE_DECIMAL = 10;
const asText = (a: ReadArea | null): AreaText => {
  const show = (v: number) => String(Math.round(v * PERCENT * ONE_DECIMAL) / ONE_DECIMAL);
  return a
    ? { x: show(a.x), y: show(a.y), w: show(a.w), h: show(a.h) }
    : { x: "", y: "", w: "", h: "" };
};

/** The area as typed in percent, or null while a field is empty or it would be refused. */
function typed(text: AreaText): ReadArea | null {
  const part = (v: string) => (v.trim() === "" ? Number.NaN : Number(v) / PERCENT);
  const area = { x: part(text.x), y: part(text.y), w: part(text.w), h: part(text.h) };
  return validArea(area) ? area : null;
}

/** The area in percent for a keyboard: follows a box dragged on the picture, and a valid typed one moves the box. */
function AreaFields({
  draft,
  onDraft,
}: {
  draft: ReadArea | null;
  onDraft: (area: ReadArea | null) => void;
}) {
  const t = useTranslations("anprCameras");
  const [text, setText] = useState(() => asText(draft));
  const [shown, setShown] = useState(draft);
  if (draft !== shown) {
    setShown(draft); // a box dragged on the picture
    setText(asText(draft));
  }
  function type(field: (typeof FIELDS)[number], value: string) {
    const next = { ...text, [field]: value };
    const area = typed(next);
    setText(next);
    if (area) {
      setShown(area); // typed, not dragged: keep the text as typed
      onDraft(area);
    }
  }
  return (
    <div className="read-area-fields">
      {FIELDS.map((f) => (
        <label key={f}>
          {t(`readAreaField.${f}`)}
          <NumberInput min={0} max={PERCENT} value={text[f]} onValue={(v) => type(f, v)} />
        </label>
      ))}
    </div>
  );
}

/** The saved area in words, and the button that starts editing it. */
function ReadAreaSummary({ area, onEdit }: { area: ReadArea | null; onEdit: () => void }) {
  const t = useTranslations("anprCameras");
  const whole = (v: number) => Math.round(v * PERCENT);
  return (
    <div className="camera-buttons">
      <p className="muted">
        {area
          ? t("readAreaSet", {
              x: whole(area.x),
              y: whole(area.y),
              w: whole(area.w),
              h: whole(area.h),
            })
          : t("readAreaAll")}
      </p>
      <button type="button" onClick={onEdit}>
        <ButtonIcon name="edit" />
        {t("readAreaEdit")}
      </button>
    </div>
  );
}

type PanelProps = {
  camera: AnprCamera;
  draft: ReadArea | null;
  editing: boolean;
  onEdit: (on: boolean) => void;
  onDraft: (area: ReadArea | null) => void;
  reload: () => Promise<void>;
  onNotice: (text: NoticeText) => void;
};

/** Under the live view: the saved area in words, or the editor (the box dragged on the picture, or typed). */
export function ReadAreaPanel(props: PanelProps) {
  const { camera, draft, editing, onEdit, onDraft, reload, onNotice } = props;
  const t = useTranslations("anprCameras");
  const { busy, act } = useBusy(reload, onNotice);
  async function save(area: ReadArea | null) {
    const saved = async () => {
      await anprCameras.setReadArea(camera.id, area);
      onEdit(false); // only once saved: a refused save keeps the drawn box to fix
    };
    await act(camera.id, saved, t("readAreaSaved"));
  }
  if (!editing) return <ReadAreaSummary area={camera.read_area} onEdit={() => onEdit(true)} />;
  return (
    <fieldset className="read-area-edit" disabled={busy !== null}>
      <legend>{t("readArea")}</legend>
      <p className="muted">{t("readAreaHint")}</p>
      <AreaFields draft={draft} onDraft={onDraft} />
      <div className="camera-buttons">
        <button
          type="button"
          className="primary"
          disabled={!draft}
          onClick={() => void save(draft)}
        >
          <ButtonIcon name="check" />
          {t("readAreaSave")}
        </button>
        <button type="button" onClick={() => void save(null)}>
          <ButtonIcon name="photo" />
          {t("readAreaClear")}
        </button>
        <button type="button" onClick={() => onEdit(false)}>
          <ButtonIcon name="close" />
          {t("readAreaCancel")}
        </button>
      </div>
    </fieldset>
  );
}
