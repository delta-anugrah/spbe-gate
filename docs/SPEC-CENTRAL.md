# SPEC — Central (API + Dashboard)

API: Python 3.11, uv, FastAPI, SQLAlchemy 2 (asyncpg) + Alembic, PostgreSQL 16, pydantic v2, pytest — sama dengan edge.
Dashboard: Node 24 LTS, pnpm, TypeScript strict, Next.js (App Router) + TanStack Query + Recharts, zod, vitest.
Auth: JWT (access 15 m + refresh 7 d), argon2.

## 1. API (`central/api`)

### Sync (dipanggil edge, auth `X-Site-Key` per site)

| Method | Path                   | Fungsi                                                                           |
| ------ | ---------------------- | -------------------------------------------------------------------------------- |
| POST   | /sync/ingest           | `{site, events[]}` → upsert by `event_id`, balas `{accepted_ids[]}`. Idempotent. |
| POST   | /sync/files            | upload JPEG by `frame_ref` (simpan ke disk/S3-compatible, key site/frame_ref)    |
| GET    | /sync/master?since=    | master data untuk site (filter `site_company_links`), balas `{items[], cursor}`  |
| GET    | /sync/documents?since= | dokumen OPEN/IN_USE untuk site                                                   |
| POST   | /sync/heartbeat        | status device & lag outbox                                                       |

events[].kind → handler: `attempt.*`, `visit.*`, `gate_event`, `checklist`, `override`, `unloading`, `qc`, `transaction`.

### Admin & master data (auth user)

CRUD: sites, lanes, companies, vehicles, rfid_tags (+ assign/revoke), crews (+ consent, enroll via upload foto →
embedding dihitung langsung di `central/api` memakai modul `edge/spbe_edge/vision/face` edge, dijalankan di executor),
documents (input manual / import CSV sebelum ERP terhubung), users.

### Query

| Path                | Isi                                                        |
| ------------------- | ---------------------------------------------------------- |
| GET /visits         | filter site, flow, state, tanggal, plat; pagination cursor |
| GET /visits/:id     | detail + timeline gate_events + foto                       |
| GET /kpi/turnaround | p50/p90 gate-in→gate-out per flow, per site, per hari      |
| GET /kpi/throughput | kendaraan per jam                                          |
| GET /kpi/variance   | GR vs SPA, GI vs LO                                        |
| GET /kpi/exceptions | jumlah HOLD per kode, override per petugas                 |
| GET /sites/status   | heartbeat terakhir, device fault, site stale               |

RBAC (rencana pusat, belum ada di skema; edge sejak migrasi 0022 hanya `DEVELOPER` dan `GATE_KEEPER` (0005-0021 juga `SITE_SUPERVISOR`), hak per fitur di `role_permissions`): `ADMIN` semua; `HQ` baca semua; `REGION` baca site di region-nya; `SITE_SUPERVISOR` site sendiri + kelola crew/tag.

## 2. ERP adapter (central/api/spbe_central/erp/)

```python
class ErpAdapter(Protocol):
    async def fetch_documents(self, site_code: str, since: datetime) -> list[ErpDocument]: ...
    async def post_goods_receipt(self, tx: TransactionDto) -> str: ...   # erp_ref
    async def post_goods_issue(self, tx: TransactionDto) -> str: ...     # erp_ref
```

- Implementasi awal: `MockErpAdapter` (dokumen dari tabel lokal, post = no-op + log).
- Implementasi asli menyusul setelah spec integrasi dari klien tersedia. Job: poll dokumen tiap 1 menit,
  post transaksi yang `posted_to_erp_at IS NULL` dengan retry.

## 3. Dashboard (apps/dashboard, M10)

| Halaman     | Isi                                                                                  |
| ----------- | ------------------------------------------------------------------------------------ |
| Ringkasan   | kartu per site: status (online/stale/fault), kendaraan di dalam, antrean, HOLD aktif |
| Site detail | lane live (poll 5 s), visit hari ini, turnaround chart, exceptions                   |
| Visits      | tabel + filter + detail timeline dengan foto ANPR/wajah/segel                        |
| Exceptions  | HOLD & override, filter per kode & petugas                                           |
| Variance    | GR vs SPA, GI vs LO per agent/transporter                                            |
| Master data | kendaraan, tag, crew (enroll + consent), company, dokumen, user                      |

Waktu tampil WIB. Bahasa UI Indonesia. Desain bersih, tabel padat, status pakai pill warna semantik.

## 4. Tablet PWA (tablet/)

Next.js static export, di-serve edge di `/`. Halaman:

- Login PIN
- Lane board: kartu per lane (state, plat, foto, dokumen, wajah, flags) realtime via WS
- Panel aksi kontekstual: checklist (foto via `<input type=file capture>`), override, plat manual,
  pilih dokumen, input qty keluar, parameter bongkar, QC + tanda tangan (canvas)
- Mode layar besar, tombol min 48 px, kontras tinggi (dipakai outdoor)
