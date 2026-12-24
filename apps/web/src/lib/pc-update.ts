/** The "Pembaruan aplikasi" card's data: the updater's status as the edge reads it (GET /api/v1/updates, Developer only). */

import { call } from "./call";

export const STEPS = [
  "verifikasi",
  "unduh",
  "siapkan",
  "tunggu-lajur",
  "cadangan",
  "pasang",
  "periksa",
  "selesai",
  "kembalikan",
] as const;
export const RESULTS = [
  "berjalan",
  "selesai",
  "dikembalikan",
  "gagal",
  "menunggu-lajur",
  "ditolak",
] as const;

/** The updater's reasons (status.json `kode`) shown in plain words; any other code is not shown. */
export const REASONS = ["cadangan", "galat", "jeda", "tujuan-berubah"] as const;

/** status.json (agen-lokasi writes it as root) plus the running release; tersedia false: the updater is not on this PC yet. */
export type PcUpdate = {
  tersedia: boolean;
  versi_app: string | null; // the release running now
  diminta: string | null; // a "Cek pembaruan" the updater has not taken yet, UTC ISO-8601
  terpasang?: string | null;
  tujuan?: string | null; // the cloud's target for this PC
  langkah?: string | null;
  hasil?: string | null;
  kode?: string | null;
  pemicu?: string | null;
  jeda?: boolean | null;
  diperiksa?: string | null; // the last report to the cloud that carried a target
  waktu?: string | null;
  pesan?: string | null; // short Indonesian text from the updater
};

export type UpdateAsked = { diminta: boolean; sudah: boolean };

export const pcUpdate = {
  status: () => call<PcUpdate>("/updates"),
  check: () => call<UpdateAsked>("/updates/checks", { method: "POST" }),
};

export const POLL_ACTIVE_MS = 3_000;
export const POLL_IDLE_MS = 30_000;

/** Whether an update is on its way: a press not yet taken, or a run in progress. */
export function running(s: PcUpdate | null): boolean {
  return s !== null && (s.diminta !== null || s.hasil === "berjalan");
}

/** Every 3 s while an update is on its way, else every 30 s. */
export function pollMs(s: PcUpdate | null): number {
  return running(s) ? POLL_ACTIVE_MS : POLL_IDLE_MS;
}

/** A message key for a known step or result, null for one this build does not know (shown as "-"). */
export function stepKey(s: PcUpdate): string | null {
  if (s.hasil && s.hasil !== "berjalan" && (RESULTS as readonly string[]).includes(s.hasil))
    return `results.${s.hasil}`;
  if (s.langkah && (STEPS as readonly string[]).includes(s.langkah)) return `steps.${s.langkah}`;
  return null;
}

/** A message key for a known `kode`, null for none or one this build does not know. */
export function reasonKey(s: PcUpdate): string | null {
  return s.kode && (REASONS as readonly string[]).includes(s.kode) ? `reasons.${s.kode}` : null;
}
