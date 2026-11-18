/** Typed calls to /api/pc: this PC's location agent (agen-lokasi). Kept out of api.ts, which is at its size limit. */

import { call, send } from "./call";

/** The agent's identity once activated, and how it is doing. Times are UTC ISO-8601. */
export type PcStatus = {
  aktif: boolean;
  nama: string | null; // PL-00012
  jenis: string | null;
  server: string;
  sertifikatSampai: string | null;
  laporTerakhir: string | null;
  antrian: number; // events waiting to be sent
  alarm: string[];
};

export type PcActivated = { nama: string; sertifikatSampai: string };

export const pc = {
  status: () => call<PcStatus>("/pc/status"),
  activate: (kode: string) => call<PcActivated>("/pc/aktivasi", send("POST", { kode })),
};
