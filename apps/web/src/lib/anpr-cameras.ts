// The plate cameras set on the Kamera ANPR page (ADR 0004): CCTV over RTSP, one per lane.

import { call, send } from "./call";

const CHANNEL = { main: 101, sub: 102 } as const; // Hikvision's numbers, kept for every brand
export const ANPR_CHANNELS = [CHANNEL.main, CHANNEL.sub] as const;
export type AnprChannel = (typeof ANPR_CHANNELS)[number];
// the edge builds each brand's RTSP and picture address (edge/spbe_edge/devices/anpr_cameras.py)
export const ANPR_BRANDS = ["hikvision", "dahua"] as const;
export type AnprBrand = (typeof ANPR_BRANDS)[number];

export type AnprCamera = {
  id: string;
  code: string; // ANPR-001, …
  name: string;
  lane_id: string;
  lane_code: string;
  host: string;
  port: number;
  username: string;
  channel: AnprChannel;
  brand: AnprBrand;
  enabled: boolean;
  has_password: boolean; // the edge holds it sealed; it is never sent back
  read_area: ReadArea | null; // null: the plate read looks at the whole picture
};

/** The part of the picture the plate read looks at, as fractions of the frame (the edge's vision/anpr/area.py). */
export type ReadArea = { x: number; y: number; w: number; h: number };
export const READ_AREA_MIN = 0.05; // the edge's floor too: a sliver could never hold a plate
const EDGE_SLACK = 1e-6;

/** Whether the server and the edge take this area: inside the frame and not too thin. */
export function validArea(a: ReadArea): boolean {
  const inside = (v: number) => Number.isFinite(v) && v >= 0 && v <= 1;
  return (
    [a.x, a.y, a.w, a.h].every(inside) &&
    a.w >= READ_AREA_MIN &&
    a.h >= READ_AREA_MIN &&
    a.x + a.w <= 1 + EDGE_SLACK &&
    a.y + a.h <= 1 + EDGE_SLACK
  );
}

const STEP = 1000; // a tenth of a percent is finer than any finger
const round = (v: number) => Math.round(Math.min(1, Math.max(0, v)) * STEP) / STEP;

/** The box dragged between two points (fractions of the picture, any order, clamped to it); null while too thin. */
export function dragArea(
  a: { x: number; y: number },
  b: { x: number; y: number },
): ReadArea | null {
  const [x0, x1] = [round(Math.min(a.x, b.x)), round(Math.max(a.x, b.x))];
  const [y0, y1] = [round(Math.min(a.y, b.y)), round(Math.max(a.y, b.y))];
  const area = { x: x0, y: y0, w: round(x1 - x0), h: round(y1 - y0) };
  return validArea(area) ? area : null;
}

export type AnprCameraIn = Pick<
  AnprCamera,
  "name" | "lane_id" | "host" | "port" | "username" | "channel" | "brand" | "enabled"
>;

export type AnprSetup = { cameras: AnprCamera[]; lanes: { id: string; code: string }[] };

/** A camera as the edge runs it: whether its stream gives frames. */
export type CameraLive = { code: string; lane: string; has_password: boolean; live: boolean };

export const anprCameras = {
  setup: () => call<AnprSetup>("/anpr-cameras"),
  create: (camera: AnprCameraIn) => call<AnprCamera>("/anpr-cameras", send("POST", camera)),
  update: (id: string, camera: AnprCameraIn) =>
    call<AnprCamera>(`/anpr-cameras/${id}`, send("PUT", camera)),
  remove: (id: string) => call<void>(`/anpr-cameras/${id}`, { method: "DELETE" }),
  // passed on to the edge, which seals it: the web app never stores a camera password
  setPassword: (id: string, password: string) =>
    call<void>(`/anpr-cameras/${id}/password`, send("PUT", { password })),
  setReadArea: (id: string, area: ReadArea | null) =>
    call<void>(`/anpr-cameras/${id}/read-area`, send("PUT", { area })),
  live: () => call<CameraLive[]>("/anpr/cameras"),
};

/** The lane's live view on the edge, the same source the Plat page shows. */
export const laneSource = (laneCode: string): string => `lane:${laneCode}`;

// the server's rules too (server/anpr-cameras.ts): the form saves nothing they would refuse
const LIMITS = { nameMin: 3, portMax: 65535, passwordMax: 128 };
const LOGIN = /^[^\s:@/]+$/;

/** The Kamera ANPR form as typed; an empty password keeps the one the edge holds. */
export type CameraForm = Omit<AnprCameraIn, "port"> & { port: string; password: string };

/** What the form saves (the camera, and a new password or null), or null while something would be refused. */
export function cameraInput(
  form: CameraForm,
): { camera: AnprCameraIn; password: string | null } | null {
  const port = Number(form.port);
  const name = form.name.trim();
  const host = form.host.trim();
  const username = form.username.trim();
  const ok =
    Number.isInteger(port) &&
    port >= 1 &&
    port <= LIMITS.portMax &&
    name.length >= LIMITS.nameMin &&
    host !== "" &&
    form.lane_id !== "" &&
    LOGIN.test(username) &&
    form.password.length <= LIMITS.passwordMax;
  if (!ok) return null;
  const { lane_id, channel, brand, enabled } = form;
  return {
    camera: { name, lane_id, host, port, username, channel, brand, enabled },
    password: form.password === "" ? null : form.password,
  };
}
