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
  NO_CANDIDATES: "Belum ada awak terdaftar (dengan wajah) untuk kendaraan ini",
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
  BAD_VALIDITY: "Tanggal berlaku sampai harus sesudah tanggal berlaku dari",
  PRODUCT_MISMATCH: "Produk tidak cocok (SPA untuk LPG curah, LO untuk tabung)",
  SPA_NEEDS_SKID_TANK: "SPA harus untuk satu skid tank yang terdaftar",
  UNKNOWN_VEHICLE: "Kendaraan tidak terdaftar (daftarkan dulu di halaman Kendaraan)",
  UNKNOWN_COMPANY: "Perusahaan tidak dikenal",
  LO_NEEDS_AGENT: "LO harus untuk perusahaan agen",
  VEHICLE_COMPANY_MISMATCH: "Kendaraan bukan milik perusahaan ini",
  DOCUMENT_TAKEN: "Nomor dokumen ini sudah ada",
  DOCUMENT_NOT_FOUND: "Dokumen tidak ditemukan",
  DOCUMENT_NOT_OPEN: "Dokumen sudah dipakai, selesai, atau dibatalkan",
  NO_SITE: "Data site belum ada di edge",
  UNKNOWN_LANE: "Lajur gate tidak dikenal",
  NOT_IN_HOLD: "Lajur tidak sedang menunggu keputusan",
  NOTHING_TO_ALLOW: "Kendaraan tidak dikenal tidak bisa diizinkan: baca tag atau ketik platnya, atau tolak",
  NOT_AT_CHECKLIST: "Lajur tidak sedang di checklist",
  NOT_A_FACE_HOLD: "Cek wajah hanya bisa diulang saat wajah bermasalah",
  NOT_AN_OUT_LANE: "Hanya untuk lajur keluar",
  NOT_AT_EXIT_CHECK: "Lajur tidak sedang menunggu jumlah keluar",
  NOT_A_VISIT_HOLD: "Cek ulang hanya untuk kunjungan yang belum lengkap",
  QTY_REQUIRED: "Isi jumlah tabung isi yang dibawa keluar",
  UNKNOWN_VISIT: "Kunjungan tidak ditemukan",
  VISIT_CLOSED: "Kendaraan sudah keluar",
  NOT_RECEIVING: "Parameter bongkar hanya untuk skid tank",
  NOT_DISPATCH: "QC sampling hanya untuk truk agen",
  START_FIRST: "Isi parameter awal bongkar dulu",
  ALREADY_RECORDED: "Sudah dicatat sebelumnya",
  BAD_SIGNATURE: "Tanda tangan tidak terbaca, ulangi",
  NO_PLATE_IN_PHOTO: "Tidak ada plat yang terbaca di foto ini",
  NOT_IDENTIFYING: "Lajur sedang tidak mengenali kendaraan (tekan Kendaraan lewat dulu)",
};

/** What a lane HOLD (or a flag) means, for the gate keeper (SPEC-EDGE §4.1 codes). */
export const HOLD_TEXT: Record<string, string> = {
  VEHICLE_UNKNOWN: "Kendaraan tidak dikenal: tag dan plat tidak terdaftar",
  RFID_MISSING: "Tag RFID tidak terbaca, hanya plat",
  PLATE_RFID_MISMATCH: "Plat dan tag RFID milik kendaraan yang berbeda",
  DOC_NOT_FOUND: "Tidak ada SPA/LO aktif untuk kendaraan ini",
  FACE_MISMATCH: "Wajah tidak cocok dengan awak yang terdaftar",
  FACE_TIMEOUT: "Wajah tidak terlihat jelas sampai waktu habis",
  LIVENESS_FAIL: "Wajah tidak lolos uji keaslian (foto atau layar?)",
  NO_ENROLLED_CREW: "Belum ada awak terdaftar (dengan wajah) untuk kendaraan ini",
  CHECKLIST_TIMEOUT: "Checklist belum diisi",
  ANPR_MISS: "Plat tidak terbaca kamera",
  DOC_MULTIPLE: "Ada lebih dari satu dokumen aktif, dipakai yang paling awal",
  OVERRIDE: "Diizinkan gate keeper",
  NO_OPEN_VISIT: "Tidak ada catatan kendaraan ini masuk",
  UNLOADING_INCOMPLETE: "Parameter bongkar (awal dan akhir) belum diisi di halaman Proses",
  QC_MISSING: "QC sampling belum dicatat di halaman Proses",
  QTY_MISMATCH: "Jumlah tabung isi tidak sama dengan LO",
};

export const FLOW_TEXT: Record<string, string> = {
  RECEIVING: "Penerimaan (skid tank)",
  DISPATCH: "Penyaluran (truk agen)",
};

export const VEHICLE_TYPE: Record<string, string> = { SKID_TANK: "Skid tank", AGENT_TRUCK: "Truk agen" };

export const PRODUCT: Record<string, string> = {
  LPG_BULK: "LPG curah",
  LPG_3KG: "LPG 3 kg",
  LPG_5_5KG: "LPG 5,5 kg",
  LPG_12KG: "LPG 12 kg",
  LPG_50KG: "LPG 50 kg",
};

export function message(reason: string): string {
  return MESSAGES[reason] ?? `Terjadi kesalahan (${reason})`;
}

export function errorText(e: unknown): string {
  return e instanceof ApiError ? message(e.reason) : "Edge tidak bisa dihubungi";
}
