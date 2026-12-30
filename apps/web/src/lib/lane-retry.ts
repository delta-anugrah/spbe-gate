/** The gate keeper's retries by the Gate page's cameras (Abel 2026-12-17): the edge says when each is taken. */

import type { Lane } from "./api";
import { call } from "./call";

export type LaneRetry = {
  plate_reread: boolean; // "Baca plat lagi": held on the identity, or gone on with ANPR_MISS
  face_rescan: boolean; // "Scan ulang Face ID": the face failed, before the barrier
};

/** The plate camera's read of the pass: Claude reading it now, and who read `plate`. */
export type LanePlate = {
  plate_reading?: boolean; // the gate keeper waits; never says who reads (Claude, kept from the tablet)
  plate_by_tag?: boolean; // the tag gives the plate: the Gate page says nothing about the plate camera
  plate_source?: "local" | "backup" | "RFID" | null; // backup: Claude // null: typed or none; RFID: plate_from_rfid gave the tag's vehicle
};

const post = (id: string, action: string) =>
  call<Lane>(`/lanes/${encodeURIComponent(id)}/${action}`, { method: "POST" });

export const laneRetry = {
  face: (id: string) => post(id, "retry-face"),
  plate: (id: string) => post(id, "reread-plate"), // the ANPR camera again, up to identify_s
};
