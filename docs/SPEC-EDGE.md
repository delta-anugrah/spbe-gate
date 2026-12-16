# SPEC — Edge Service

Stack: Python 3.11, `uv`, asyncio, FastAPI, SQLAlchemy 2 (asyncpg), Alembic, pydantic v2,
pydantic-settings, structlog, OpenCV ≥ 4.9, onnxruntime (opsional `onnxruntime-gpu`), httpx. Modbus TCP ditulis sendiri (§3.2).

Satu proses `spbe-edge` menjalankan semua komponen sebagai asyncio task; komponen saling bicara lewat
event bus in-process (bus.py), tanpa broker MQTT. Vision berat dijalankan di
`ThreadPoolExecutor` / proses terpisah agar event loop tidak blok.

---

## 1. Config (`edge/config.example.yaml`)

```yaml
site:
  code: SPBE-DEMO
  timezone: Asia/Jakarta
  enforcement: warn # warn | block

db: { url: postgresql+asyncpg://spbe:spbe@localhost:5432/spbe_edge }

central:
  base_url: https://central.example/api
  api_key_env: CENTRAL_API_KEY
  uplink_interval_s: 5
  downlink_master_interval_s: 60
  downlink_docs_interval_s: 15

# Serah ke agen-lokasi: hanya 127.0.0.1. token_file = file 0600 berisi 64 hex (None = /v1/outbox jawab 503).
serah: { port: 8471, token_file: null }

lanes:
  - id: IN-1
    direction: IN # IN | OUT
    purpose: MIXED # RECEIVING | DISPATCH | MIXED (ditentukan dari tipe kendaraan)
    anpr_camera: { url: rtsp://user:pass@10.10.1.11/stream1, driver: rtsp }
    face_camera: { url: tablet, driver: tablet } # bawaan: kamera depan tablet; atau rtsp / webcam
    io: { module: io-1, barrier_coil: 0, loop_input: 0 } # dua palang: barrier_coils: [palang 1, palang 2] (tersimpan left, right)
    # relay turun sendiri: close_coils: [palang 1, palang 2], sepanjang barrier_coils, tidak boleh sama dengannya.
    # IN dan OUT boleh berbagi palang hanya bila (module, barrier_coils, close_coils) persis sama.
    face_required: true
  - id: OUT-1
    direction: OUT
    purpose: MIXED
    anpr_camera: { url: rtsp://user:pass@10.10.1.21/stream1, driver: rtsp }
    face_camera: null
    io: { module: io-1, barrier_coil: 1, loop_input: 1 }
    face_required: false

devices:
  io_modules:
    - { id: io-1, driver: modbus_tcp, host: 10.10.1.6, port: 502, unit: 1 } # driver: sim untuk dev
    # relay palang saja (tanpa loop): driver usb_hid, atau esp32_http dengan host/port ESP32 dan key_env (nama env var kuncinya)

timeouts:
  identify_s: 6
  face_s: 15
  checklist_s: 300
  passing_s: 60
  barrier_pulse_ms: 500

anpr:
  mode: local # local | camera_http (pakai ANPR on-camera)
  detector: { model: models/plate_det.onnx, conf: 0.5, input: 640 }
  ocr: { engine: paddle_rec, model_dir: models/plate_rec }
  min_text_conf: 0.6
  vote_frames: 5

face:
  detector: yunet
  embedder: sface # sface | arcface_onnx (benchmark/berlisensi saja)
  liveness: minifasnet # minifasnet | none
  min_face_px: 80
  max_yaw_deg: 30
  min_blur_laplacian: 60.0

evidence: # foto bukti per lintasan (T-66)
  dir: null # installer: /var/lib/spbe-gate/data/frames; null = tidak disimpan
  retention_days: 90
  max_width: 640
  quality: 70 # 30-95
  match_threshold: 0.363 # cosine, tuning di lapangan
  live_threshold: 0.80
  window_frames: 7
  min_votes: 3
  keep_enrollment_photos: false
```

---

## 2. Bus topics (in-process)

Prefix: `lane/{lane}/`

| Topic         | Publisher    | Payload                                                                                                                                                                                      |
| ------------- | ------------ | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `rfid`        | devices/rfid | `{event_id, ts, epc, antenna, rssi}`                                                                                                                                                         |
| `loop`        | devices/io   | `{event_id, ts, state: "occupied"\|"clear"}`                                                                                                                                                 |
| `anpr`        | vision/anpr  | `{event_id, ts, plate, conf, raw_text, frame_ref, attempt_id}`; attempt_id = pass yang dibaca (null dari ANPR on-camera)                                                                     |
| `face`        | vision/face  | `{event_id, ts, attempt_id, reason, crew_id\|null, score, live_score}`; reason `MATCH\|NO_MATCH\|NOT_LIVE\|NO_FACE\|TIMEOUT\|NO_CANDIDATES`. Tanpa frame: foto wajah tidak disimpan (UU PDP) |
| face/request  | orchestrator | `{visit_attempt_id, candidates: [crew_id], timeout_s}`                                                                                                                                       |
| barrier/cmd   | orchestrator | `{event_id, action: "open"\|"close", reason, which: "both"\|"left"\|"right"}` (palang ganda: `which` dari `barrier_rules` per jenis kendaraan, bawaan both)                                  |
| barrier/state | devices/io   | `{ts, state: "open"\|"closed"\|"fault"}`                                                                                                                                                     |
| `state`       | orchestrator | snapshot lane (lihat §4.4), sama dengan jawaban GET /lanes/{lane}; nilai terakhir disimpan untuk subscriber baru                                                                             |
| `alert`       | orchestrator | `{event_id, ts, code, message, severity}`                                                                                                                                                    |

`frame_ref` belum diisi: foto bukti dicari dari attempt lewat GET `/lanes/{lane}/photo/{attempt}/{plate,face}.jpg` (§4).

---

## 3. Devices (`edge/spbe_edge/devices/`)

### 3.1 Interface (base.py)

```python
@dataclass(frozen=True)
class TagRead:     epc: str; antenna: int; rssi: float; ts: datetime

class RfidReader(Protocol):
    async def start(self) -> None: ...
    def reads(self) -> AsyncIterator[TagRead]: ...
    async def stop(self) -> None: ...

class IoModule(Protocol):
    async def pulse(self, coil: int, ms: int) -> None: ...
    async def set_coil(self, coil: int, on: bool) -> None: ...
    async def read_input(self, idx: int) -> bool: ...

class FrameSource(Protocol):
    def latest(self) -> tuple[np.ndarray, datetime] | None: ...   # frame terbaru, non-blocking
    async def frames(self, n: int, interval_ms: int) -> list[tuple[np.ndarray, datetime]]: ...
```

### 3.2 Implementasi

| Device | Real                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                    | Sim                                                                               |
| ------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------- |
| RFID   | rfid_uhf.py — `driver: uhf_tcp`: reader UHF lewat TCP, mode TCP Server + Active (protokol vendor "900MHz Reader Control Protocol" v1.1, seperti dikirim firmware V1.32); edge hanya mendengar, sambung ulang tiap 2 s. Antena di kabel mulai dari 0 (jadi antena 1), RSSI byte bertanda = dBm (OQ #21). Chainway UR4 belum ada (SDK belum tersedia)                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                     | rfid_sim.py — baca dari skenario / dipicu via endpoint dev `POST /api/sim/{lane}` |
| IO     | io_modbus.py — klien Modbus TCP asyncio sendiri (tanpa pymodbus: cuma FC05 tulis coil + FC02 baca discrete input); coil = relay palang, discrete input = loop, nomor dari 0. Timeout per panggilan, reconnect dengan backoff 1→10 s. Poll input tiap 100 ms, publish hanya saat berubah (debounce 200 ms). io_usb.py — `driver: usb_hid`: papan relay USB HID 16c0:05df lewat Linux hidraw, coil = nomor channel dari 1; tanpa input, jadi lajurnya tanpa loop (datang/lewat dari tablet). io_esp32.py — `driver: esp32_http`: papan relay ESP32 di WiFi gate, `POST http://host:port/cmd` dengan form `c=pulse <relay> <ms>` (ESP32 sendiri yang mematikan relay), jawaban 4 karakter relay 1-4; relay 1..4, pulse 50..10000 ms; kunci dari env var `key_env` dikirim di header `X-Key` (tanpa kunci: log warning saat start); status ditanya tiap 5 s untuk /api/health; tanpa input seperti usb_hid. | io_sim.py                                                                         |
| Kamera | rtsp.py — thread grabber OpenCV (FFMPEG), simpan frame terbaru, auto-reconnect backoff 1→30 s; `driver: webcam` = kamera laptop/USB (`url` = index device, mis. `"0"`) untuk dev/demo, dibuka hanya selama ada yang membaca frame dan ditutup 5 s setelah baca terakhir; `driver: tablet` (bawaan kamera wajah sejak 2026-12-14) = kamera tablet, frame dikirim halaman web (§3.5). Risiko: kamera tablet hanya RGB tanpa IR, jadi anti-spoofing hanya MiniFASNet; Kajian menyarankan RGB+IR untuk produksi                                                                                                                                                                                                                                                                                                                                                                                             | file_source.py — baca gambar/video dari folder                                    |

Di atas driver, sama untuk real dan sim: `edge/spbe_edge/devices/rfid.py` menerapkan §3.3 lalu publish `rfid`; `edge/spbe_edge/devices/io.py` mem-poll loop tiap 100 ms (debounce 200 ms), menjalankan barrier/cmd dan menerapkan §3.4.

### 3.3 Aturan RFID

- Reader dan antenanya diatur di halaman web **Perangkat**, tab Reader RFID (/developer/perangkat?tab=rfid; Developer; tabel `rfid_readers`,
  `rfid_antennas`, migrasi 0010, ADR 0003), bukan di config. Edge
  (`edge/spbe_edge/devices/rfid_readers.py`) membaca tabel itu tiap 5 s: reader baru atau yang alamatnya
  berubah disambung (ulang), ganti antena ke lajur berlaku tanpa memutus reader. Config lama yang masih
  berisi `rfid` atau `rfid_readers` tetap dimuat: bagian itu diabaikan dengan peringatan di log.
- Reader wajib punya minimal 1 antena (form dan server, 2026-12-16); reader baru terisi Antena 1 di lajur
  pertama. Reader tanpa antena berlajur membaca tag tapi tidak pernah memicu gate.
- Map `(reader, antenna)` → lane dari tabel itu. Antena tanpa lajur = meja pendaftaran: bacaannya hanya
  tampil di Perangkat (tab Reader RFID) dan Kendaraan (tab Tag RFID, dialog Pasang tag) (30 s terakhir, `GET /rfid/readers`), tidak pernah ke lajur.
- Buang read dengan `rssi < min_rssi`.
- Dedup EPC yang sama di lane yang sama dalam 2 s: tag yang tetap terbaca diteruskan lagi tiap 2 s (OQ #17).
- Kalau 1 EPC terbaca di 2 lane dalam 500 ms → assign ke lane dengan RSSI tertinggi (RSSI sama: read pertama). Karena itu read diteruskan 500 ms setelah terbaca.
- Tag kendaraan yang sudah di dalam (punya kunjungan terbuka) tidak memulai lintasan di lajur IN, dan tag kendaraan
  di luar tidak memulai lintasan di lajur OUT: antena IN dan OUT berdekatan (Abel 2026-12-16). Lajur yang sudah
  memulai lintasan (loop) tetap memakai tag itu, lalu HOLD seperti biasa (`NO_OPEN_VISIT`, dst).

### 3.4 Safety palang

- `close` ditolak driver IO jika loop `occupied` (log warning, publish alert `BARRIER_CLOSE_BLOCKED`); juga selama loop belum stabil clear (debounce) atau tidak terbaca. Lajur di `usb_hid` atau `esp32_http` tidak punya loop (tanpa poll, `watch_loop` mati): datang/lewat dari tablet, dan `close` jalan tanpa membaca loop (lewat dari tablet = loop-nya).
- Orchestrator kirim `close` (reason `LEFT`) saat kendaraan yang dibukakan palang (state PASSING) lewat; lewat sebelum palang dibuka tidak menurunkan apa pun, karena IN dan OUT bisa berbagi palang.
- Lajur dengan `io.close_coils`: `close` mem-pulse relay turun pilihan (`which`) selama `barrier_pulse_ms`. Tanpa `close_coils`: barrier menutup sendiri (auto-close) setelah loop clear, dan `close` hanya `set_coil` off.
- barrier/state = perintah terakhir yang berhasil (`fault` bila modul IO gagal); setelah `open` jadi `closed` begitu loop clear (auto-close, OQ #4).

### 3.5 Kamera tablet (driver tablet)

Kamera wajah lajur bisa kamera tablet itu sendiri (`face_camera: { url: <nama>, driver: tablet }`, keputusan
owner 2026-12-01, ADR 0002; kamera IR gate menyusul terpisah). Halaman web di tablet membuka kameranya
(depan atau belakang, bisa diganti), menampilkan videonya sendiri, dan mengirim frame ke edge
(`edge/spbe_edge/devices/pushed_source.py`):

- `POST /cameras/{lane}/frame?device=<id>` body gambar JPEG/PNG (maks 2 MB, 413 `FRAME_TOO_BIG`; tak terbaca
  422 `BAD_FRAME`), sekitar 6 frame/detik, frame berikutnya setelah jawaban. `device` = id acak halaman itu
  (8–64 karakter `A-Z a-z 0-9 -`).
- Satu perangkat per lajur: selama satu perangkat mengirim (frame terakhir < 2 s), perangkat lain 409
  `CAMERA_IN_USE`. Lebih dari 2 s tanpa frame: kamera mati (`on` false, enroll/verify 409 `CAMERA_OFF`).
- Jawaban: wajah di frame itu (`{box, ratio, ok, reason}` seperti `GET /cameras/{lane}/face`), untuk kotak di
  tablet. `seen=false` (lingkaran daftar terpandu, yang menganalisis frame sendiri): hanya disimpan, 204.
- Frame dikirim tidak dicerminkan; tablet hanya mencerminkan tampilan kamera depan (seperti kamera depan
  ponsel), jadi arah toleh (§6.4) tetap dihitung dari gambar asli.
- Browser hanya membuka kamera di HTTPS atau localhost; header `Permissions-Policy` mengizinkan `camera=(self)`.

### 3.6 Pencari perangkat (MAC)

Perangkat jaringan yang IP-nya berubah (reset pabrik, diubah ke DHCP, dipindah) ditemukan lagi lewat
alamat MAC-nya (`edge/spbe_edge/devices/finder.py`), untuk reader RFID `uhf_tcp`, kamera ANPR (RTSP) dan
modul IO `modbus_tcp`; driver sim, kamera file/tablet/webcam tidak.

- **Belajar**: tiap 5 s, perangkat yang menjawab (reader tersambung, stream ANPR memberi frame < 5 s,
  permintaan Modbus terakhir dijawab) dicatat MAC-nya dari tabel tetangga kernel (/proc/net/arp).
- **Mencari**: perangkat yang MAC-nya sudah dikenal dan tidak menjawab ≥ 30 s memicu sapuan: satu datagram
  UDP kecil ke port 9 setiap alamat di jaringan PC sendiri (antarmuka Ethernet/Wi-Fi dari `ip -j addr`,
  tanpa lo, VPN dan hotspot tablet 10.42.0.0/24; prefix /22 atau lebih sempit disapu utuh, lebih lebar hanya /24
  di sekitar alamat PC; alat tidak pernah diikuti ke alamat hotspot, karena siapa pun yang tahu sandi Wi-Fi ada di sana),
  64 per 0,1 s, lalu tunggu 1,5 s dan baca /proc/net/arp. Tanpa hak root. Maksimal satu sapuan per 60 s
  untuk semua perangkat; selama semua perangkat menjawab tidak ada sapuan.
- **Pindah**: hanya ke IP lain yang MAC-nya sama persis dengan yang dipelajari; tiap pindah dicatat WARNING
  (kunci, IP lama, IP baru, MAC). Reader RFID dan kamera ANPR: `host` barisnya diganti (`updated_by` kosong,
  hanya bila baris masih berisi IP lama), jadi reload berikutnya menyambung ulang dan halaman Perangkat
  menampilkan IP baru. Modul IO: config.yaml milik root dan read-only, jadi IP baru disimpan sebagai
  pengganti di file state dan dipakai saat start selama `host` di config masih sama dan MAC-nya masih sama;
  modul yang sedang jalan langsung pindah di memori.
- State (MAC per perangkat dan pengganti IO) di device-finder.json di folder induk `SPBE_EVIDENCE__DIR`
  (installer: /var/lib/spbe-gate/data), ditulis atomik; tanpa folder bukti, hanya di memori.
- Batas: MAC bisa dipalsukan, jadi ini kemudahan, bukan kontrol keamanan; perangkat di subnet lain (lewat
  router) tidak ditemukan; di luar Linux (Mac dev) tidak menemukan apa-apa.

---

## 4. Orchestrator (`edge/spbe_edge/orchestrator/`)

Satu instance `LaneController` per lane. Murni async, semua waktu lewat `Clock` yang bisa di-mock.

### 4.1 State — lane IN

```
IDLE
  on loop=occupied OR rfid → IDENTIFYING (start timer identify_s)

IDENTIFYING  kumpulkan RFID (EPC, RSSI terbaik) + voting plat ANPR
  resolve (saat timer habis, ATAU segera jika RFID & plat sudah cocok):
    rfid→V  & plate→V          → DOC_CHECK
    rfid→V  & plate kosong     → DOC_CHECK  + flag ANPR_MISS
    rfid kosong & plate→V      → HOLD(RFID_MISSING)
    rfid→V1 & plate→V2 (beda)  → HOLD(PLATE_RFID_MISMATCH)
    tidak dikenal              → HOLD(VEHICLE_UNKNOWN)
    loop clear sebelum resolve → IDLE (kendaraan mundur)

DOC_CHECK  flow = RECEIVING jika vehicle.type=SKID_TANK, DISPATCH jika AGENT_TRUCK
  KIR lewat tanggal → HOLD(KIR_EXPIRED), hanya bila kir_check hidup (bisa diizinkan)
  Lajur menunggu POST tablet /lanes/{lane}/document {type: SPA|LO, number} (nomor yang diketik gate keeper;
  spasi berulang dilipat, huruf besar/kecil sama: `number_key`, migrasi 0013). Dicari lewat `repo.document_by_number`:
  baris hidup tanpa konflik menang, lalu yang CANCELLED, lalu baris konflik. Urutan cek, yang pertama gagal jadi HOLD
  (bisa diizinkan dengan alasan, kode `DOC_*` bukan SOFT: tetap HOLD di mode warn):
    1 DOC_NOT_FOUND   tidak ada baris hidup dengan nomor itu
    2 DOC_CONFLICT    hanya ada baris konflik (cloud dan gate sama-sama membuat nomor itu)
    3 DOC_CANCELLED
    4 DOC_USED        IN_USE atau CONSUMED (1 LO = 1 truk = 1 trip)
    5 DOC_NOT_YET     now < valid_from
    6 DOC_EXPIRED     now > valid_to
    7 DOC_WRONG_TYPE  SPA untuk skid tank, LO untuk truk agen
    8 DOC_WRONG_VEHICLE  SPA: vehicle_id beda
    9 DOC_WRONG_COMPANY  LO: company_id beda dengan perusahaan kendaraan
  lolos → dokumen diikat ke attempt → FACE_CHECK (atau CHECKLIST jika face_required=false);
  status OPEN → IN_USE tetap saat palang dibuka (OPENING). Baris dikunci FOR UPDATE dan dinilai ulang dengan urutan
  yang sama; kalau bermasalah (lajur lain lebih dulu: DOC_USED; dibatalkan cloud: DOC_CANCELLED; habis selama
  checklist: DOC_EXPIRED; dst.) dokumen dilepas dan lajur HOLD(kode itu) dengan resume OPENING (izinkan → buka tanpa dokumen).
  Urutan cari: baris hidup tanpa konflik, lalu baris konflik hidup (supaya Bentrok terlihat), lalu yang CANCELLED.
  Tidak ada timeout di DOC_CHECK: gate keeper hadir, kendaraan yang mundur lewat loop clear (ABANDONED).
  CONSUMED saat keluar. `DOC_MULTIPLE` dan `/select-document` dihapus (nomor itu unik).
  Route jalan saat lajur DOC_CHECK atau HOLD berkode `DOC_*` (ketik ulang: hold dibersihkan, cek jalan lagi, lolos →
  lanjut ke resume hold itu); selain itu 409 NOT_AT_DOC_CHECK. type selain SPA/LO atau nomor kosong / >50 karakter → 400.
  Header `x-staff-id` wajib; siapa yang mengetik dicatat di payload `typed` (type, number, staff_id, user_code,
  document_id) pada langkah STATE_CHANGE yang ditimbulkannya.

FACE_CHECK  publish face/request dengan kandidat:
             RECEIVING → crew aktif yang ter-assign ke vehicle / transportir-nya (role AMT)
             DISPATCH  → crew aktif milik agent (role DRIVER)
  match & live          → CHECKLIST
  live_score < th       → HOLD(LIVENESS_FAIL)
  no match              → HOLD(FACE_MISMATCH)
  timeout tanpa wajah   → HOLD(FACE_TIMEOUT)
  kandidat kosong       → HOLD(NO_ENROLLED_CREW)

CHECKLIST  tunggu POST tablet /checklist (timeout checklist_s → HOLD(CHECKLIST_TIMEOUT))
  apd_ok=false atau (RECEIVING & seal_ok=false) → REJECTED(CHECKLIST_FAIL)
  lolos tapi attempt punya flag cek gagal (selain OVERRIDE) dan notes kosong
                                                → tolak 422 NOTES_REQUIRED, state tetap (Abel 2026-12-14)
  RECEIVING wajib foto segel (belum dibangun; hanya bila `cargo_check` hidup)
  ok → OPENING

OPENING   buat Visit(state=IN_SITE), publish barrier open → PASSING
PASSING   tunggu loop clear (timeout passing_s → alert BARRIER_STUCK, tetap tunggu) → IDLE

HOLD(code)  publish alert, tablet tampil tombol IZINKAN / TOLAK
  override {action: allow, reason (min 10 char), photo wajib} → lanjut ke state berikutnya, flag OVERRIDE
  override {action: reject, reason}                          → REJECTED
  loop clear                                                 → IDLE (attempt dicatat ABANDONED)

REJECTED  catat attempt, palang tetap tutup, tunggu loop clear → IDLE
```

Halaman yang sama juga memuat **palang per jenis kendaraan** (`barrier_rules`, migrasi 0014; bukan saklar): lajur dengan `io.barrier_coils: [palang 1, palang 2]` membuka dua-duanya, Palang 1 saja atau Palang 2 saja (tersimpan `both`, `left`, `right`) menurut jenis kendaraan yang lolos, bawaan keduanya.

**Saklar `gate_settings`** (migrasi 0006, `tag_check` 0007, Developer > Setelan Gate; tidak ada baris = mati, bawaan sejak
2026-12-07; migrasi 0009 menulis baris `tag_check` hidup, jadi tukar tag diblokir bawaan sejak 2026-12-14, dan
pilihan Developer yang sudah tersimpan tidak ditimpa). Controller membacanya saat kendaraan tiba (transisi dari IDLE) ke `Rules`, jadi perubahan berlaku
untuk kendaraan berikutnya; lajur yang IDLE membacanya ulang tiap 5 detik (`SWITCHES_EVERY`), jadi langkah di tablet
langsung ikut sebelum kendaraan datang:

- `doc_check` mati: DOC_CHECK hanya memeriksa KIR (bila `kir_check` hidup), tanpa nomor dokumen (tidak ada `DOC_*`), visit tanpa dokumen.
- `cargo_check` mati: CHECKLIST hanya `apd_ok`; `seal_ok` / `qty_ok` diabaikan.
- `exit_check` mati (lane OUT): visit ditemukan → langsung OPENING, tanpa `UNLOADING_INCOMPLETE`, `QC_MISSING`,
  `QTY_MISMATCH` dan tanpa Transaction GR/GI; visit ditutup dengan jam keluar.
- `kir_check` mati: KIR lewat tanggal tidak jadi `KIR_EXPIRED`; halaman Kendaraan menyembunyikan kolom dan isian KIR
  (tanggal yang tersimpan tetap ada).
- `tag_check` hidup: `PLATE_RFID_MISMATCH` (tag milik kendaraan lain dari plat) tetap HOLD di mode warn, bisa diizinkan dengan alasan; mati: flag saja di mode warn. `RFID_MISSING` tidak terpengaruh.
- `live_gate` mati: hanya web, halaman Gate (alat asli) dan API-nya ditutup untuk semua role, Developer juga (menu hilang, URL dialihkan, API 403; demo memakai simulasi di Gate); edge tidak membacanya.

Snapshot lajur membawa `doc_check`, `cargo_check`, `exit_check`, `kir_check`, supaya tablet menyembunyikan langkah yang mati.
Web membaca saklar dari data petugas yang masuk (`apps/web/src/lib/use-switches.ts`): Logbook tanpa kolom Dokumen (`doc_check` mati) dan GR/GI
(`exit_check` mati), Perusahaan tanpa kolom Dokumen (`doc_check` mati).

**Mode `enforcement: warn`**: HOLD karena `ANPR_MISS`, `RFID_MISSING`, `PLATE_RFID_MISMATCH`, `FACE_*`,
`LIVENESS_FAIL`, `NO_ENROLLED_CREW` TIDAK berhenti — dicatat sebagai flag dan lanjut. Yang tetap HOLD
di mode warn: `VEHICLE_UNKNOWN` (tanpa RFID & plat dikenal), semua `DOC_*` (bila `doc_check` hidup), `PLATE_RFID_MISMATCH` (bila `tag_check` hidup). Checklist tetap wajib.

### 4.2 State — lane OUT

```
IDLE → IDENTIFYING (sama seperti IN)
  → cari Visit IN_SITE untuk vehicle; tidak ada → HOLD(NO_OPEN_VISIT)
EXIT_CHECK
  RECEIVING: parameter bongkar start & end sudah diisi → else HOLD(UNLOADING_INCOMPLETE)
  DISPATCH : QC sampling tercatat → else HOLD(QC_MISSING)
             tablet input jumlah tabung → beda dari LO.qty → HOLD(QTY_MISMATCH)
             (LO.qty 0 = tanpa jumlah: tidak dibandingkan, variance null)
OPENING → PASSING → tutup Visit (state=COMPLETED), buat Transaction GR/GI, dokumen status=CONSUMED → IDLE
```

### 4.3 Persistensi

Setiap transisi → insert `gate_events` (`type=STATE_CHANGE`, from, to, reason, flags); baris outbox ditulis trigger DB.
Satu event (bus atau tablet) = satu transaksi DB: barisnya, gate_events-nya dan outbox-nya (dari trigger) bersama; bus
baru menerima hasilnya (snapshot, alert, face/request, barrier/cmd) setelah commit. Outbox: lihat §8 (hanya lima
tabel kontrak sejak migrasi 0004, kind = nama tabel, payload = `data` kontrak).
Setiap attempt (dari IDENTIFYING sampai IDLE) punya `attempt_id`; Visit hanya dibuat saat OPENING di lane IN.

### 4.4 Snapshot state (bus `state` + WS tablet)

```json
{
  "lane": "IN-1",
  "state": "FACE_CHECK",
  "since": "2026-11-03T02:10:04Z",
  "attempt_id": "…",
  "flow": "RECEIVING",
  "vehicle": { "id": "…", "plate": "B 9123 KXA", "type": "SKID_TANK" },
  "reads": { "rfid": { "epc": "…", "rssi": -48 }, "anpr": { "plate": "B 9123 KXA", "conf": 0.93 } },
  "document": { "type": "SPA", "number": "SPA-2026-000123", "qty": 15000, "uom": "KG" },
  "face": { "crew": null, "score": null },
  "hold": null,
  "flags": ["ANPR_MISS"]
}
```

---

## 5. ANPR (`edge/spbe_edge/vision/anpr/`)

```python
class PlateDetector(Protocol):
    def detect(self, img: np.ndarray) -> list[PlateBox]: ...         # bbox + conf
class PlateOcr(Protocol):
    def read(self, crop: np.ndarray) -> tuple[str, float]: ...        # raw text, conf
```

- `mode: local`: detector ONNX (YOLOX, Apache-2.0) + OCR PaddleOCR recognition model.
- Kamera plat tiap lajur diatur di halaman web **Perangkat**, tab Kamera ANPR (/developer/perangkat?tab=anpr; Developer; tabel `anpr_cameras`, migrasi
  0011, ADR 0004): CCTV Hikvision lewat RTSP (`rtsp://user:pass@host:port/Streaming/Channels/{101|102}`),
  satu kamera per lajur. Edge (`edge/spbe_edge/devices/anpr_cameras.py`) membaca tabel itu tiap 5 s dan
  menutup stream yang alamatnya berubah; lajur tanpa kamera di tabel tetap memakai `anpr_camera` di config.
  Password disegel oleh edge (AES-256-GCM, kunci turunan HKDF dari `FACE_TEMPLATE_KEY`, id baris sebagai
  AAD; `edge/spbe_edge/devices/secrets.py`): server web hanya meneruskannya, tidak pernah memegang kunci, menyimpan, atau membaca password.
- `mode: camera_http`: terima event dari kamera ANPR on-camera (endpoint `POST /api/anpr/hook/{lane}`).
- Pipeline: ambil `vote_frames` frame (interval 150 ms) saat lane IDENTIFYING → detect → crop → OCR →
  normalisasi → voting (string paling sering, tie → conf tertinggi).
- **Normalisasi plat Indonesia** (plate_rules.py):
  - uppercase, buang non-alfanumerik, format `^([A-Z]{1,2})(\d{1,4})([A-Z]{0,3})$`
  - kode wilayah harus kode resmi Korlantas (`REGION_CODES`: B, D, L, BK, DK, KT, PY, …); nomor 1–9999
    tanpa 0 di depan — bacaan seperti `"I 35"` atau `"B 0123"` bukan plat
  - kode wilayah yang terbaca hanya sebagai angka (`8` untuk B) dipakai hanya bila OCR memisahkannya
    (`"8 9123 KXA"`); `"8635UH"` berarti huruf wilayah terlewat (plat `N 8635 UH`), bukan `B 635 UH`
  - detektor teks (pengganti sementara detektor plat) melebarkan kotak baris 1× tinggi baris ke kiri
    dan kanan: huruf wilayah di tepi plat sering tidak dapat kotak sendiri
  - koreksi berbasis posisi: di bagian angka `O→0 I→1 L→1 B→8 S→5 Z→2 G→6`; di bagian huruf kebalikannya
  - output tampil `"B 9123 KXA"`, key pencocokan tanpa spasi `"B9123KXA"`
  - unit test min. 30 kasus
- Model plat belum ada: buat `tools/anpr/collect.py` (simpan crop untuk labeling) dan
  `tools/anpr/TRAINING.md` (cara train YOLOX + fine-tune PaddleOCR rec). Sebelum model siap, test pakai
  `FakeDetector`/`FakeOcr`.

---

## 6. Face (`edge/spbe_edge/vision/face/`)

### 6.1 Interface

```python
@dataclass(frozen=True)
class FaceBox:  bbox: tuple[int,int,int,int]; landmarks: np.ndarray; score: float   # 5 titik

class FaceDetector(Protocol):  def detect(self, img) -> list[FaceBox]: ...
class FaceEmbedder(Protocol):
    name: str; dim: int
    def embed(self, img, face: FaceBox) -> np.ndarray: ...           # L2-normalized float32
class LivenessChecker(Protocol): def score(self, img, face: FaceBox) -> float: ...   # 0..1, 1 = live
```

Implementasi:

- yunet.py → cv2.FaceDetectorYN (face_detection_yunet_2023mar.onnx)
- sface.py → cv2.FaceRecognizerSF (face_recognition_sface_2021dec.onnx), `alignCrop` + `feature`
- minifasnet.py → onnxruntime; model dari Silent-Face-Anti-Spoofing dikonversi ke ONNX via
  `tools/face/export_minifasnet.py` (fusi 2 model: MiniFASNetV2 scale 2.7 + MiniFASNetV1SE scale 4.0)
- arcface_onnx.py → hanya diaktifkan jika file model + lisensi tersedia (untuk benchmark)

### 6.2 Quality gate (quality.py)

Tolak frame jika: lebar wajah < `min_face_px`; yaw estimasi dari landmark > `max_yaw_deg`;
variance Laplacian crop < `min_blur_laplacian`; brightness rata-rata < 40 atau > 220.
Crop untuk blur diskalakan ke 112×112 (ukuran input SFace) — lihat OPEN_QUESTIONS #11.

### 6.3 Verifier (verifier.py)

```python
@dataclass
class VerifyResult:
    crew_id: str | None; score: float; live_score: float
    frames_used: int; reason: Literal["MATCH","NO_MATCH","NOT_LIVE","NO_FACE","TIMEOUT"]

async def verify(source: FrameSource, candidates: dict[str, list[np.ndarray]],
                 cfg: FaceConfig, deadline: float) -> VerifyResult
```

- Ambil frame berulang sampai deadline; per frame lolos quality gate: wajah terbesar → liveness → embed →
  skor cosine max per kandidat.
- Keputusan saat `window_frames` frame valid terkumpul (sliding):
  `MATCH` jika kandidat sama menang ≥ `min_votes` dengan skor ≥ threshold DAN median live ≥ `live_threshold`.
- Simpan satu foto bukti wajah (JPEG terkompres, lebar 640, kualitas 70, tanpa blur karena ini bukti akses), sekali per attempt (§4 route photo).

### 6.4 Enrollment (enroll.py, guide.py)

- Input 3–5 foto: upload (pusat), atau kamera gate lewat tablet, terpandu seperti Face ID ponsel
  (`edge/spbe_edge/vision/face/guide.py`):
  1. 5 foto wajah lurus, tiap foto lolos quality gate + liveness.
  2. Lalu toleh kiri dan kanan, urutan acak: dihitung dari yaw wajah lurus awak sendiri (≥ 20°), kembali
     lurus (< 10°) sebelum toleh berikutnya, oleh wajah yang sama (skor ≥ `match_threshold` ke foto lurus).
     Salah arah langsung gagal (422 `WRONG_TURN`); waktu habis (30 s untuk semua langkah): 422 `NO_TURN`,
     `NO_FACE`, `TOO_SMALL` atau `NOT_SAME_FACE`. Foto datar yang diputar di depan kamera hampir tidak
     menggeser yaw (2–8,5° untuk putaran 15–45°, uji Pointing'04), jadi tidak pernah lolos. Liveness tidak
     dicek di frame toleh: MiniFASNet lemah di pose samping.
  3. Template hanya dari foto lurus. Template samping menaikkan FAR (Pointing'04: 0,32% → 1,1–1,5% pada
     `match_threshold` yang sama) tanpa menambah akurasi di gate, yang membuang frame di atas `max_yaw_deg`.
  - Tablet membaca progres dari `GET /face/cameras/{lane}/capture` (`{turns, needed, photos, step, hint}`,
    null bila tidak ada) dan menampilkan preview polos (`face.mjpg?plain=true`, dicerminkan di tablet).
    Satu capture per lajur (409 `CAPTURE_BUSY`).
  - `liveness: none` (dev saja) juga melewati langkah toleh.
- Setiap foto harus lolos quality gate + liveness; simpan embedding terenkripsi per foto
  (`face_templates`, kolom `model_name` = `sface-2021dec`).
- Template dengan `model_name` berbeda dari embedder aktif diabaikan (perlu re-enroll saat ganti model).

### 6.5 Benchmark (`tools/benchmark/face_bench.py`)

Input folder `dataset/{crew_id}/*.jpg` (+ dataset/_impostor/). Output: FAR/FRR pada beberapa threshold,
kurva ROC (PNG), per embedder (`sface`, `arcface_onnx` jika ada). Dipakai untuk tuning `match_threshold`.

---

## 7. Edge API (prefix /api)

Dua layanan menjawab di bawah /api pada PC edge (ADR 0001): baris bertanda **web** dilayani web app (`apps/web/src/server`, Next.js, SQL langsung ke Postgres edge); sisanya dilayani service proses (`edge/spbe_edge/api/`, FastAPI), dan web app meneruskannya ke sana.

Auth (web app, `apps/web/src/proxy.ts`): masuk dengan kode petugas + PIN (argon2) → cookie sesi bertanda tangan HMAC (8 jam, httpOnly, SameSite=Strict). Proxy memeriksa sesi dan peran setiap request; untuk /api juga ke DB, jadi petugas yang dinonaktifkan langsung tertolak (401 `NOT_SIGNED_IN`, 403 `NOT_ALLOWED`). Role dan haknya dari tabel `roles` + `role_permissions` (`apps/web/src/server/permissions.ts`, cache di memori yang dihapus `clearGrantsCache()`): tiap fitur di `apps/web/src/lib/features.ts` punya halaman, pola API baca dan tulis (plus `refresh`: POST yang cukup dengan `VIEW` karena hanya menarik data, mis. `POST /api/documents/pull`; `covers()` di `apps/web/src/server/access.ts`); `VIEW` = halaman + baca, `EDIT` = juga tulis; API yang tidak dimiliki fitur mana pun hanya untuk `DEVELOPER` (semua fitur, di kode); fitur Developer (Hak Akses, Peran, Reader RFID, Kamera ANPR, Palang, Setelan Gate, Aktivasi PC) hanya Developer. Beberapa fitur berbagi satu halaman bertab (2026-12-16; kode fitur tetap, jadi `role_permissions` tidak berubah): halaman terbuka bila role memegang salah satu fiturnya, tiap tab tampil hanya untuk fitur yang dipegang, `?tab=` di alamat. Face ID `/` (tab Uji `uji-wajah`, tab Daftar `daftar-wajah`), Kendaraan /kendaraan (tab Kendaraan `kendaraan`, tab Tag RFID `tag-rfid`; fitur `kendaraan` juga membaca /rfid/readers dan /rfid-readers untuk dialog Pasang tag), Peran & Akses /developer/peran-akses (tab Peran, Hak Akses, Halaman), Perangkat /developer/perangkat (tab Reader RFID, Kamera ANPR, Palang `palang`). Alamat lama dialihkan di `apps/web/next.config.ts` (sebelum proxy): /daftar → /?tab=daftar, /tag-rfid → /kendaraan?tab=tag, /developer/peran → /developer/peran-akses?tab=peran, /developer/hak-akses → `?tab=hak-akses`, /developer/reader-rfid → /developer/perangkat?tab=rfid, /developer/kamera-anpr → `?tab=anpr`. Halaman nonaktif (migrasi 0012, tabel `disabled_features`, Developer > Peran & Akses > Halaman, satu baris per fitur, `apps/web/src/server/page-settings.ts`): fitur yang dimatikan dianggap tidak dipegang semua role kecuali `DEVELOPER`, jadi halamannya ditolak juga lewat URL (dialihkan ke halaman pertama yang boleh, yang melewati halaman nonaktif) dan API yang hanya dicakup fitur itu dijawab 403 `NOT_ALLOWED`; API yang juga dicakup fitur lain yang masih aktif (mis. /api/companies, /api/vehicles, lajur) tetap jalan. Dokumen, Proses dan Gate (alat asli) ikut nonaktif selama saklar `doc_check` / `exit_check` / `live_gate` mati (`SWITCHED`, tanpa baris sendiri), dengan aturan yang sama, dan untuk `DEVELOPER` juga (sejak 2026-12-16: menu hilang, URL dialihkan, API yang hanya dicakup fitur itu 403). Fitur Developer tidak bisa dimatikan. Developer tetap melihat halaman yang dimatikan di tab Halaman di menu dengan tanda "Nonaktif"; daftarnya ikut cache `clearGrantsCache()` (dihapus setiap simpan Halaman dan Setelan Gate). Fitur `setelan-gate` juga mencakup /api/barrier-rules (palang per jenis kendaraan). Terbuka untuk petugas yang masuk, apa pun haknya: halaman / dan /akun; API /api/auth/(me|logout|pin) dan /api/health. Tanpa sesi hanya terbuka: /login, /api/auth/login, /icon.svg, /manifest.webmanifest dan awalan /icons/ (manifest PWA dan ikonnya, agar Chrome bisa memasang aplikasi sebelum masuk; `apps/web/src/server/access.ts`). Halaman yang tidak boleh dibuka dialihkan ke halaman pertama yang boleh dibuka role itu. Aplikasi dibuka dan masuk mendarat di /mulai (2026-12-16; `start_url` manifest, bawaan /login): proxy mengalihkannya ke gate pertama yang boleh dibuka, /gate-langsung lalu /gate (Gate demo selama `live_gate` mati), selain itu / (`startPage`, `apps/web/src/server/access.ts`); / dan /mulai tanpa sesi ke /login tanpa `next`, jadi masuk tidak kembali ke Face ID. Isi awal: `GATE_KEEPER` (gate, gate langsung, proses, uji wajah, plat; logbook lihat), `SITE_SUPERVISOR` (semua selain menu Developer). Proxy meneruskan id petugas ke layanan proses di header `x-staff-id`; header itu dari klien dibuang. Supervisor pertama (SPV-001) dari `SUPERVISOR_PIN` selama belum ada supervisor.

| Method                            | Path                                                                                                                                                                                                                                                                                                                                                                                    | Fungsi                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                              |
| --------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| GET/POST **web**                  | /auth/login `{code, pin}`, /auth/logout, /auth/me, /auth/pin `{current, pin}`                                                                                                                                                                                                                                                                                                           | masuk: petugas + cookie sesi; 401 `WRONG_PIN`, 429 `TOO_MANY_TRIES` (5 PIN salah per kode atau 20 per IP dalam 1 menit; PIN benar tidak dihitung; IP = alamat terakhir `X-Forwarded-For`, tanpa header batas IP mati); keluar: cookie dihapus; me: petugas yang masuk dengan `roleName` (nama role) dan `grants` (kode fitur → `VIEW`/`EDIT`, untuk menu), `site` (`{code, name}` site edge ini untuk header, `null` sebelum aktivasi); pin (PUT): PIN sendiri, 422 `CURRENT_PIN_WRONG` bila PIN lama salah, 5 percobaan per 1 menit                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                |
| GET/POST/PUT/DELETE **web**       | /staff `{name, role, pin}`, `/staff/{id}/pin` `{pin}`, `/staff/{id}`                                                                                                                                                                                                                                                                                                                    | fitur `petugas`: petugas aktif (dengan `roleName`), tambah (kode otomatis dari awalan role: GK-NNN / SPV-NNN / ..., PIN di-hash argon2), ganti PIN, nonaktifkan (soft delete, langsung berlaku; akun sendiri = 409 `STAFF_IS_YOU`)                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                  |
| GET/POST/PUT/PATCH/DELETE **web** | /roles `{name, codePrefix, copyFrom?}`, `/roles/{code}` `{name}`, /permissions `{changes: [{role, feature, level}]}`, `/staff/{id}/role` `{role}`                                                                                                                                                                                                                                       | fitur `peran` dan `hak-akses` (hanya Developer; `GET /roles` juga fitur `petugas`, untuk pilihan role): daftar role dengan jumlah akun, tambah, ubah nama, hapus (409 `ROLE_IN_USE` dengan `count`, `ROLE_BUILT_IN`); matriks izin (GET) dan simpan semua perubahan sekaligus (PUT, balas matriks baru; `ROLE_LOCKED`, `FEATURE_LOCKED`); ganti role akun (hanya Developer, 409 `LAST_DEVELOPER`)                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                   |
| GET                               | /lanes                                                                                                                                                                                                                                                                                                                                                                                  | snapshot semua lane                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                 |
| WS                                | /ws                                                                                                                                                                                                                                                                                                                                                                                     | push snapshot + alert realtime                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                      |
| POST                              | `/lanes/{lane}/checklist`                                                                                                                                                                                                                                                                                                                                                               | `{attempt_id, apd_ok, seal_ok?, photos[]}` (multipart)                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                              |
| POST                              | `/lanes/{lane}/override`                                                                                                                                                                                                                                                                                                                                                                | `{attempt_id, action: allow\|reject, reason, photo}`                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                |
| POST                              | `/lanes/{lane}/manual-plate`                                                                                                                                                                                                                                                                                                                                                            | input plat manual saat ANPR gagal                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                   |
| GET                               | `/lanes/{lane}/plate.mjpg`                                                                                                                                                                                                                                                                                                                                                              | kamera plat lajur (dari halaman Kamera ANPR, kalau tidak ada: config), MJPEG 5 fps tanpa analisis, untuk preview kecil di halaman Gate; 404 `UNKNOWN_LANE`                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                          |
| GET                               | `/lanes/{lane}/photo/{attempt}/{plate,face}.jpg`                                                                                                                                                                                                                                                                                                                                        | foto bukti lintasan: JPEG terkompres (lebar 640, kualitas 70) yang edge simpan sekali per attempt saat plat terbaca (kamera plat) dan saat wajah cocok (kamera wajah), di `SPBE_EVIDENCE__DIR` (installer: data/frames), dihapus setelah 90 hari (`SPBE_EVIDENCE__RETENTION_DAYS`); tanpa folder, tidak disimpan; 404 `NO_PHOTO` / `UNKNOWN_LANE`                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                   |
| POST                              | `/lanes/{lane}/document`                                                                                                                                                                                                                                                                                                                                                                | `{type: SPA\|LO, number}`: nomor yang diketik gate keeper, saat DOC_CHECK atau HOLD `DOC_*` (ketik ulang); header `x-staff-id` wajib (§4.1)                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                         |
| POST                              | `/lanes/{lane}/exit-qty`                                                                                                                                                                                                                                                                                                                                                                | `{attempt_id, qty_cylinders}`                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                       |
| POST **web**                      | `/visits/{id}/unloading`                                                                                                                                                                                                                                                                                                                                                                | `{phase: start\|end, level_pct, pressure_kgcm2, temp_c, source: manual\|atg}`                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                       |
| POST **web**                      | `/visits/{id}/qc`                                                                                                                                                                                                                                                                                                                                                                       | `{samples: [{weight_kg, leak_ok}], agent_rep_name, signature_png}`                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                  |
| GET **web**                       | /visits                                                                                                                                                                                                                                                                                                                                                                                 | filter `state`, `date`, `flow`                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                      |
| POST                              | `/crews/{id}/enroll`                                                                                                                                                                                                                                                                                                                                                                    | kamera lane: terpandu, 5 foto lurus lalu toleh kiri/kanan acak (§6.4) / upload foto                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                 |
| GET/POST/PUT/DELETE               | /crews, `/crews/{id}`, `/crews/{id}/consent`, `/crews/{id}/face`                                                                                                                                                                                                                                                                                                                        | edge-lokal sampai crew datang dari pusat (sync): daftar, tambah, hapus crew (soft delete; template wajah dihapus permanen), izin biometrik (cabut = wajah dihapus), hapus wajah                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                     |
| GET/POST/PUT/DELETE **web**       | /vehicles, `/vehicles/{id}/tag` `{epc}`, `/vehicles/{id}`                                                                                                                                                                                                                                                                                                                               | edge-lokal sampai master data datang dari pusat (sync): daftar kendaraan (plat yang diketik harus pola 1-2 huruf, 1-4 angka, 0-3 huruf, maks. 11 karakter, `apps/web/src/lib/plate.ts`, lalu dinormalisasi ke format plat Indonesia, selain itu 422 `BAD_PLATE`; perusahaan sesuai jenis; `capacity` opsional, aturan sama dengan PATCH), pasang/ganti tag RFID (tag lama jadi `REVOKED`), hapus (soft delete, tag dicabut; plat dan tag bisa didaftarkan lagi)                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                     |
| PATCH/DELETE **web**              | `/vehicles/{id}` `{status, kir_valid_until, capacity}`, `/vehicles/{id}/tag`                                                                                                                                                                                                                                                                                                            | ubah data: status ACTIVE atau BLOCKED (BLOCKED ditahan gate), KIR berlaku sampai (tanggal WIB; lewat = `KIR_EXPIRED` bila `kir_check` hidup), kapasitas (kg skid tank, tabung utuh truk agen; pecahan = 422); DELETE tag = tag aktif hilang (`LOST`, tidak dikenali gate; tanpa tag aktif = 409 `NO_ACTIVE_TAG`)                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                    |
| GET/POST                          | /lanes, `/lanes/{lane}`, `/lanes/{lane}/arrive`, `/rfid {epc}`, `/plate {plate}`, `/checklist {apd_ok, seal_ok?, qty_ok?, notes?}` (notes wajib bila palang dibuka dengan cek gagal, 422 `NOTES_REQUIRED`), `/override {action, reason}`, /retry-face, /leave, /reset (Reset di halaman Gate: lintasan yang terpicu tidak sengaja selesai seperti loop kosong, alasan RESET di logbook) | lane IN (§4.1) dijalankan edge (`edge/spbe_edge/orchestrator/controller.py`, di atas bus). Sampai driver device ada (M7): tablet melaporkan loop (arrive/leave), tag RFID (reader meja atau diketik) dan plat bila ANPR meleset; palang disimulasikan; timeout jalan di jam edge                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                    |
| POST                              | `/lanes/{lane}/plate-photo` (multipart `photo`)                                                                                                                                                                                                                                                                                                                                         | simulasi kamera ANPR: foto truk dibaca seperti satu frame kamera (`read_frame`), plat masuk ke lajur seperti hasil ANPR; lajur idle = kendaraan datang. Foto tidak disimpan. 422 `NO_PLATE_IN_PHOTO` / `BAD_IMAGE`, 409 `NOT_IDENTIFYING`, 503 `NO_ANPR_MODELS`                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                     |
| GET/POST                          | `/lanes/{lane}/exit-qty {qty?}`, `/lanes/{lane}/recheck`                                                                                                                                                                                                                                                                                                                                | lane OUT (§4.2, `edge/spbe_edge/orchestrator/lane_out.py`): truk agen wajib jumlah tabung isi (beda dari LO → `QTY_MISMATCH`), skid tank boleh kg terukur (kosong = qty SPA, OQ #14); `recheck` mengulang cek visit setelah `UNLOADING_INCOMPLETE`/`QC_MISSING`/`NO_OPEN_VISIT`. Lewat: visit `COMPLETED`, transaksi GR/GI (qty, qty_document, variance), dokumen `CONSUMED`                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                        |
| GET/POST **web**                  | /visits?state=IN_SITE\|COMPLETED\|CANCELLED\|ALL&flow=, `/visits/{id}/unloading`, `/visits/{id}/qc`                                                                                                                                                                                                                                                                                     | halaman Proses: parameter bongkar START lalu END (masing-masing sekali, source MANUAL), QC sampling sekali per visit; tanda tangan PNG (data URL, ≤ 200 kB) disimpan di SPBE_DATA_DIR/signatures/ (OQ #15); keduanya dicatat dengan petugas yang masuk (`user_id`)                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                  |
| GET/POST **web**                  | /pc/status, `/pc/activation {code}` (201)                                                                                                                                                                                                                                                                                                                                               | Aktivasi PC (hanya Developer): route Next memanggil agen-lokasi `GET /v1/agent/status` (juga `spbe` `{code, name}` atau null, SPBE dari jawaban aktivasi cloud; dibaca installer PC SPBE) dan `POST /v1/agent/activation` di loopback (`AGEN_URL`, bearer dari berkas `AGEN_TOKEN_FILE`, dibaca tiap panggilan); jawaban agen divalidasi zod. 502 `AGEN_DOWN` (agen mati, lambat >45 s, token tak terbaca, jawaban di luar kontrak), 422 `ACTIVATION_FAILED {message}` (teks agen), 409 `ACTIVATION_BUSY {message}` (agen 409/429; tanpa teks dari agen: `ACTIVATION_BUSY_RETRY`)                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                   |
| GET **web**                       | /logbook?day=YYYY-MM-DD, `/logbook/{attempt_id}`                                                                                                                                                                                                                                                                                                                                        | pengganti logbook manual: `{visits, attempts}` di hari itu (waktu site), terbaru dulu: tiap visit yang masuk atau keluar hari itu (lane masuk/keluar, `passing` selama attempt terakhirnya belum selesai, `manual` bila ada override ALLOW atau flag OVERRIDE) dan attempt yang tidak membuka/menutup visit (lane, kendaraan, hasil, flag); langkah per attempt dari `gate_events`                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                  |
| GET/POST **web**                  | /documents, `/documents/{id}/cancel`                                                                                                                                                                                                                                                                                                                                                    | edge-lokal sampai dokumen datang dari pusat/ERP (sync): SPA milik satu skid tank (perusahaannya ikut kendaraan, LPG curah dalam kg), LO milik agen untuk semua trucknya (tabung), DO/SPP/BPPK generik (API masih menerimanya, form web hanya menawarkan SPA dan LO sejak 2026-12-16); nomor unik per jenis; batal = `CANCELLED` (hanya dokumen `OPEN` buatan gate, dengan alasan; dokumen cloud: `DOCUMENT_CLOUD_CANCEL`); dicari lewat `repo.document_by_number` dan dinilai dengan urutan `DOC_*` di §4.1                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                         |
| POST **web**                      | `POST /documents/pull`                                                                                                                                                                                                                                                                                                                                                                  | "Tarik sekarang" di halaman Dokumen (fitur `dokumen` VIEW cukup, `refresh` di `apps/web/src/lib/features.ts`): memanggil agen-lokasi `POST /v1/agent/dokumen/tarik` (timeout 20 s; agen menunggu putaran tarik ≤15 s). 200 `{done}` (`false`: putaran masih jalan), 409/429 `PULL_REFUSED {message}` (teks agen: belum aktif, atau ditekan <5 s setelah yang terakhir), 502 `AGEN_DOWN`                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                             |
| POST                              | /face/drafts?lane= `{consent}` → `POST /crews {…, face_token}`                                                                                                                                                                                                                                                                                                                          | daftar crew baru, wajah dulu: izin dicentang sebelum wajah diambil (UU PDP); hanya embedding disimpan sementara di memori (sekali pakai, maks 10 menit), lalu disimpan terenkripsi bersama crew saat form disimpan                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                  |
| GET/PUT **web**                   | /crews/licenses, `/crews/{id}/license` `{license_no, license_valid_until}`; tidak dipakai UI web sejak 2026-12-16 (SIM disembunyikan), edge tetap menegakkan `LICENSE_EXPIRED`                                                                                                                                                                                                          | SIM crew (data crew lainnya tetap di layanan proses, `GET /crews`): nomor dan hari terakhir berlaku (tanggal WIB); lewat tanggalnya = `LICENSE_EXPIRED` di gate; 404 `CREW_NOT_FOUND`                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                               |
| POST                              | `/cameras/{lane}/frame?device=&seen=`                                                                                                                                                                                                                                                                                                                                                   | frame kamera tablet (driver tablet, §3.5): 200 wajah di frame itu, 204 dengan `seen=false`; 409 `CAMERA_IN_USE` / `NOT_TABLET_CAMERA`, 413 `FRAME_TOO_BIG`, 422 `BAD_FRAME`. Web: hak tulis fitur gate, uji-wajah, daftar-wajah                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                     |
| GET/PUT                           | /face/cameras, `/face/cameras/{lane}` `{on}`                                                                                                                                                                                                                                                                                                                                            | kamera wajah per lane `{lane, on, tablet}` (`tablet` true: kamera tablet, §3.5) + saklar on/off dari tablet: off = kamera langsung ditutup dan tetap tertutup (verifikasi/enroll → 409 `CAMERA_OFF`); status di memori, kembali on saat edge restart                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                |
| GET                               | `/face/cameras/{lane}/capture`, `/cameras/{lane}/face.mjpg`, `/cameras/{lane}/face`                                                                                                                                                                                                                                                                                                     | progres daftar wajah terpandu di lajur itu (null bila tidak ada, §6.4); preview kamera wajah tanpa apa pun tergambar di atasnya (`?plain=true`: tidak dianalisis, untuk lingkaran daftar); wajah di preview yang sedang terbuka `{box, ratio, ok, reason}` (box = x, y, w, h sebagai bagian frame; null bila tidak ada preview terbuka > 1 s), tablet menggambar sudut kotak dan petunjuknya sendiri supaya teksnya tajam                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                           |
| POST                              | `/anpr/hook/{lane}`                                                                                                                                                                                                                                                                                                                                                                     | event ANPR on-camera (mode camera_http)                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                             |
| GET/POST **web**                  | /companies `{name, kind}`                                                                                                                                                                                                                                                                                                                                                               | edge-lokal sampai master data datang dari pusat (sync): perusahaan untuk form kendaraan, dokumen dan crew, dengan jumlah kendaraan, crew dan dokumen aktif miliknya; tambah: kode otomatis per jenis (`TRP-001`, `AGT-001`, …; kode yang terhapus tidak dipakai lagi), nama unik tanpa beda huruf besar/kecil (409 `COMPANY_NAME_TAKEN`)                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                            |
| GET/PATCH/DELETE **web**          | `/companies/{id}` `{name}`; GET: kendaraan (plat, jenis, status) dan crew (kode, nama, peran) miliknya untuk modal detail, 404 `COMPANY_NOT_FOUND`                                                                                                                                                                                                                                      | ganti nama (kode dan jenis tetap); hapus = soft delete, hanya bila tidak ada lagi kendaraan, crew, atau dokumen aktif miliknya (409 `COMPANY_IN_USE`)                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                               |
| GET                               | /anpr/plate?text=                                                                                                                                                                                                                                                                                                                                                                       | plat yang diketik dalam bentuk yang dibaca ANPR (`edge/spbe_edge/vision/anpr/plate_rules.py`): `{display, key}`, 422 `BAD_PLATE`; web app memakainya saat mendaftarkan kendaraan dan dokumen                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                        |
| GET                               | /rfid/readers                                                                                                                                                                                                                                                                                                                                                                           | reader RFID yang berjalan (§3.3): `{code, connected, error, reads[{epc, antenna, rssi, count, first, last}]}` (`error`: kode `DISCONNECTED\|UNREACHABLE\|TIMEOUT\|FAILED` dari `edge/spbe_edge/devices/fault.py`, bukan teks exception; teks aslinya hanya di log edge), bacaan 30 s terakhir, untuk Perangkat (Reader RFID) dan Kendaraan (Tag RFID, Pasang tag)                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                   |
| POST                              | `/rfid/readers/{code}/sim {epc, antenna?, rssi?}`                                                                                                                                                                                                                                                                                                                                       | dev/QA: tag di depan reader `driver: sim` (204; 404 `NO_SIM_READER` bila tidak berjalan)                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                            |
| GET/POST                          | /io/barriers, `/io/barriers/{lane}/open`, `/io/barriers/{lane}/close`                                                                                                                                                                                                                                                                                                                   | relay palang tiap lajur dari config (`{lane, module, driver, coils, close_coils, ok, relays}`, `coils` [palang 1] atau [palang 1, palang 2] dari `io.barrier_coils`, `close_coils` relay turun dari `io.close_coils` ([] bila tidak ada), `ok` null untuk IO sim; esp32_http ditanya statusnya saat daftar dibuka, `relays` 4 karakter relay 1-4, null untuk driver lain) dan satu pulse `barrier_pulse_ms` dengan tangan untuk mencobanya (`?which=both\|left\|right`, bawaan both; `right`di lajur satu palang: 409`NO_SUCH_BARRIER`), tanpa cek truk (Developer > Perangkat, tab Palang, satu baris per portal: lajur IN dan OUT dengan relay sama tampil "Gate 1 (masuk & keluar)"; `edge/spbe_edge/api/barrier.py`, log warning dengan `x-staff-id`); 404 `NO_LANE`, 409 `NO_RELAY`(IO sim), 502`RELAY_FAILED` dengan `fault` (kode yang sama dengan GET /rfid/readers; exception dan traceback hanya di log). `close` sama bentuknya, mem-pulse relay turun pilihan (`close_coils`); lajur tanpa `close_coils`: 409 `NO_CLOSE_RELAY`                                                                                                          |
| GET/PUT **web**                   | /barrier-rules `{SKID_TANK, AGENT_TRUCK}`                                                                                                                                                                                                                                                                                                                                               | fitur `setelan-gate` (hanya Developer): nilai `both\|left\|right` per jenis kendaraan, kedua jenis disimpan sekaligus, audit `BARRIER_RULES`, tabel `barrier_rules` (0014)                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                          |
| GET/POST/PUT/DELETE **web**       | /rfid-readers, `/rfid-readers/{id}`                                                                                                                                                                                                                                                                                                                                                     | fitur `reader-rfid` (hanya Developer): reader dan antenanya (`{name, driver, host, port, enabled, antennas[{antenna, lane_id\|null, min_rssi}]}`), kode RFID-NNN, hapus = soft delete, audit `RFID_READER_SAVED` dan `RFID_READER_DELETED`; 422 `UNKNOWN_LANE`; reader tanpa antena: 422 `INVALID_INPUT` (minimal 1 antena). Fitur `tag-rfid`: tab Tag RFID di Kendaraan, tag dari reader didaftarkan ke kendaraan (`PUT /vehicles/{id}/tag`); fitur `kendaraan` membacanya untuk dialog Pasang tag                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                 |
| GET                               | /anpr/cameras                                                                                                                                                                                                                                                                                                                                                                           | kamera Kamera ANPR yang dijalankan edge (§5): `{code, lane, has_password, live}`; membuka stream-nya                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                |
| PUT                               | `/anpr-secrets/{code} {password}`                                                                                                                                                                                                                                                                                                                                                       | password kamera ANPR (1–128 karakter), disegel edge lalu dipakai dalam sekejap (204; 404 `UNKNOWN_CAMERA`). Dipanggil hanya oleh server web (`PUT /anpr-cameras/{id}/password`), sengaja tidak di bawah /anpr/                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                      |
| GET/POST/PUT/DELETE **web**       | /anpr-cameras, `/anpr-cameras/{id}`                                                                                                                                                                                                                                                                                                                                                     | fitur `kamera-anpr` (hanya Developer): `{name, lane_id, host, port, username, channel 101\|102, enabled}`, kode ANPR-NNN, satu per lajur (409 `LANE_HAS_CAMERA`), hapus = soft delete, audit `ANPR_CAMERA_SAVED` dan `ANPR_CAMERA_DELETED`; 422 `UNKNOWN_LANE`. `PUT /anpr-cameras/{id}/password {password}` meneruskan password ke edge tanpa menyimpannya, lalu audit `ANPR_CAMERA_PASSWORD_SET` (tanpa password); 502 `PROCESS_DOWN` bila edge tidak menjawab                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                    |
| GET                               | /health                                                                                                                                                                                                                                                                                                                                                                                 | `{status, db, cameras, io, rfid, anpr, outbox}`: `status` `ok`, atau `degraded` bila DB, modul IO, reader RFID atau kamera plat ada yang mati; `cameras` kamera wajah per lajur; `io` modul IO selain sim per id; `rfid` reader asli yang berjalan per kode (`connected`; reader sim tidak ikut, jadi lampu RFID di web merah "simulasi"); `anpr` kamera Kamera ANPR per kode: hidup bila memberi frame dalam 5 s terakhir, belum dibuka (sebelum baca plat pertama) dianggap hidup. Tidak membuka stream atau koneksi; baris status di shell selalu menampilkan lampu Database, RFID, Kamera plat dan Cloud (merah "simulasi" bila belum ada alat asli, Cloud merah "Belum aktivasi" sebelum aktivasi), Palang & loop bila ada modul selain sim; tidak ada lampu kamera wajah. `outbox` `{pending, oldest_age_s}`: event yang belum diambil agen-lokasi (`sent_at` kosong) dan umur yang tertua (detik, null bila kosong), satu query lewat `ix_outbox_unsent`; null sebelum aktivasi (belum ada baris `sites`). Lampu Cloud: hijau bila kosong atau yang tertua < 5 menit, merah "N data belum terkirim" bila lebih lama; tidak mengubah `status` |
| POST                              | `/sim/{lane}`                                                                                                                                                                                                                                                                                                                                                                           | dev only (aktif jika ada driver `sim`): suntik event `rfid` / `loop` / `anpr` / `face`                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                              |

Semua POST tablet idempotent via header `Idempotency-Key`.

**Outbox API /v1/outbox (app terpisah, bukan bagian /api):** satu proses `spbe-edge` menjalankan dua server uvicorn: API edge
(`--port`, di belakang proxy web) dan serah di `127.0.0.1:{serah.port}` (8471), yang tidak pernah lewat proxy /api;
port yang sama dengan `--port` ditolak saat start. `GET /v1/outbox/events?limit=1..500`, `POST /v1/outbox/acks`
dan `POST /v1/outbox/resends` (§8; nama Inggris sejak 2026-12-01, dulu serah ambil, tandai, ulang), `Authorization: Bearer <64 hex>`, jawaban error hanya 401, 422, 503.

---

## 8. Sync (`edge/spbe_edge/sync/`)

- **Outbox**: tabel `outbox(event_id PK, seq bigserial, kind, payload jsonb, created_at, sent_at, attempts,
last_error)`. Hanya lima tabel kontrak (`visits`, `overrides`, `vehicles`, `companies`, `documents`; migrasi 0004,
  2026-11-17) yang masuk: trigger DB (migrasi 0003) menulis satu baris per INSERT/UPDATE dalam transaksi yang sama,
  `kind` = nama tabel, `payload` = `data` kontrak (SPEC-SYNC-BPT); `visits` membawa nama awaknya sebagai
  `driver_name`. Logbook lokal (`attempts`, `gate_events`, `checklists`) dan sejak 0004 `crews`, `transactions`,
  `unloading_params`, `qc_samplings` tidak masuk outbox. Sejak
  migrasi 0008 trigger `BEFORE DELETE` (per statement) di lima tabel itu menolak hapus keras: data dihapus lunak saja
  (`deleted_at`, lewat UPDATE), jadi tidak ada baris yang hilang tanpa jejak.
- **Uplink**: `agen-lokasi` mengambil baris lewat `GET /v1/outbox/events` (jawab `{"events": [...]}`, belum terkirim, urut `seq`; item
  `{event_id, seq, kind, payload}`, `kind` = nama tabel, agen yang memetakannya ke `jenis` kontrak) dan menandainya
  lewat `POST /v1/outbox/acks {"event_ids": [...]}` (jawab `{"acknowledged": n}`, `sent_at = now()`, idempoten; ditandai per event_id, tidak
  pernah per rentang seq), lalu mengirim ke cloud bpt (`docs/SPEC-SYNC-BPT.md`). `POST /v1/outbox/resends` menjalankan
  `outbox_isi_awal()`: semua baris lima tabel itu masuk outbox lagi (event_id baru) dan jawabannya 201 `{"queued": n}`;
  agen memanggilnya sekali tiap identitas PC berubah (aktivasi ulang, ganti PC, pindah kode SPBE), karena cloud
  tidak pernah melihat yang dikirim identitas lama (gladi 2026-11-20, snag 12). `KINDS` di serah.py = lima nama
  itu; CHECK `ck_outbox_unsent_kind` (0008) menolak baris belum terkirim di luar daftar saat ditulis; bila tetap ada, `events` menjawab 503 `OUTBOX_KIND`. Token dari file 0600
  (setelan serah token_file; dev: .devdata/serah-token, dibuat tools/dev.py dengan mode 0600); file terbuka bagi group/other atau bukan 64 hex
  = 503. Agen tidak menyentuh PostgreSQL. Pengirim dev: `python -m spbe_edge.sync.kirim_bpt` (docs/DEVELOPMENT.md).
- **Downlink**: tidak dipakai: data master dimasukkan di site.
- **Site dan lajur** di PC produksi: `python -m spbe_edge.provision --code --name` (dipanggil `deploy/pc-spbe/install.sh`) membuat Site dari kode dan nama SPBE jawaban aktivasi dan lajur dari `lanes` di config; DB berisi SPBE lain ditolak. Tanpa itu lajur menjawab 503 `NO_SITE`.
- Edge offline → semua validasi pakai data lokal; outbox menumpuk dan terkirim saat agen jalan lagi.

---

## 9. Simulator & skenario test

`tools/sim.py run <scenario.yaml>` dan pytest fixture `run_scenario(path)` memakai sim device + clock palsu.

```yaml
name: receiving_happy
site: SPBE-DEMO
lane: IN-1
seed: fixtures/seed_basic.yaml # vehicle, tag, crew, SPA aktif
steps:
  - { at: 0.0, loop: occupied }
  - { at: 0.3, rfid: { epc: "E28011700000020A1B2C3D01", rssi: -48 } }
  - { at: 0.5, anpr: { plate: "B 9123 KXA", conf: 0.93 } }
  - { at: 2.0, face: { crew_id: "AMT-001", score: 0.62, live_score: 0.97 } }
  - { at: 4.0, tablet.checklist: { apd_ok: true, seal_ok: true, photos: ["seal.jpg"] } }
  - { at: 6.0, loop: clear }
expect:
  final_state: IDLE
  barrier_opened: true
  visit: { state: IN_SITE, flow: RECEIVING }
  flags: []
```

Selain contoh di atas, skenario boleh memakai `enforcement`, `full_flow` (bawaan true; false mematikan semua saklar
`gate_settings`), `start` (waktu mulai jam palsu), given.inside
(kendaraan yang sudah di dalam, dengan bongkar atau QC tercatat), langkah tablet.override, tablet.exit_qty,
tablet.recheck, tablet.retry_face dan barrier (perintah langsung ke driver IO), dan expect `holds`, `outcome`,
`transaction`, `alerts`. Langkah face memakai kode crew; runner menjawab seperti service face. Runner:
`edge/spbe_edge/sim/scenario.py`.

Skenario wajib (folder `edge/tests/scenarios/`):
`receiving_happy`, `dispatch_happy`, `exit_receiving_happy`, `exit_dispatch_happy`,
`anpr_miss_warn`, `plate_rfid_mismatch_override_allow`, `vehicle_unknown_reject`, `doc_expired_hold`,
`face_mismatch_block`, `liveness_fail_block`, `face_timeout_warn`, `checklist_fail`, `vehicle_reverses`,
`exit_qty_mismatch`, `exit_no_open_visit`, `barrier_close_blocked_by_loop`, `offline_then_sync`, `focus_in_no_document`, `focus_exit_no_unloading`,
`rfid_in_vehicle_inside_ignored`, `rfid_out_vehicle_outside_ignored`.
