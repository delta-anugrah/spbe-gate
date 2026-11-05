# Prompt siap tempel untuk Claude Code

Jalankan dari root repo. Satu prompt per sesi/milestone. Untuk M3 dan M5 sebaiknya pakai plan mode dulu.

## Prompt umum (ganti `<N>`)

```
Baca CLAUDE.md, docs/ARCHITECTURE.md, dan docs/TASKS.md.
Kerjakan HANYA milestone M<N> di docs/TASKS.md, mengikuti spec di docs/SPEC-*.md.
Buat branch m<N>-<slug>. Kalau ada yang ambigu, catat di docs/OPEN_QUESTIONS.md dan pakai asumsi paling aman.
Jalankan test sampai hijau, centang task yang selesai, lalu ringkas: yang dibuat, asumsi, yang belum.
```

## M0

```
Baca CLAUDE.md dan docs/TASKS.md. Kerjakan M0 (scaffolding) saja.
Target: `make dev-up && make test-edge && make test-central` hijau. Jangan mulai M1.
```

## M3 — orchestrator (pakai plan mode)

```
Baca CLAUDE.md, docs/SPEC-EDGE.md §4 dan §9, docs/SPEC-DATA.md.
Kerjakan M3. Urutan wajib:
1. Tulis 16 skenario YAML (kecuali offline_then_sync) + fixture run_scenario dulu, pastikan semuanya FAIL.
2. Implementasi LaneController IN lalu OUT sampai semua skenario lulus.
3. Coverage orchestrator/ minimal 90%.
Tunjukkan rencana (state, event, transisi, file) sebelum menulis kode.
```

## M5 — face

```
Baca CLAUDE.md (perhatikan Hard rules lisensi & data wajah) dan docs/SPEC-EDGE.md §6.
Kerjakan M5. Pakai OpenCV YuNet + SFace dan MiniFASNet (ONNX). Jangan tambahkan insightface/ultralytics
ke dependency produksi. Buat face_bench.py dengan embedder pluggable.
Laporkan latensi per tahap (detect, liveness, embed) di laptop ini.
```

## Review setelah tiap milestone

```
Review perubahan di branch ini terhadap docs/SPEC-*.md dan Hard rules di CLAUDE.md.
Daftar: penyimpangan dari spec, bug, test yang kurang, risiko keamanan/PDP. Jangan ubah kode dulu.
```
