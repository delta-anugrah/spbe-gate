import { ApiError } from "./api";

/** Indonesian text for the reason codes the edge API returns. */
const MESSAGES: Record<string, string> = {
  MATCH: "Cocok",
  NO_MATCH: "Wajah tidak cocok dengan crew yang terdaftar",
  NOT_LIVE: "Bukan wajah asli (foto atau layar?)",
  NO_FACE: "Tidak ada wajah terlihat di kamera",
  TIMEOUT: "Waktu habis, wajah kurang lama terlihat jelas",
  TOO_SMALL: "Wajah terlalu jauh, mendekat ke kamera",
  YAW: "Hadapkan wajah lurus ke kamera",
  DARK: "Terlalu gelap",
  BRIGHT: "Terlalu terang atau silau",
  BLUR: "Gambar buram, diam sebentar",
  MULTIPLE_FACES: "Ada lebih dari satu wajah",
  PHOTO_COUNT: "Butuh 3 sampai 5 foto",
  BAD_IMAGE: "File bukan gambar yang bisa dibaca",
  PHOTO_TOO_LARGE: "Foto terlalu besar (maks 10 MB)",
  NO_CONSENT: "Crew belum memberi persetujuan data biometrik",
  NO_ENROLLED_FACE: "Belum ada wajah yang terdaftar",
  NO_FACE_CAMERA: "Kamera wajah tidak ditemukan",
  CAMERA_OFF: "Kamera wajah sedang dimatikan, nyalakan dulu",
  CAMERA_NOT_SWITCHABLE: "Kamera ini tidak bisa dimatikan",
  FACE_DRAFT_GONE: "Wajah yang diambil sudah tidak berlaku (lewat 10 menit), ambil wajah lagi",
  CREW_NOT_FOUND: "Crew tidak ditemukan",
  COMPANY_ROLE_MISMATCH: "Peran tidak cocok dengan perusahaan (AMT di transportir, driver di agen)",
  TEMPLATE_KEY_MISMATCH: "Kunci template wajah tidak cocok (FACE_TEMPLATE_KEY)",
  INVALID_INPUT: "Isian belum lengkap atau tidak valid",
  UNKNOWN_SOURCE: "Sumber kamera/video tidak dikenal",
  NO_ANPR_MODELS: "Model ANPR belum ada (jalankan make models)",
  NOT_A_VIDEO: "Sumber ini kamera langsung, tidak bisa dijeda",
  BAD_PLATE: "Nomor plat tidak sesuai format plat Indonesia",
  COMPANY_TYPE_MISMATCH: "Jenis tidak cocok dengan perusahaan (skid tank di transportir, truk agen di agen)",
  PLATE_TAKEN: "Plat ini sudah terdaftar",
  BAD_EPC: "Kode RFID tidak valid (heksadesimal, 8–64 karakter)",
  EPC_TAKEN: "Tag RFID ini sudah dipakai kendaraan lain",
  VEHICLE_NOT_FOUND: "Kendaraan tidak ditemukan",
};

export const VEHICLE_TYPE: Record<string, string> = { SKID_TANK: "Skid tank", AGENT_TRUCK: "Truk agen" };

export function message(reason: string): string {
  return MESSAGES[reason] ?? `Terjadi kesalahan (${reason})`;
}

export function errorText(e: unknown): string {
  return e instanceof ApiError ? message(e.reason) : "Edge tidak bisa dihubungi";
}
