// The plate cameras set on the Kamera ANPR page (ADR 0004): CCTV over RTSP, one per lane.

import { call, send } from "./call";

const CHANNEL = { main: 101, sub: 102 } as const; // Hikvision
export const ANPR_CHANNELS = [CHANNEL.main, CHANNEL.sub] as const;
export type AnprChannel = (typeof ANPR_CHANNELS)[number];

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
  enabled: boolean;
  has_password: boolean; // the edge holds it sealed; it is never sent back
};

export type AnprCameraIn = Pick<
  AnprCamera,
  "name" | "lane_id" | "host" | "port" | "username" | "channel" | "enabled"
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
  // straight to the edge, which seals it: the web app never stores a camera password
  setPassword: (code: string, password: string) =>
    call<void>(`/anpr-secrets/${encodeURIComponent(code)}`, send("PUT", { password })),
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
  const { lane_id, channel, enabled } = form;
  return {
    camera: { name, lane_id, host, port, username, channel, enabled },
    password: form.password === "" ? null : form.password,
  };
}
