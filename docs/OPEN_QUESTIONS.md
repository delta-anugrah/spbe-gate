# Open Questions

Pertanyaan yang perlu dijawab tim/klien. Claude Code menambahkan item di sini saat menemukan ambiguitas.

| # | Pertanyaan | Asumsi sementara | Status |
|---|---|---|---|
| 1 | Protokol/SDK Chainway UR4 versi Linux? | Adapter + fake socket dulu | open |
| 2 | Format & sistem dokumen SPA/LO di ERP klien (API? DB view? file?) | MockErpAdapter, input manual/CSV | open |
| 3 | Satu gate fisik untuk masuk & keluar, atau terpisah? Berapa lajur per SPBE? | 1 lane IN + 1 lane OUT | open |
| 4 | Barrier punya auto-close setelah loop clear? | Ya (pulse open saja) | open |
| 5 | AMT terikat ke kendaraan tertentu atau ke transportir? | Ke transportir; link kendaraan opsional | open |
| 6 | Jumlah tabung keluar dihitung manual atau ada counter? | Manual via tablet (Fase 1–2) | open |
| 7 | Retensi foto gate yang diminta klien? | 90 hari | open |
| 8 | Hosting pusat: DC klien atau cloud? | Docker compose, agnostik | open |
| 9 | Spec awal menyebut Node 20, tapi Node 20 sudah EOL (30 Apr 2026). Boleh pakai Node 24 LTS? | Node 24 LTS (dashboard & tablet) | open |
| 10 | Kode plat Papua Pegunungan belum pasti: sumber berita menyebut PG, belum ada pengumuman resmi Korlantas (kode Papua lain: PA, PB, PY, PS, PT) | PG ikut diterima; ubah `plate_rules.REGION_CODES` bila ada aturan resmi | open |
| 11 | Quality gate §6.2: "variance Laplacian crop" diukur di ukuran crop berapa? Di resolusi kamera, nilainya turun makin dekat wajah ke kamera (wajah ≥ ~150 px di webcam laptop yang agak soft hampir selalu < 60, jadi enrollment gagal BLUR) | Crop wajah diskalakan ke 112×112 (input SFace), threshold tetap 60; kalibrasi ulang di kamera gate asli | open |
| 12 | Enrollment (§6.4) belum mengecek apakah wajah itu sudah terdaftar atas nama crew lain. Di uji E2E, satu wajah terdaftar di 2 crew dan tes wajah 1:N mengembalikan crew yang salah (skor sama 1.00). Tolak (`DUPLICATE_FACE`) atau cukup peringatan? | Belum diblok; gate keeper menjaga satu orang = satu crew. Usul: tolak enrollment bila wajah cocok ≥ `match_threshold` dengan crew lain | open |
| 13 | Penyaluran: slide usulan klien (3 Nov 2026) meminta jumlah tabung yang dibawa truk agen dicek sesuai LO **saat masuk**; SPEC-EDGE §4.1 tidak mengeceknya di CHECKLIST, hanya §4.2 saat keluar (`QTY_MISMATCH`). | Dicek dua kali: saat masuk sebagai checklist `qty_ok` (kolom baru di `checklists`, migrasi 0002), saat keluar jumlah tabung isi (gate-out, belum dibuat) | open |
